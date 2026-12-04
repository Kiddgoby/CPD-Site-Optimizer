"""
Emisiones de CO2 de la generación eléctrica (REE REData, sin clave).

REData publica las toneladas de CO2 equivalente por tecnología solo a nivel
nacional; por comunidad autónoma publica la generación (MWh) por tecnología,
separada en «con» y «sin emisiones de CO2 eq.». La ETL calcula un factor de
emisión por tecnología (t CO2 / MWh nacional) y lo aplica al mix de cada CCAA
para obtener los kg de CO2 por MWh de cada comunidad (huella de carbono).

Descargas (años CURRENT_YEAR-5 a CURRENT_YEAR-1, agregado anual):
- nacional/emisiones.json: t CO2 eq. por tecnología no renovable y factor total.
- nacional/generacion.json: MWh generados por tecnología en España.
- ccaa/<geo_id>.json: MWh por tecnología con/sin emisiones en cada CCAA.

Uso: python -m src.ingest.ree_co2
"""
from __future__ import annotations

import json

from config.settings import CURRENT_YEAR, REE_CCAA_IDS
from src.ingest.common import (DataValidationError, cache_is_fresh, file_sha256, http_get,
                               log, raw_path, read_watermark, run_parallel, save_raw,
                               write_watermark)

SOURCE = "ree_co2"
BASE = "https://apidatos.ree.es/es/datos"
HEADERS = {"Accept": "application/json", "Content-Type": "application/json"}
START = f"{CURRENT_YEAR - 5}-01-01T00:00"
END = f"{CURRENT_YEAR - 1}-12-31T23:59"
MAX_AGE = 7 * 24 * 60 * 60
WORKERS = 4   # REData limita las ráfagas: 4 peticiones a la vez
WIDGET_CCAA = "generacion/estructura-generacion-emisiones-asociadas"
# Canarias, Baleares, Ceuta y Melilla son sistemas eléctricos aislados: con
# geo_limit=ccaa REData responde 502 «no hay datos»; hay que nombrar el sistema.
SISTEMAS_AISLADOS = {8742: "canarias", 8743: "baleares", 8744: "ceuta", 8745: "melilla"}


def _valid(path) -> bool:
    """Respuesta REData directa ({'data', 'included'}) o envuelta ({'ccaa', 'data': respuesta})."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("included"):
        return True
    inner = data.get("data") if isinstance(data, dict) else None
    return isinstance(inner, dict) and bool(inner.get("included"))


def _pedir(widget: str, geo: dict) -> tuple[str, dict]:
    url = f"{BASE}/{widget}"
    params = {"start_date": START, "end_date": END, "time_trunc": "year", **geo}
    data = http_get(url, params=params, headers=HEADERS).json()
    if not isinstance(data, dict) or not data.get("included"):
        raise DataValidationError(f"REData sin datos en {widget}: {str(data)[:200]}")
    return url, data


def descargar(tarea: tuple[str, str, dict, dict | None]) -> None:
    destino, widget, geo, envoltorio = tarea
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{destino}"
    if cache_is_fresh(path, MAX_AGE, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url, data = _pedir(widget, geo)
    if envoltorio:
        data = {**envoltorio, "data": data}
    path = save_raw(SOURCE, destino, data, url, validator=_valid)
    write_watermark(key, END[:4], file=destino, snapshot_sha256=file_sha256(path))


def tareas() -> list[tuple[str, str, dict, dict | None]]:
    lista = [
        ("nacional/emisiones.json", "generacion/no-renovables-detalle-emisiones-CO2", {}, None),
        ("nacional/generacion.json", "generacion/estructura-generacion", {}, None),
    ]
    for nombre, gid in REE_CCAA_IDS.items():
        geo = {"geo_trunc": "electric_system", "geo_limit": SISTEMAS_AISLADOS.get(gid, "ccaa"),
               "geo_ids": gid}
        lista.append((f"ccaa/{gid}.json", WIDGET_CCAA, geo, {"ccaa": nombre, "geo_id": gid}))
    return lista


INICIO_MENSUAL = 2015   # primer año con emisiones mensuales en REData
WIDGETS_MENSUALES = {"emisiones": "generacion/no-renovables-detalle-emisiones-CO2",
                     "generacion": "generacion/estructura-generacion"}


def descargar_mensual(tarea: tuple[str, str, int]) -> None:
    """Emisiones (t CO2) y generación (MWh) nacionales mes a mes de un año: serie para la
    previsión del factor de emisión (src/models/prevision.py, F3). La API limita el rango a un
    año por petición; el año en curso se refresca cada día y los cerrados no se vuelven a pedir."""
    nombre, widget, anio = tarea
    destino = f"nacional_mensual/{nombre}_{anio}.json"
    path = raw_path(SOURCE, destino)
    key = f"{SOURCE}:{destino}"
    edad = 24 * 60 * 60 if anio == CURRENT_YEAR else None
    if cache_is_fresh(path, edad, validator=_valid):
        if read_watermark(key) is None:
            write_watermark(key, f"snapshot-sha256:{file_sha256(path)}", file=destino)
        return
    url = f"{BASE}/{widget}"
    params = {"start_date": f"{anio}-01-01T00:00", "end_date": f"{anio}-12-31T23:59", "time_trunc": "month"}
    data = http_get(url, params=params, headers=HEADERS).json()
    if not isinstance(data, dict) or not data.get("included"):
        raise DataValidationError(f"REData sin datos mensuales en {widget} {anio}: {str(data)[:200]}")
    path = save_raw(SOURCE, destino, data, url, validator=_valid)
    write_watermark(key, str(anio), file=destino, snapshot_sha256=file_sha256(path))


def tareas_mensuales() -> list[tuple[str, str, int]]:
    return [(n, w, a) for a in range(INICIO_MENSUAL, CURRENT_YEAR + 1) for n, w in WIDGETS_MENSUALES.items()]


def run(workers: int = WORKERS) -> None:
    lista = tareas()
    log.info("REE CO2: %d consultas (%s a %s)", len(lista), START[:4], END[:4])
    fallidas = run_parallel(descargar, lista, workers=workers, label="REE CO2")
    mensuales = tareas_mensuales()
    log.info("REE CO2 mensual: %d consultas (%d a %d)", len(mensuales), INICIO_MENSUAL, CURRENT_YEAR)
    fallidas += run_parallel(descargar_mensual, mensuales, workers=workers, label="REE CO2 mensual")
    if fallidas:
        raise DataValidationError(f"REE CO2: {len(fallidas)} consultas fallidas: "
                                  f"{[t[0] for t in fallidas]}")


if __name__ == "__main__":
    run()
