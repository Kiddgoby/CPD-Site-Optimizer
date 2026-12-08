"""
Precio del agua: IPC del INE, subclase «Suministro de agua a través de sistemas de red».

No hay una serie nacional de precios del agua en €/m³ mes a mes; el IPC de esta
subclase (base 2021 = 100) sí es mensual desde 2002 y mide cómo cambian las
tarifas del agua de red. La previsión (src/models/prevision.py, F4) se hace
sobre este índice y se aplica al precio actual en €/m³.

Serie IPC291827 (Nacional, índice), unos 300 meses. Una sola petición.
Uso: python -m src.ingest.ine_ipc
"""
from __future__ import annotations

import json

from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, save_raw, write_watermark)

SOURCE = "ine_ipc"
URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/{serie}"
SERIES = {"agua_red": "IPC291827"}
ULTIMOS = 400                  # meses a pedir (más que los que hay)
MAX_AGE = 7 * 24 * 60 * 60     # se publica cada mes


def _valid(path) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    return isinstance(data, dict) and len(data.get("Data", [])) > 100


def descargar(nombre: str, serie: str) -> None:
    destino = f"{nombre}_{serie}.json"
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{serie}"
    if cache_is_fresh(path, MAX_AGE, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url = URL.format(serie=serie)
    data = http_get(url, params={"nult": ULTIMOS}).json()
    if not isinstance(data, dict) or len(data.get("Data", [])) <= 100:
        raise DataValidationError(f"INE {serie}: serie vacía o demasiado corta")
    path = save_raw(SOURCE, destino, data, url, validator=_valid)
    ultimo = max(d["Fecha"] for d in data["Data"])
    write_watermark(key, str(ultimo), file=destino, snapshot_sha256=file_sha256(path))


def run() -> None:
    for nombre, serie in SERIES.items():
        descargar(nombre, serie)
        log.info("INE IPC %s (%s) descargado", nombre, serie)


if __name__ == "__main__":
    run()
