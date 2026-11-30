"""
Estrés hídrico: WRI Aqueduct 4.0, línea base anual (sin clave).

Se usa la copia pública de Esri Living Atlas (ArcGIS FeatureServer, capa 1 =
Baseline Annual) filtrada a España (`gid_0 = 'ESP'`): ~300 polígonos
(subcuenca x comunidad autónoma) con sus indicadores, en un GeoJSON de ~0,5 MB
y una sola petición. El zip oficial de WRI pesa 250 MB y trae la geometría en
GDB (necesitaría GDAL).

Indicadores (raw = valor, score = 0-5, cat = categoría, label = texto):
- bws_*: estrés hídrico de referencia (demanda / recurso renovable).
- drr_*: riesgo de sequía.
- w_awr_def_tot_*: riesgo hídrico global (ponderación por defecto).
En Canarias drr y w_awr valen -9999 (sin dato): la ETL los pasa a nulo.
La ETL asigna a cada municipio el polígono que contiene su centroide.

Licencia: CC BY 4.0. Kuzma, S. et al. (2023). Aqueduct 4.0: Updated
decision-relevant global water risk indicators. World Resources Institute.
https://doi.org/10.46830/writn.23.00061
Uso: python -m src.ingest.aqueduct
"""
from __future__ import annotations

import json

from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, save_raw, write_watermark)

SOURCE = "aqueduct"
DESTINO = "aqueduct40_baseline_anual_esp.geojson"
URL = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/"
       "aqueduct_water_risk/FeatureServer/1/query")
CAMPOS = ["pfaf_id", "aq30_id", "gid_0", "name_1", "area_km2"] + [
    f"{ind}_{suf}" for ind in ("bws", "drr", "w_awr_def_tot")
    for suf in ("raw", "score", "cat", "label")]
PAGINA = 750   # maxRecordCount del servicio
MAX_AGE = 90 * 24 * 60 * 60


def _valid(path) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("type") == "FeatureCollection" and len(data.get("features", [])) >= 200


def descargar_todo() -> dict:
    """Pide todas las páginas (normalmente una) y las une en un FeatureCollection."""
    features, offset = [], 0
    while True:
        params = {"where": "gid_0='ESP'", "outFields": ",".join(CAMPOS), "outSR": 4326,
                  "maxAllowableOffset": 0.005, "geometryPrecision": 4,
                  "resultOffset": offset, "resultRecordCount": PAGINA, "f": "geojson"}
        data = http_get(URL, params=params).json()
        if "features" not in data:
            raise DataValidationError(f"Aqueduct: respuesta inesperada {str(data)[:200]}")
        features += data["features"]
        if len(data["features"]) < PAGINA and not data.get("exceededTransferLimit"):
            break
        offset += PAGINA
    return {"type": "FeatureCollection", "features": features}


def run() -> None:
    path = raw_path(SOURCE, DESTINO)
    key = f"{SOURCE}:baseline_anual_esp"
    if cache_is_fresh(path, MAX_AGE, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO)
        log.info("Aqueduct ya descargado")
        return
    data = descargar_todo()
    log.info("Aqueduct: %d polígonos de España", len(data["features"]))
    path = save_raw(SOURCE, DESTINO, data, URL, validator=_valid)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO,
                    poligonos=len(data["features"]))


if __name__ == "__main__":
    run()
