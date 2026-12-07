"""Descarga las fuentes de nacimiento y empleo local del INE a Bronze."""
from __future__ import annotations

from zipfile import is_zipfile

from src.ingest.common import (download_filtered_lines, file_sha256, http_get,
                               log, raw_path, save_raw, write_watermark)
from src.ingest.ine_extra import CSV_URL

SOURCE = "ine_movilidad"
ANIO_NACIMIENTO = 2025
ANIO_EMPLEO = 2024
NACIMIENTO = "nacimiento_68540.csv"
EMPLEO = {"ocupados_69991.csv": 69991, "ocupados_70001.csv": 70001}
MATRIZ = "residencia_trabajo.xlsb"
URL_MATRIZ = "https://www.ine.es/metodologia/t20/matriz_ocu_anonim.xlsb"


def _nacimiento(linea: str) -> bool:
    campos = linea.split(";")
    return (len(campos) == 8 and bool(campos[2]) and campos[3:5] == ["Total", "Todas las edades"]
            and campos[6] == str(ANIO_NACIMIENTO))


def _empleo(linea: str) -> bool:
    campos = linea.split(";")
    return (len(campos) == 5 and campos[1:3] == ["Total", "Total"]
            and campos[3] == str(ANIO_EMPLEO))


def _csv_valido(path) -> bool:
    with path.open(encoding="utf-8-sig") as archivo:
        return "Periodo;Total" in archivo.readline() and ";" in archivo.readline()


def run() -> None:
    tareas = [(NACIMIENTO, 68540, _nacimiento)]
    tareas.extend((nombre, tabla, _empleo) for nombre, tabla in EMPLEO.items())
    for nombre, tabla, filtro in tareas:
        path = raw_path(SOURCE, nombre)
        if not path.is_file() or not _csv_valido(path):
            url = CSV_URL.format(tabla=tabla)
            filas = download_filtered_lines(url, filtro)
            path = save_raw(SOURCE, nombre, "\n".join(filas) + "\n", url, validator=_csv_valido)
        write_watermark(f"{SOURCE}:{nombre}", f"snapshot-sha256:{file_sha256(path)}", file=nombre)
        log.info("INE movilidad: %s disponible", nombre)
    path = raw_path(SOURCE, MATRIZ)
    if not is_zipfile(path):
        path = save_raw(SOURCE, MATRIZ, http_get(URL_MATRIZ).content, URL_MATRIZ, validator=is_zipfile)
    write_watermark(f"{SOURCE}:{MATRIZ}", f"snapshot-sha256:{file_sha256(path)}", file=MATRIZ)
    log.info("INE movilidad: %s disponible", MATRIZ)


if __name__ == "__main__":
    run()
