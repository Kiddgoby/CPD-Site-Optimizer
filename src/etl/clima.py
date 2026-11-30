"""
Clima medio por municipio a partir de la rejilla de Open-Meteo (último año disponible).

- Entrada: data/bronze/openmeteo/<año>/*.json, uno por punto de la rejilla (150 puntos).
  Se usa la carpeta de año más reciente (igual que variables_extra.clima()).
- Por punto se agregan los datos diarios ignorando NaN:
  temp_media_anual_c, temp_max_anual_c, dias_tmax_mayor_30, dias_tmedia_menor_18,
  humedad_media_pct, viento_medio_kmh, precipitacion_anual_mm (suma).
  Los días vacíos por punto se registran en el log.
- Cada municipio de la geografía recibe el punto más cercano (haversine):
  dist_punto_clima_km y anio_clima.

Salida: data/silver/municipio_clima.parquet
  ine, anio_clima, dist_punto_clima_km, y las 7 variables (floats a 2 decimales; días enteros).
Uso: python -m src.etl.clima
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import RAW_DIR, PROCESSED_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import distancias_km
from src.ingest.common import log

OPENMETEO = RAW_DIR / "openmeteo"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_clima.parquet"

VARIABLES_DIARIAS = [
    "temperature_2m_mean", "temperature_2m_max", "relative_humidity_2m_mean",
    "wind_speed_10m_mean", "precipitation_sum", "et0_fao_evapotranspiration",
]
VARIABLES_CLIMA = [
    "temp_media_anual_c", "temp_max_anual_c", "dias_tmax_mayor_30", "dias_tmedia_menor_18",
    "humedad_media_pct", "viento_medio_kmh", "precipitacion_anual_mm",
]
DIAS = {"dias_tmax_mayor_30", "dias_tmedia_menor_18"}


def carpeta_ultimo_anio() -> Path | None:
    """Carpeta con el año más reciente dentro de openmeteo (None si no hay)."""
    carpetas = [p for p in OPENMETEO.glob("*") if p.is_dir() and p.name.isdigit()]
    return max(carpetas, key=lambda p: int(p.name)) if carpetas else None


def agregar_punto(daily: dict) -> dict:
    """Agregados anuales de un punto a partir del bloque 'daily' de Open-Meteo.

    Los NaN se ignoran. Si una variable no tiene ningún dato, su agregado es NaN
    (los conteos de días son 0 en ese caso).
    """
    d = pd.DataFrame(daily)
    tmedia = d["temperature_2m_mean"].astype(float)
    tmax = d["temperature_2m_max"].astype(float)
    return {
        "temp_media_anual_c": tmedia.mean(),
        "temp_max_anual_c": tmax.max(),
        "dias_tmax_mayor_30": int((tmax > 30).sum()),
        "dias_tmedia_menor_18": int((tmedia < 18).sum()),
        "humedad_media_pct": d["relative_humidity_2m_mean"].astype(float).mean(),
        "viento_medio_kmh": d["wind_speed_10m_mean"].astype(float).mean(),
        "precipitacion_anual_mm": d["precipitation_sum"].astype(float).sum(min_count=1),
    }


def porcentaje_vacios(daily: dict) -> dict:
    """% de días sin dato por variable diaria (solo las que tienen algún vacío)."""
    d = pd.DataFrame(daily)
    pct = d[VARIABLES_DIARIAS].isna().mean() * 100
    return {k: round(float(v), 1) for k, v in pct.items() if v > 0}


def asignar_punto_cercano(lat, lon, lat_pts, lon_pts) -> tuple[np.ndarray, np.ndarray]:
    """Índice del punto más cercano y distancia (km) para cada municipio."""
    d = distancias_km(lat, lon, lat_pts, lon_pts)
    return d.argmin(axis=1), d.min(axis=1)


@logged_etl("clima", "openmeteo", [OPENMETEO], [OUTPUT])
def run() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    carpeta = carpeta_ultimo_anio()
    if carpeta is None:
        raise FileNotFoundError(f"Sin datos de Open-Meteo en {OPENMETEO}")
    anio = int(carpeta.name)

    puntos = []
    for f in sorted(carpeta.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        fila = agregar_punto(j["daily"])
        vacios = porcentaje_vacios(j["daily"])
        if vacios:
            log.warning("Punto (%s, %s) con días vacíos (%%): %s",
                        j["latitude"], j["longitude"], vacios)
        fila.update(lat=j["latitude"], lon=j["longitude"])
        puntos.append(fila)
    puntos_df = pd.DataFrame(puntos)
    if puntos_df.empty:
        raise ValueError(f"No hay puntos Open-Meteo en {carpeta}")
    log.info("Open-Meteo %d: %d puntos de rejilla", anio, len(puntos_df))

    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"])
    idx, dist = asignar_punto_cercano(geo["lat"], geo["lon"], puntos_df["lat"], puntos_df["lon"])

    out = pd.DataFrame({
        "ine": geo["ine"].astype(str).to_numpy(),
        "anio_clima": np.full(len(geo), anio, dtype="int64"),
        "dist_punto_clima_km": np.round(dist, 2),
    })
    for col in VARIABLES_CLIMA:
        valores = puntos_df[col].to_numpy()[idx]
        out[col] = valores.astype("int64") if col in DIAS else np.round(valores.astype(float), 2)

    sin_dato = out[VARIABLES_CLIMA].isna().any(axis=1).sum()
    if sin_dato:
        log.warning("%d municipios sin alguna variable de clima (punto sin datos)", sin_dato)
    log.info("Clima: %d municipios, distancia al punto media %.1f km, máxima %.1f km",
             len(out), out["dist_punto_clima_km"].mean(), out["dist_punto_clima_km"].max())

    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
