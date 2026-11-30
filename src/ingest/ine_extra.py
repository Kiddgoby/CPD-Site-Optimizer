"""
Ingesta INE de las variables demográficas y empresariales que pide el enunciado.

Se usan las descargas CSV completas de cada tabla (``jaxiT3/files/t/es/csv_bdsc``),
que no tienen la «restricción de volumen» de la API JSON y bajan una tabla
entera en una sola petición. Las tablas se filtran mientras se descargan
(solo se guardan las filas que usa el proyecto), así bronze ocupa poco.

1. Envejecimiento: Padrón Continuo, «Población por sexo, municipios y edad
   (grupos quinquenales)», una tabla por provincia (operación 188). Se guardan
   ambos sexos y los años desde 2015. La serie termina en 2022 (el INE dejó de
   publicar el padrón por edad en esta operación).
2. Nivel educativo: Censo de Población 2021 y siguientes (operación 463),
   población de 15 y más años por nivel de estudios:
   - tabla 66620, municipios de 500 habitantes o más;
   - tabla 66623, municipios de 50 a 500 habitantes.
   Los municipios de menos de 50 habitantes no se publican (secreto estadístico).
3. Empresas: DIRCE, «Empresas por municipio y actividad principal» (tabla 4721),
   empresas activas a 1 de enero por municipio y grupo CNAE.

Uso: python -m src.ingest.ine_extra   (~1 min con 6 descargas en paralelo)
"""
from __future__ import annotations

import json

from src.ingest.common import (DataValidationError, cache_is_fresh, download_filtered_lines,
                               file_sha256, http_get, log, raw_path, read_watermark,
                               run_parallel, save_raw, write_watermark)

SOURCE = "ine_extra"
API = "https://servicios.ine.es/wstempus/js/ES"
CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{tabla}.csv"
OPERACION_PADRON = 188
TITULO_EDAD = "población por sexo, municipios y edad (grupos quinquenales)"
ANIO_MIN = 2015
MAX_AGE = 30 * 24 * 60 * 60   # las tablas son anuales: se refrescan como mucho cada mes
WORKERS = 6


def _campos(line: str) -> list[str]:
    return line.split(";")


def _anio(periodo: str) -> int:
    """'1 de enero de 2022' o '2022' -> 2022 (0 si no se reconoce)."""
    tail = periodo.strip()[-4:]
    return int(tail) if tail.isdigit() else 0


def keep_padron(line: str) -> bool:
    """Ambos sexos, filas de municipio y años >= 2015.

    Casi todas las tablas son Sexo;Provincias;Municipios;Edad;Periodo;Total, pero
    alguna (p. ej. Segovia, 33570) no trae la columna Provincias:
    Sexo;Municipios;Edad;Periodo;Total.
    """
    c = _campos(line)
    if len(c) == 6:
        municipio, periodo = c[2], c[4]
    elif len(c) == 5:
        municipio, periodo = c[1], c[3]
    else:
        return False
    return c[0] == "Total" and bool(municipio) and _anio(periodo) >= ANIO_MIN


def keep_educacion_500(line: str) -> bool:
    """Municipio;Sexo;Edad;Nivel;Periodo;Total -> ambos sexos y 15 y más años."""
    c = _campos(line)
    return len(c) == 6 and c[1] == "Total" and c[2] == "15 y más años"


def keep_educacion_50(line: str) -> bool:
    """Municipio;Sexo;Nivel;Periodo;Total -> ambos sexos."""
    c = _campos(line)
    return len(c) == 5 and c[1] == "Total"


def keep_dirce(line: str) -> bool:
    """Totales;Provincias;Municipios;Grupos CNAE;Periodo;Total -> municipios, >= 2015."""
    c = _campos(line)
    return len(c) == 6 and bool(c[2]) and _anio(c[4]) >= ANIO_MIN


def _valid_csv(path, min_rows: int = 10) -> bool:
    with path.open(encoding="utf-8") as f:
        header = f.readline()
        rows = sum(1 for _ in f)
    return ";" in header and rows >= min_rows


def _tablas_padron_edad() -> list[int]:
    """IDs de las 52-53 tablas provinciales de población por edad del padrón."""
    tablas = http_get(f"{API}/TABLAS_OPERACION/{OPERACION_PADRON}").json()
    if not isinstance(tablas, list):
        raise DataValidationError("La API del INE devolvió un catálogo de tablas inválido")
    ids = sorted(t["Id"] for t in tablas if t.get("Nombre", "").strip().lower() == TITULO_EDAD)
    if len(ids) < 50:
        raise DataValidationError(f"Se esperaban ~53 tablas de edad por provincia y hay {len(ids)}")
    return ids


def descargar_tabla(tarea: tuple[str, int, object]) -> None:
    """Descarga una tabla CSV del INE filtrada y la guarda en bronze (reanudable)."""
    destino, tabla, keep = tarea
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{destino}"
    if cache_is_fresh(path, MAX_AGE, validator=_valid_csv):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url = CSV_URL.format(tabla=tabla)
    lineas = download_filtered_lines(url, keep)
    if len(lineas) < 11:
        raise DataValidationError(f"Tabla INE {tabla}: solo {len(lineas) - 1} filas útiles")
    path = save_raw(SOURCE, destino, "\n".join(lineas) + "\n", url, validator=_valid_csv)
    write_watermark(key, f"snapshot-sha256:{file_sha256(path)}",
                    file=destino, tabla=tabla, filas=len(lineas) - 1)


def tareas() -> list[tuple[str, int, object]]:
    # Las tablas grandes primero: así no quedan solas al final y el paralelo rinde más
    lista = [
        ("educacion/censo_66620_mun500.csv", 66620, keep_educacion_500),
        ("dirce/empresas_municipio_4721.csv", 4721, keep_dirce),
        ("educacion/censo_66623_mun50_500.csv", 66623, keep_educacion_50),
    ]
    lista += [(f"padron_edad/{tid}.csv", tid, keep_padron) for tid in _tablas_padron_edad()]
    return lista


def run(workers: int = WORKERS) -> None:
    lista = tareas()
    log.info("INE extra: %d tablas (edad por provincia, nivel educativo y DIRCE)", len(lista))
    fallidas = run_parallel(descargar_tabla, lista, workers=workers, label="INE extra")
    if fallidas:
        raise DataValidationError(
            f"INE extra: {len(fallidas)} tablas fallidas: {json.dumps([t[1] for t in fallidas])}")


if __name__ == "__main__":
    run()
