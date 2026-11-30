"""
Clima histórico de 30 años con NASA POWER (gratuito, sin clave).
https://power.larc.nasa.gov/docs/services/api/temporal/daily/

Por qué NASA POWER y no Open-Meteo: 30 años diarios en los 150 puntos de la
rejilla son ~117.000 «llamadas» ponderadas en Open-Meteo (límite gratuito:
10.000 al día). NASA POWER devuelve los 30 años de un punto en una sola
petición de ~2 s, así que la descarga completa tarda ~1 minuto en paralelo.

- Rejilla: la misma que src/ingest/openmeteo.py (150 puntos en tierra), para
  que la ETL asigne a cada municipio el punto más cercano igual que con el clima actual.
- Periodo: los 30 últimos años completos (1996-2025 en 2026).
- Variables diarias: T2M (media), T2M_MAX, T2M_MIN (°C), RH2M (humedad %),
  PRECTOTCORR (precipitación mm/día), WS10M (viento m/s). Resolución de origen
  0,5° x 0,625° (reanálisis MERRA-2).

Sirve para: temperatura máxima histórica, días de calor extremo, tendencia de
temperatura (refrigeración) y anomalías de precipitación (sequías, índice SPI).

Uso: python -m src.ingest.clima_historico
"""
from __future__ import annotations

import json

from config.settings import CURRENT_YEAR
from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, run_parallel, save_raw,
                               write_watermark)
from src.ingest.openmeteo import _grid

SOURCE = "nasa_power"
API = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETROS = ["T2M", "T2M_MAX", "T2M_MIN", "RH2M", "PRECTOTCORR", "WS10M"]
ANIO_FIN = CURRENT_YEAR - 1
ANIO_INI = ANIO_FIN - 29
WORKERS = 6   # NASA pide uso razonable; 6 peticiones a la vez van bien


def _valid_power(path) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        series = payload["properties"]["parameter"]
        lengths = [len(series[p]) for p in PARAMETROS]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    # 30 años son ~10.957 días; se exige al menos el 95 %
    return min(lengths) >= 0.95 * 365.25 * (ANIO_FIN - ANIO_INI + 1)


def descargar_punto(punto: tuple[float, float]) -> None:
    lat, lon = punto
    nombre = f"{ANIO_INI}_{ANIO_FIN}/{lat:.3f}_{lon:.3f}.json"
    path = raw_path(SOURCE, nombre)
    key = f"{SOURCE}:{ANIO_INI}-{ANIO_FIN}:{lat:.3f}:{lon:.3f}"
    if cache_is_fresh(path, validator=_valid_power):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=nombre)
        return
    params = {"parameters": ",".join(PARAMETROS), "community": "RE",
              "latitude": lat, "longitude": lon,
              "start": f"{ANIO_INI}0101", "end": f"{ANIO_FIN}1231", "format": "JSON"}
    data = http_get(API, params=params).json()
    path = save_raw(SOURCE, nombre, data, API, validator=_valid_power)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=nombre,
                    periodo=f"{ANIO_INI}-{ANIO_FIN}")


def run(workers: int = WORKERS) -> None:
    puntos = _grid()
    log.info("NASA POWER: %d puntos, %d-%d, %d descargas a la vez",
             len(puntos), ANIO_INI, ANIO_FIN, workers)
    fallidos = run_parallel(descargar_punto, puntos, workers=workers, label="NASA POWER")
    if fallidos:
        raise DataValidationError(f"NASA POWER: {len(fallidos)} puntos fallidos (reintenta: es reanudable)")


if __name__ == "__main__":
    run()
