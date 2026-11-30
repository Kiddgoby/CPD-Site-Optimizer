"""
Incendios forestales: áreas quemadas en España (EFFIS, Copernicus, WFS sin clave).
https://forest-fire.emergency.copernicus.eu/

Capa `ms:modis.ba.poly`: un polígono por incendio detectado por satélite
(MODIS/Sentinel, en general de ~30 ha o más) desde 2016. Se filtra en el
servidor por `COUNTRY = ES` (filtro OGC FES 2.0) y se pide en CSV comprimido
(~26 MB, ~15 s), más ligero que el GeoJSON (~59 MB).

Columnas útiles: FIREDATE, FINALDATE, PROVINCE, COMMUNE (nombre, no código INE),
AREA_HA y el reparto por cubierta del suelo (BROADLEA, CONIFER, SCLEROPH...).
La geometría va en la columna WKT: la ETL toma su centroide y lo asigna al
municipio más cercano. CLASS = "30DAYS" son detecciones provisionales.

Limitación: no hay histórico anterior a 2016 en este servicio, y el año en
curso está incompleto.

Licencia: datos de Copernicus EMS / EFFIS, uso libre citando la fuente.
Uso: python -m src.ingest.incendios
"""
from __future__ import annotations

import io
import zipfile

from src.ingest.common import (cache_is_fresh, file_sha256, http_get, log, raw_path,
                               read_watermark, save_raw, write_watermark)

SOURCE = "incendios"
DESTINO = "effis_areas_quemadas_es.zip"
WFS = "https://maps.effis.emergency.copernicus.eu/effis"
FILTRO_ES = ('<fes:Filter xmlns:fes="http://www.opengis.net/fes/2.0"><fes:PropertyIsEqualTo>'
             '<fes:ValueReference>COUNTRY</fes:ValueReference><fes:Literal>ES</fes:Literal>'
             '</fes:PropertyIsEqualTo></fes:Filter>')
MAX_AGE = 7 * 24 * 60 * 60   # la temporada de incendios se actualiza a diario


def _valid_zip(path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
            if not csvs:
                return False
            with z.open(csvs[0]) as f:
                cabecera = f.readline().decode("utf-8", errors="replace")
                filas = sum(1 for _ in f)
    except (OSError, zipfile.BadZipFile):
        return False
    return "AREA_HA" in cabecera and filas >= 1000


def run() -> None:
    path = raw_path(SOURCE, DESTINO)
    key = f"{SOURCE}:effis_ba_poly"
    if cache_is_fresh(path, MAX_AGE, validator=_valid_zip):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO)
        log.info("Incendios EFFIS ya descargados")
        return
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
              "typenames": "ms:modis.ba.poly", "srsName": "EPSG:4326",
              "outputFormat": "text/csv", "filter": FILTRO_ES}
    contenido = http_get(WFS, params=params).content
    if not zipfile.is_zipfile(io.BytesIO(contenido)):
        raise ValueError(f"EFFIS no devolvió un zip: {contenido[:200]!r}")
    path = save_raw(SOURCE, DESTINO, contenido, f"{WFS}?typenames=ms:modis.ba.poly&COUNTRY=ES",
                    validator=_valid_zip)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO)


if __name__ == "__main__":
    run()
