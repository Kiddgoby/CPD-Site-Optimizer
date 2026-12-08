"""
Precio del gas natural en España: MIBGAS (mercado ibérico del gas, sin clave).

MIBGAS publica un Excel por año con todas las sesiones. Se usa la hoja
«Indices»: el índice diario MIBGAS-ES (€/MWh) del punto virtual de balance
(PVB), que es la referencia del precio del gas en España. Hay datos desde
2016 (año en que arrancó el mercado).

Sirve para la previsión del precio del gas (src/models/prevision.py, F5):
coste del CPD si genera con gas (cogeneración o trigeneración), meses en que
el gas sale más barato que la red y variable explicativa del precio eléctrico.

Los años cerrados no se vuelven a descargar; el año en curso se refresca cada día.
Uso: python -m src.ingest.mibgas
"""
from __future__ import annotations

from config.settings import CURRENT_YEAR
from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, run_parallel, save_raw,
                               write_watermark)

SOURCE = "mibgas"
URL = "https://www.mibgas.es/es/file-access/MIBGAS_Data_{anio}.xlsx"
INICIO = 2016
WORKERS = 3


def _valid(path) -> bool:
    """Un .xlsx es un zip: debe empezar por la firma PK y pesar algo."""
    with open(path, "rb") as f:
        return f.read(2) == b"PK" and path.stat().st_size > 10_000


def descargar(anio: int) -> None:
    destino = f"MIBGAS_Data_{anio}.xlsx"
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{anio}"
    edad = 24 * 60 * 60 if anio == CURRENT_YEAR else None
    if cache_is_fresh(path, edad, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url = URL.format(anio=anio)
    contenido = http_get(url, params={"path": f"AGNO_{anio}/XLS"}).content
    if contenido[:2] != b"PK":
        raise DataValidationError(f"MIBGAS {anio}: la respuesta no es un Excel")
    path = save_raw(SOURCE, destino, contenido, url, validator=_valid)
    write_watermark(key, str(anio), file=destino, snapshot_sha256=file_sha256(path))


def run(workers: int = WORKERS) -> None:
    anios = list(range(INICIO, CURRENT_YEAR + 1))
    log.info("MIBGAS: %d ficheros anuales (%d a %d)", len(anios), INICIO, CURRENT_YEAR)
    fallidos = run_parallel(descargar, anios, workers=workers, label="MIBGAS")
    if fallidos:
        raise DataValidationError(f"MIBGAS: fallaron los años {fallidos}")


if __name__ == "__main__":
    run()
