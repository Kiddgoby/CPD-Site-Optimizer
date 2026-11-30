"""
Huella de carbono de la electricidad por comunidad autónoma y año (REE REData).

REData publica las toneladas de CO2 eq. por tecnología solo para España. Por
comunidad publica la generación (MWh) por tecnología. Método:
1. factor de cada tecnología y año = t CO2 nacionales / MWh nacionales;
2. emisiones de la CCAA = suma de (MWh de la tecnología x su factor);
3. factor de la CCAA = emisiones / generación total (kg CO2 / MWh).
Las tecnologías sin emisiones (renovables, nuclear) tienen factor 0. Se comprueba
que la suma de las CCAA cuadra con el total nacional (se registra la desviación).

Entrada: data/bronze/ree_co2/ (nacional/emisiones.json, nacional/generacion.json, ccaa/*.json)
Salida: data/silver/ree_co2_ccaa.parquet
  ccaa, cod_ccaa, anio, generacion_mwh, generacion_con_emisiones_mwh,
  pct_generacion_sin_emisiones, emisiones_tco2_estimadas, factor_kgco2_mwh,
  factor_nacional_kgco2_mwh.
Uso: python -m src.etl.co2_electricidad
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import norm_nombre
from src.ingest.common import DataValidationError, log

ENTRADA = RAW_DIR / "ree_co2"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "ree_co2_ccaa.parquet"
TOTALES = {"Total tCO2 eq.", "tCO2 eq./MWh", "Generación total"}


def _respuesta(path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if "included" in data else data["data"]


def filas(respuesta: dict) -> pd.DataFrame:
    """included[] de REData -> filas (tecnologia, grupo, anio, valor)."""
    out = []
    for item in respuesta.get("included", []):
        for v in item["attributes"].get("values", []):
            out.append({"tecnologia": item["type"], "grupo": item["attributes"].get("type"),
                        "anio": int(v["datetime"][:4]), "valor": float(v["value"])})
    return pd.DataFrame(out, columns=["tecnologia", "grupo", "anio", "valor"])


def factores_tecnologia(emis: pd.DataFrame, gen: pd.DataFrame) -> pd.DataFrame:
    """t CO2 / MWh por tecnología y año (solo tecnologías con emisiones)."""
    e = emis[~emis["tecnologia"].isin(TOTALES)].set_index(["tecnologia", "anio"])["valor"]
    g = gen[~gen["tecnologia"].isin(TOTALES)].set_index(["tecnologia", "anio"])["valor"]
    f = (e / g.reindex(e.index)).replace([np.inf, -np.inf], np.nan)
    return f.dropna().rename("factor_t_mwh").reset_index()


@logged_etl("co2_electricidad", "ree_co2", [ENTRADA], [OUTPUT])
def run() -> None:
    if not (ENTRADA / "nacional" / "emisiones.json").exists():
        raise FileNotFoundError(f"Sin datos en {ENTRADA} (python -m src.ingest.run_all --only ree_co2)")
    emis = filas(_respuesta(ENTRADA / "nacional" / "emisiones.json"))
    gen_nac = filas(_respuesta(ENTRADA / "nacional" / "generacion.json"))
    factores = factores_tecnologia(emis, gen_nac)
    oficial = emis[emis["tecnologia"] == "tCO2 eq./MWh"].set_index("anio")["valor"] * 1000

    geo = pd.read_parquet(GEOGRAFIA, columns=["cod_ccaa", "ccaa"]).drop_duplicates()
    cod_por_nombre = {norm_nombre(n): c for c, n in zip(geo["cod_ccaa"], geo["ccaa"])}

    partes = []
    for f in sorted((ENTRADA / "ccaa").glob("*.json")):
        envuelto = json.loads(f.read_text(encoding="utf-8"))
        g = filas(envuelto["data"])
        g = g.merge(factores, on=["tecnologia", "anio"], how="left")
        g["factor_t_mwh"] = g["factor_t_mwh"].fillna(0.0)
        con = g["grupo"].astype(str).str.startswith("Con emisiones") | (g["factor_t_mwh"] > 0)
        g["emisiones"] = g["valor"] * g["factor_t_mwh"]
        g["gen_con"] = np.where(con, g["valor"], 0.0)
        anual = g.groupby("anio").agg(generacion_mwh=("valor", "sum"),
                                      generacion_con_emisiones_mwh=("gen_con", "sum"),
                                      emisiones_tco2_estimadas=("emisiones", "sum")).reset_index()
        anual.insert(0, "ccaa", envuelto["ccaa"])
        anual.insert(1, "cod_ccaa", cod_por_nombre.get(norm_nombre(envuelto["ccaa"])))
        partes.append(anual)
    out = pd.concat(partes, ignore_index=True)
    if out["cod_ccaa"].isna().any():
        raise DataValidationError(f"CCAA sin código: {out.loc[out['cod_ccaa'].isna(), 'ccaa'].unique()}")
    out["pct_generacion_sin_emisiones"] = (100 * (1 - out["generacion_con_emisiones_mwh"]
                                                  / out["generacion_mwh"])).round(2)
    out["factor_kgco2_mwh"] = (1000 * out["emisiones_tco2_estimadas"] / out["generacion_mwh"]).round(1)
    out["factor_nacional_kgco2_mwh"] = out["anio"].map(oficial).round(1)
    for col in ("generacion_mwh", "generacion_con_emisiones_mwh", "emisiones_tco2_estimadas"):
        out[col] = out[col].round(1)
    out["anio"] = out["anio"].astype("int64")

    total_nac = emis[emis["tecnologia"] == "Total tCO2 eq."].set_index("anio")["valor"]
    suma = out.groupby("anio")["emisiones_tco2_estimadas"].sum()
    for a in suma.index:
        if a in total_nac.index:
            log.info("CO2 %d: suma CCAA %.0f t vs nacional %.0f t (%.1f %%)", a, suma[a],
                     total_nac[a], 100 * (suma[a] / total_nac[a] - 1))
    if out.duplicated(["cod_ccaa", "anio"]).any():
        raise DataValidationError("CO2: CCAA y año duplicados")
    write_parquet_atomic(out.sort_values(["cod_ccaa", "anio"]).reset_index(drop=True), OUTPUT)


if __name__ == "__main__":
    run()
