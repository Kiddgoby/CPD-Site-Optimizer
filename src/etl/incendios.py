"""
Incendios forestales por municipio (EFFIS, áreas quemadas desde 2016).

- Entrada: data/bronze/incendios/effis_areas_quemadas_es.zip (CSV con WKT).
- Limpieza: un registro por `id` (el de LASTUPDATE más reciente); solo años
  completos (2016 hasta el año anterior al actual); AREA_HA numérica > 0.
- Centroide de cada incendio = media de los vértices del polígono (WKT).
- Por municipio:
  n_incendios / ha_quemadas: incendios cuyo centroide está más cerca de ese
    municipio que de ningún otro (aproximación sin límites municipales);
  n_incendios_10km / ha_quemadas_10km: incendios a menos de 10 km del centroide
    del municipio (riesgo del entorno, más robusto que la asignación);
  ha_quemadas_10km_anual: ha_quemadas_10km / años del periodo.

Salida: data/silver/municipio_incendios.parquet
Uso: python -m src.etl.incendios
"""
from __future__ import annotations

import re
import zipfile

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from config.settings import CURRENT_YEAR, PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import R_TIERRA_KM
from src.ingest.common import DataValidationError, log

ENTRADA = RAW_DIR / "incendios" / "effis_areas_quemadas_es.zip"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_incendios.parquet"
ANIO_INI = 2016
ANIO_FIN = CURRENT_YEAR - 1
RADIO_KM = 10.0
_PAR = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


def centroide_wkt(wkt: str) -> tuple[float, float]:
    """(lat, lon) medio de los vértices de un WKT POLYGON/MULTIPOLYGON."""
    pares = np.array(_PAR.findall(str(wkt)), dtype=float)
    if not len(pares):
        return np.nan, np.nan
    return float(pares[:, 1].mean()), float(pares[:, 0].mean())


def unitarios(lat, lon) -> np.ndarray:
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def leer_incendios() -> pd.DataFrame:
    with zipfile.ZipFile(ENTRADA) as z:
        nombre = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        df = pd.read_csv(z.open(nombre), usecols=["WKT", "id", "FIREDATE", "LASTUPDATE",
                                                  "COUNTRY", "AREA_HA"])
    n0 = len(df)
    df = df[df["COUNTRY"] == "ES"]
    df = df.sort_values("LASTUPDATE").drop_duplicates("id", keep="last")
    df["anio"] = pd.to_datetime(df["FIREDATE"], errors="coerce").dt.year
    df["area_ha"] = pd.to_numeric(df["AREA_HA"], errors="coerce")
    df = df[df["anio"].between(ANIO_INI, ANIO_FIN) & (df["area_ha"] > 0)]
    cent = df["WKT"].map(centroide_wkt)
    df["lat"], df["lon"] = cent.str[0], cent.str[1]
    df = df.dropna(subset=["lat", "lon"])
    log.info("Incendios: %d registros -> %d tras limpiar (%d-%d)", n0, len(df), ANIO_INI, ANIO_FIN)
    return df[["id", "anio", "area_ha", "lat", "lon"]]


@logged_etl("incendios", "incendios", [ENTRADA], [OUTPUT])
def run() -> None:
    if not ENTRADA.exists():
        raise FileNotFoundError(f"Sin EFFIS en {ENTRADA} (python -m src.ingest.run_all --only incendios)")
    inc = leer_incendios()
    if inc.empty:
        raise DataValidationError("EFFIS: ningún incendio tras la limpieza")
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"])
    geo["ine"] = geo["ine"].astype(str)

    arbol_mun = cKDTree(unitarios(geo["lat"], geo["lon"]))
    puntos_inc = unitarios(inc["lat"], inc["lon"])
    _, cercano = arbol_mun.query(puntos_inc)
    asignados = pd.DataFrame({"ine": geo["ine"].to_numpy()[cercano], "area": inc["area_ha"].to_numpy()})
    propio = asignados.groupby("ine")["area"].agg(n_incendios="count", ha_quemadas="sum")

    cuerda = 2 * np.sin(RADIO_KM / R_TIERRA_KM / 2)  # distancia en la esfera unidad
    vecinos = cKDTree(puntos_inc).query_ball_point(unitarios(geo["lat"], geo["lon"]), r=cuerda)
    area = inc["area_ha"].to_numpy()
    out = geo[["ine"]].copy()
    out["periodo_incendios"] = f"{ANIO_INI}-{ANIO_FIN}"
    out["n_incendios"] = out["ine"].map(propio["n_incendios"]).fillna(0).astype("int64")
    out["ha_quemadas"] = out["ine"].map(propio["ha_quemadas"]).fillna(0).round(1)
    out["n_incendios_10km"] = np.array([len(v) for v in vecinos], dtype="int64")
    out["ha_quemadas_10km"] = np.round([area[v].sum() if v else 0.0 for v in vecinos], 1)
    out["ha_quemadas_10km_anual"] = (out["ha_quemadas_10km"] / (ANIO_FIN - ANIO_INI + 1)).round(2)

    log.info("Incendios: %d municipios con algún incendio a < 10 km; %.0f ha asignadas de %.0f",
             int((out["n_incendios_10km"] > 0).sum()), out["ha_quemadas"].sum(), area.sum())
    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
