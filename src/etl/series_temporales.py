"""
Series temporales para el forecasting (fase 5): bronze/silver -> silver.

1. clima_mensual_puntos.parquet: los 150 puntos de la rejilla de NASA POWER
   (30 años de datos diarios en data/bronze/nasa_power/) pasados a meses:
   temperatura media, máxima media, lluvia del mes, humedad media, días de
   calor extremo (máxima > 35 ºC) y días con temperatura media por debajo de
   18 ºC (días de free cooling). También cuenta cuántos días quedarían por
   debajo de 18 ºC si hiciera 1, 2 o 3 ºC más, para que el forecasting pase el
   calentamiento previsto a días de free cooling sin necesitar otro modelo.
2. precio_diario.parquet: el precio horario de REE (ree_precio_hora.parquet)
   pasado a días: media, mínimo y máximo por tipo de precio (spot y PVPC).

La demanda mensual ya está en silver (ree_demanda_mensual.parquet), así que
no se toca aquí.

Uso: python -m src.etl.series_temporales
"""
from __future__ import annotations

import json

import pandas as pd

from config.settings import PROCESSED_DIR
from src.etl.clima_historico import carpeta_periodo, serie_diaria
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

NASA_SALIDA = PROCESSED_DIR / "clima_mensual_puntos.parquet"
PRECIO_HORA = PROCESSED_DIR / "ree_precio_hora.parquet"
PRECIO_SALIDA = PROCESSED_DIR / "precio_diario.parquet"
UMBRAL_FREE_COOLING_C = 18.0
UMBRAL_CALOR_C = 35.0
CALENTAMIENTOS = (1, 2, 3)  # ºC
MIN_DIAS_MES = 25  # un mes con menos días con dato no se usa


def clima_mensual(d: pd.DataFrame) -> pd.DataFrame:
    """Serie diaria de un punto (T2M, T2M_MAX, PRECTOTCORR...) -> una fila por mes."""
    g = d.groupby(d.index.to_period("M"))
    out = pd.DataFrame({
        "temp_media_c": g["T2M"].mean(),
        "temp_max_media_c": g["T2M_MAX"].mean() if "T2M_MAX" in d else float("nan"),
        "precipitacion_mm": g["PRECTOTCORR"].sum(min_count=MIN_DIAS_MES) if "PRECTOTCORR" in d
        else float("nan"),
        "humedad_media_pct": g["RH2M"].mean() if "RH2M" in d else float("nan"),
        "dias_calor_extremo": g["T2M_MAX"].apply(lambda s: int((s > UMBRAL_CALOR_C).sum()))
        if "T2M_MAX" in d else float("nan"),
        "dias_free_cooling": g["T2M"].apply(lambda s: int((s < UMBRAL_FREE_COOLING_C).sum())),
        **{f"dias_free_cooling_mas_{k}c": g["T2M"].apply(
            lambda s, k=k: int((s + k < UMBRAL_FREE_COOLING_C).sum())) for k in CALENTAMIENTOS},
        "dias_con_dato": g["T2M"].count(),
    })
    out = out[out["dias_con_dato"] >= MIN_DIAS_MES]
    out.index = out.index.to_timestamp()
    out = out.rename_axis("mes").reset_index()
    return out.round({c: 3 for c in out.select_dtypes("number").columns})


def precio_diario(hora: pd.DataFrame) -> pd.DataFrame:
    """Precio horario -> una fila por día y tipo de precio."""
    h = hora.dropna(subset=["precio_eur_mwh"]).copy()
    h["fecha"] = pd.to_datetime(h["fecha"])
    g = h.groupby(["fecha", "tipo"])["precio_eur_mwh"]
    out = g.agg(precio_medio="mean", precio_min="min", precio_max="max", horas="count").reset_index()
    out = out[out["horas"] >= 20]  # días incompletos (o el día en curso) fuera
    out = out.round({c: 3 for c in out.select_dtypes("number").columns})
    return out.sort_values(["tipo", "fecha"]).reset_index(drop=True)


@logged_etl("series_temporales", "nasa_power+ree", [PRECIO_HORA], [NASA_SALIDA, PRECIO_SALIDA])
def run() -> None:
    carpeta = carpeta_periodo()
    if carpeta is None:
        raise FileNotFoundError("Sin datos de NASA POWER (python -m src.ingest.run_all --only clima_historico)")
    filas = []
    for f in sorted(carpeta.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        lon, lat = j["geometry"]["coordinates"][:2]
        m = clima_mensual(serie_diaria(j["properties"]["parameter"]))
        m.insert(0, "lat", lat)
        m.insert(1, "lon", lon)
        filas.append(m)
    if not filas:
        raise DataValidationError(f"No hay puntos NASA POWER en {carpeta}")
    clima = pd.concat(filas, ignore_index=True)
    if clima.duplicated(["lat", "lon", "mes"]).any():
        raise DataValidationError("clima_mensual_puntos: puntos y meses repetidos")
    write_parquet_atomic(clima, NASA_SALIDA)
    log.info("Clima mensual: %d puntos x %d meses (%s a %s)", clima[["lat", "lon"]].drop_duplicates().shape[0],
             clima["mes"].nunique(), clima["mes"].min().date(), clima["mes"].max().date())

    if not PRECIO_HORA.exists():
        raise FileNotFoundError(f"Falta {PRECIO_HORA}: python -m src.etl.electricidad")
    precio = precio_diario(pd.read_parquet(PRECIO_HORA))
    write_parquet_atomic(precio, PRECIO_SALIDA)
    log.info("Precio diario: %d días (%s a %s), tipos %s", precio["fecha"].nunique(),
             precio["fecha"].min().date(), precio["fecha"].max().date(), sorted(precio["tipo"].unique()))


if __name__ == "__main__":
    run()
