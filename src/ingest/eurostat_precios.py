"""
Precio de la electricidad y del gas para empresas en España: Eurostat (sin clave).

- nrg_pc_205: electricidad para consumidores no domésticos, por semestre
  (desde 2007-S2), por banda de consumo anual. Lo que paga de verdad una empresa
  (energía + peajes + cargos + impuestos sin IVA).
- nrg_pc_203: gas natural para consumidores no domésticos, igual.

Sirven para pasar el precio mayorista previsto (REE y MIBGAS) al precio que
pagaría el CPD: diferencial = precio Eurostat - precio mayorista medio del
mismo semestre (src/etl/series_modelos.py).

Se descarga solo España, en euros por kWh, con todas las bandas y niveles de
impuestos (la ETL elige la banda). Una petición por tabla.
Uso: python -m src.ingest.eurostat_precios
"""
from __future__ import annotations

import json

from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, save_raw, write_watermark)

SOURCE = "eurostat"
URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{tabla}"
TABLAS = ("nrg_pc_205", "nrg_pc_203")
MAX_AGE = 30 * 24 * 60 * 60   # se publica cada semestre


def _valid(path) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    return isinstance(data, dict) and bool(data.get("value")) and "dimension" in data


def descargar(tabla: str) -> None:
    destino = f"{tabla}_ES.json"
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{tabla}"
    if cache_is_fresh(path, MAX_AGE, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url = URL.format(tabla=tabla)
    data = http_get(url, params={"geo": "ES", "currency": "EUR", "unit": "KWH",
                                 "format": "JSON", "lang": "EN"}).json()
    if not isinstance(data, dict) or not data.get("value"):
        raise DataValidationError(f"Eurostat {tabla}: respuesta sin valores")
    path = save_raw(SOURCE, destino, data, url, validator=_valid)
    ultimo = max(data["dimension"]["time"]["category"]["index"], key=data["dimension"]["time"]["category"]["index"].get)
    write_watermark(key, ultimo, file=destino, snapshot_sha256=file_sha256(path))


def run() -> None:
    for tabla in TABLAS:
        descargar(tabla)
        log.info("Eurostat %s descargado", tabla)


if __name__ == "__main__":
    run()
