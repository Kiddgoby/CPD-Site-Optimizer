"""
Cobertura de banda ancha fija y móvil por municipio (Ministerio para la
Transformación Digital, informe anual de cobertura, datos a 30 de junio).
https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/banda-ancha/informacion-cobertura.html

Un único Excel (~6,5 MB) con hojas por municipio, provincia, CCAA y nación.
La hoja «Municipio_%hogar» trae, para junio de 2023, 2024 y 2025, el tanto
por uno de hogares cubiertos por FTTH, HFC, inalámbrico fijo, 30 Mbps,
100 Mbps, 1 Gbps, 4G, 5G y 5G en 3,5 GHz. La columna CMUN es el código INE
(sin el cero inicial: rellenar a 5 dígitos en la ETL).

El nombre del fichero cambia con cada informe («2021-2025»), así que primero se
busca el enlace en la página oficial y, si falla, se usa la última URL conocida.

Uso: python -m src.ingest.banda_ancha
"""
from __future__ import annotations

import re
import zipfile
from urllib.parse import urljoin

from src.ingest.common import (cache_is_fresh, file_sha256, http_get, log, raw_path,
                               read_watermark, save_raw, write_watermark)

SOURCE = "banda_ancha"
DESTINO = "cobertura_banda_ancha_municipios.xlsx"
PAGINA = ("https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/"
          "areas-interes/banda-ancha/informacion-cobertura.html")
URL_CONOCIDA = ("https://digital.gob.es/content/dam/portal-mtdfp/avance-digital/"
                "telecomunicacion-e-infraestructuras-digitales/areas_interes/banda-ancha/"
                "cobertura/documents/Cobertura_BA_Espa%C3%B1a_2021-2025_MUN_PROV_CCAA_"
                "Nacional_datosgob_DEF.xlsx")
MAX_AGE = 30 * 24 * 60 * 60


def _valid_xlsx(path) -> bool:
    try:
        with zipfile.ZipFile(path) as libro:
            return "xl/workbook.xml" in libro.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def url_mas_reciente() -> str:
    """Enlace del Excel más reciente publicado en la página del ministerio."""
    try:
        html = http_get(PAGINA, retries=2).text
    except Exception as exc:
        log.warning("Banda ancha: no se pudo leer la página (%s); uso la URL conocida", exc)
        return URL_CONOCIDA
    enlaces = re.findall(r'href="([^"]*Cobertura_BA_Espa[^"]*\.xlsx)"', html, flags=re.I)
    if not enlaces:
        return URL_CONOCIDA
    # El rango de años va en el nombre: el mayor año final es el más reciente
    enlaces.sort(key=lambda e: max((int(a) for a in re.findall(r"20\d\d", e)), default=0))
    return urljoin(PAGINA, enlaces[-1])


def run() -> None:
    path = raw_path(SOURCE, DESTINO)
    key = f"{SOURCE}:cobertura"
    if cache_is_fresh(path, MAX_AGE, validator=_valid_xlsx):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO)
        log.info("Banda ancha ya descargada")
        return
    url = url_mas_reciente()
    contenido = http_get(url).content
    path = save_raw(SOURCE, DESTINO, contenido, url, validator=_valid_xlsx)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=DESTINO, url=url)


if __name__ == "__main__":
    run()
