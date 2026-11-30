"""
Peligrosidad sísmica oficial (IGN, servicio INSPIRE de geofísica, WFS sin clave).
https://www.ign.es/wms-inspire/geofisica

1. NCSE-02 (Real Decreto 997/2002): un polígono por municipio con su código
   INE (`ine_mun`), la aceleración sísmica básica `aceleracion` (ab/g) y el
   coeficiente de contribución `coeficient` (K, p. ej. "(1.0)"). Solo la norma
   lista los municipios con ab >= 0,04 g: el resto llega con nulo (= ab < 0,04 g).
   La ETL lo une por `ine_mun`; no hace falta ningún cálculo espacial.
2. Mapa de peligrosidad sísmica 2015 (PGA, periodo de retorno de 475 años):
   198 polígonos en bandas de 0,01 g (`pga0475`). La ETL asigna a cada
   municipio la banda que contiene su centroide (punto en polígono).

Las dos capas son GeoJSON en EPSG:4258 (equivalente a WGS84 a esta escala).
Las dos descargas van en paralelo (~15 s en total).

Licencia: CC BY 4.0, «© Instituto Geográfico Nacional de España».
Uso: python -m src.ingest.riesgo_sismico
"""
from __future__ import annotations

import json

from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, run_parallel, save_raw,
                               write_watermark)

SOURCE = "riesgo_sismico"
WFS = "https://www.ign.es/wms-inspire/geofisica"
CAPAS = {
    "ncse02_municipios.geojson": ("HazardArea2002.NCSE-02", 8000),
    "pga475_2015.geojson": ("HazardArea2015.PGA475_p", 100),
}
MAX_AGE = 90 * 24 * 60 * 60   # la norma y el mapa cambian muy poco


def _validador(minimo: int):
    def _valid(path) -> bool:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("type") == "FeatureCollection" and len(data.get("features", [])) >= minimo
    return _valid


def descargar(destino: str) -> None:
    capa, minimo = CAPAS[destino]
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{capa}"
    valid = _validador(minimo)
    if cache_is_fresh(path, MAX_AGE, validator=valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    params = {"service": "WFS", "version": "1.1.0", "request": "GetFeature",
              "typeName": capa, "outputFormat": "application/json"}
    contenido = http_get(WFS, params=params).content
    path = save_raw(SOURCE, destino, contenido, f"{WFS}?typeName={capa}", validator=valid)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino, capa=capa)


def run() -> None:
    log.info("Riesgo sísmico IGN: %d capas", len(CAPAS))
    fallidas = run_parallel(descargar, list(CAPAS), workers=len(CAPAS), label="IGN sísmico")
    if fallidas:
        raise DataValidationError(f"IGN sísmico: capas fallidas {fallidas}")


if __name__ == "__main__":
    run()
