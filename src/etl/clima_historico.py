"""
Clima de 30 años por municipio a partir de NASA POWER (rejilla de 150 puntos).

- Entrada: data/bronze/nasa_power/<inicio>_<fin>/<lat>_<lon>.json (un punto por
  fichero, datos diarios). Se usa la carpeta del periodo más reciente.
- Los -999 de NASA POWER son días sin dato y se tratan como NaN.
- Por punto se calculan (medias anuales sobre los 30 años):
  temp_media_30a_c, tmax_record_c, tmin_record_c,
  dias_tmax_mayor_30_anual, dias_tmax_mayor_35_anual, noches_tropicales_anual (Tmin > 20 °C),
  dias_tmedia_menor_18_anual (potencial de refrigeración libre),
  tendencia_temp_c_decada (pendiente de la media anual, °C cada 10 años),
  precipitacion_media_anual_mm, humedad_media_pct, viento_medio_ms,
  y sequías con el SPI-12 (índice de precipitación estandarizado a 12 meses,
  ajuste gamma por mes del año con probabilidad de cero):
  pct_meses_sequia_spi12 (SPI-12 <= -1), max_meses_seguidos_sequia, spi12_minimo.
- Cada municipio recibe el punto más cercano (haversine), igual que src/etl/clima.py.

Sustituye a los índices de sequía de MITECO, que solo se publican en PDF.
Salida: data/silver/municipio_clima_historico.parquet
Uso: python -m src.etl.clima_historico
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import distancias_km
from src.ingest.common import log

NASA = RAW_DIR / "nasa_power"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_clima_historico.parquet"
UMBRAL_SEQUIA = -1.0  # SPI <= -1: sequía moderada o peor (McKee et al., 1993)

VARIABLES = [
    "temp_media_30a_c", "tmax_record_c", "tmin_record_c",
    "dias_tmax_mayor_30_anual", "dias_tmax_mayor_35_anual", "noches_tropicales_anual",
    "dias_tmedia_menor_18_anual", "tendencia_temp_c_decada",
    "precipitacion_media_anual_mm", "humedad_media_pct", "viento_medio_ms",
    "pct_meses_sequia_spi12", "max_meses_seguidos_sequia", "spi12_minimo",
]


def carpeta_periodo() -> Path | None:
    carpetas = [p for p in NASA.glob("*_*") if p.is_dir()]
    return max(carpetas, key=lambda p: p.name) if carpetas else None


def serie_diaria(parametros: dict) -> pd.DataFrame:
    """Bloque 'parameter' de NASA POWER -> DataFrame diario con NaN en vez de -999."""
    df = pd.DataFrame(parametros)
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    return df.astype(float).where(lambda d: d > -900)


def spi(precip_mensual: pd.Series, escala: int = 12) -> pd.Series:
    """SPI a `escala` meses: gamma ajustada por mes del año, con probabilidad de cero."""
    acumulada = precip_mensual.rolling(escala, min_periods=escala).sum()
    salida = pd.Series(np.nan, index=acumulada.index)
    for mes in range(1, 13):
        valores = acumulada[acumulada.index.month == mes].dropna()
        if len(valores) < 10:
            continue
        positivos = valores[valores > 0]
        q_cero = 1 - len(positivos) / len(valores)
        if len(positivos) < 5:
            continue
        a, loc, escala_g = stats.gamma.fit(positivos, floc=0)
        prob = q_cero + (1 - q_cero) * stats.gamma.cdf(valores, a, loc=loc, scale=escala_g)
        salida[valores.index] = stats.norm.ppf(np.clip(prob, 1e-6, 1 - 1e-6))
    return salida


def racha_maxima(mascara: pd.Series) -> int:
    """Longitud de la racha más larga de True."""
    mayor = actual = 0
    for v in mascara.to_numpy():
        actual = actual + 1 if v else 0
        mayor = max(mayor, actual)
    return int(mayor)


def agregar_punto(d: pd.DataFrame) -> dict:
    anios = d.index.year.nunique()
    anual = d.groupby(d.index.year)["T2M"].mean()
    pendiente = np.polyfit(anual.index.to_numpy(float), anual.to_numpy(), 1)[0] if len(anual) > 2 else np.nan
    mensual = d["PRECTOTCORR"].resample("MS").sum(min_count=20)
    indice = spi(mensual).dropna()
    sequia = indice <= UMBRAL_SEQUIA
    return {
        "temp_media_30a_c": d["T2M"].mean(),
        "tmax_record_c": d["T2M_MAX"].max(),
        "tmin_record_c": d["T2M_MIN"].min(),
        "dias_tmax_mayor_30_anual": (d["T2M_MAX"] > 30).sum() / anios,
        "dias_tmax_mayor_35_anual": (d["T2M_MAX"] > 35).sum() / anios,
        "noches_tropicales_anual": (d["T2M_MIN"] > 20).sum() / anios,
        "dias_tmedia_menor_18_anual": (d["T2M"] < 18).sum() / anios,
        "tendencia_temp_c_decada": pendiente * 10,
        "precipitacion_media_anual_mm": d["PRECTOTCORR"].sum() / anios,
        "humedad_media_pct": d["RH2M"].mean(),
        "viento_medio_ms": d["WS10M"].mean(),
        "pct_meses_sequia_spi12": 100 * sequia.mean() if len(indice) else np.nan,
        "max_meses_seguidos_sequia": racha_maxima(sequia) if len(indice) else np.nan,
        "spi12_minimo": indice.min() if len(indice) else np.nan,
    }


@logged_etl("clima_historico", "nasa_power", [NASA], [OUTPUT])
def run() -> None:
    carpeta = carpeta_periodo()
    if carpeta is None:
        raise FileNotFoundError(f"Sin datos de NASA POWER en {NASA} "
                                "(python -m src.ingest.run_all --only clima_historico)")
    puntos = []
    for f in sorted(carpeta.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        lon, lat = j["geometry"]["coordinates"][:2]
        d = serie_diaria(j["properties"]["parameter"])
        vacios = d.isna().mean() * 100
        if (vacios > 1).any():
            log.warning("NASA POWER (%s, %s): %% de días sin dato %s", lat, lon,
                        vacios[vacios > 1].round(1).to_dict())
        puntos.append({"lat": lat, "lon": lon, **agregar_punto(d)})
    puntos_df = pd.DataFrame(puntos)
    if puntos_df.empty:
        raise ValueError(f"No hay puntos NASA POWER en {carpeta}")
    ini, fin = carpeta.name.split("_")
    log.info("NASA POWER %s-%s: %d puntos", ini, fin, len(puntos_df))

    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"])
    dist = distancias_km(geo["lat"], geo["lon"], puntos_df["lat"], puntos_df["lon"])
    idx = dist.argmin(axis=1)
    out = pd.DataFrame({"ine": geo["ine"].astype(str).to_numpy(),
                        "periodo_clima": f"{ini}-{fin}",
                        "dist_punto_clima_km": np.round(dist.min(axis=1), 2)})
    for col in VARIABLES:
        valores = puntos_df[col].to_numpy(float)[idx]
        out[col] = (pd.array(np.round(valores), dtype="Int64")
                    if col == "max_meses_seguidos_sequia" else np.round(valores, 2))
    log.info("Clima histórico: %d municipios; Tmax récord %.1f °C; tendencia media %.2f °C/década",
             len(out), out["tmax_record_c"].max(), out["tendencia_temp_c_decada"].mean())
    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
