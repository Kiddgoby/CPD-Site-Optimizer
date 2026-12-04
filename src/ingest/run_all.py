"""
Orquestador de la ingesta: descarga todas las fuentes a data/bronze/.

Uso (desde la raíz del repo):
    python -m src.ingest.run_all                    # todas las fuentes
    python -m src.ingest.run_all --nuevas           # solo las añadidas para el enunciado (~2-3 min)
    python -m src.ingest.run_all --only ine osm     # solo algunas
    python -m src.ingest.run_all --paralelo 1       # sin paralelismo (una fuente detrás de otra)

Rapidez: las fuentes independientes se descargan a la vez (--paralelo, 4 por
defecto) y cada fuente nueva reparte además sus ficheros en varios hilos.
Las fuentes que dependen de OpenStreetMap (osm_pbf -> osm -> topografia,
inundaciones, rejillas de clima) van en una misma cadena, en orden.

Cada fuente es independiente: si una falla, las demás siguen.
Los scripts son reanudables (no vuelven a bajar lo que ya existe y es válido).
"""
from __future__ import annotations

import argparse
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from src.ingest import (ine, sepe, ree, osm, osm_pbf, peeringdb, aemet, sismicidad, topografia, openmeteo,
                        ree_capacidad, cables, cpd_observatorio, vivienda, inundaciones, hidrografia,
                        clima_historico, ine_extra, banda_ancha, ree_co2, riesgo_sismico,
                        incendios, aqueduct, mibgas, eurostat_precios, ine_ipc)
from src.ingest.common import log

SOURCES = {
    "ine": ine.run,
    "sepe": sepe.run,
    "ree": ree.run,
    "peeringdb": peeringdb.run,
    "sismicidad": sismicidad.run,
    "osm_pbf": osm_pbf.run,  # OSM desde Geofabrik (~1,5 GB, ~15-30 min): no depende de Overpass
    "osm": osm.run,        # Overpass: solo baja lo que osm_pbf no haya generado
    "topografia": topografia.run,  # necesita OSM antes (~10 min)
    "openmeteo": openmeteo.run,    # clima sin clave (~5 min)
    "aemet": aemet.run,    # opcional: solo si hay AEMET_API_KEY en .env
    # --- Añadidas en noviembre ---
    "ree_capacidad": ree_capacidad.run,        # MW libres para consumo por nudo (REE)
    "cables": cables.run,                      # cables submarinos (TeleGeography)
    "cpd_observatorio": cpd_observatorio.run,  # directorio de CPD de España (~4 min)
    "vivienda": vivienda.run,                  # valor tasado €/m² (coste del suelo)
    "hidrografia": hidrografia.run,            # ríos principales (Natural Earth, ~1 min)
    "inundaciones": inundaciones.run,          # zonas inundables SNCZI (necesita OSM, ~30-60 min)
    # --- Datos del enunciado que faltaban (30/11/2026) ---
    "clima_historico": clima_historico.run,    # NASA POWER 30 años: calor extremo, sequía (SPI) (~1 min)
    "aqueduct": aqueduct.run,                  # estrés hídrico y riesgo de sequía WRI (~2 s)
    "banda_ancha": banda_ancha.run,            # fibra, 1 Gbps, 4G y 5G por municipio (~5 s)
    "ine_extra": ine_extra.run,                # envejecimiento, nivel educativo y empresas (~1 min)
    "ree_co2": ree_co2.run,                    # CO2 por MWh: emisiones y mix por CCAA (~10 s)
    "riesgo_sismico": riesgo_sismico.run,      # NCSE-02 por municipio y PGA 2015 del IGN (~15 s)
    "incendios": incendios.run,                # áreas quemadas EFFIS desde 2016 (~20 s)
    # --- Series para las previsiones de los modelos (03/12/2026) ---
    "mibgas": mibgas.run,                      # precio diario del gas en España desde 2016 (~30 s)
    "eurostat_precios": eurostat_precios.run,  # electricidad y gas para empresas, por semestre (~5 s)
    "ine_ipc": ine_ipc.run,                    # IPC mensual del agua de red desde 2002 (~2 s)
}

NUEVAS = ["clima_historico", "aqueduct", "banda_ancha", "ine_extra", "ree_co2",
          "riesgo_sismico", "incendios", "mibgas", "eurostat_precios", "ine_ipc"]

# Dependen de los ficheros de OpenStreetMap: se ejecutan en este orden y en un solo hilo.
# Las rejillas de clima usan osm/municipios.json para quitar los puntos en el mar.
CADENA_OSM = ["osm_pbf", "osm", "topografia", "inundaciones", "openmeteo", "clima_historico"]


def grupos_de_ejecucion(nombres: list[str]) -> list[list[str]]:
    """Cadena OSM (en orden) como un grupo y cada fuente independiente como otro."""
    cadena = [n for n in CADENA_OSM if n in nombres]
    sueltas = [[n] for n in nombres if n not in CADENA_OSM]
    return ([cadena] if cadena else []) + sueltas


def ejecutar_grupo(grupo: list[str], resumen: dict) -> None:
    for name in grupo:
        log.info("=" * 60 + f"\nFUENTE: {name}")
        inicio = time.monotonic()
        try:
            SOURCES[name]()
            resumen[name] = f"OK ({time.monotonic() - inicio:.0f} s)"
        except Exception as e:
            log.error("Fuente %s fallida: %s\n%s", name, e, traceback.format_exc())
            resumen[name] = f"ERROR: {e}"


def main() -> None:
    ap = argparse.ArgumentParser(description="Ingesta de fuentes al Data Lake (capa bronze)")
    ap.add_argument("--only", nargs="*", choices=SOURCES.keys())
    ap.add_argument("--nuevas", action="store_true",
                    help="solo las fuentes añadidas para el enunciado: " + ", ".join(NUEVAS))
    ap.add_argument("--paralelo", type=int, default=4,
                    help="fuentes que se descargan a la vez (1 = secuencial)")
    args = ap.parse_args()

    nombres = list(SOURCES)
    if args.nuevas:
        nombres = [n for n in nombres if n in NUEVAS]
    if args.only:
        nombres = [n for n in nombres if n in args.only]

    resumen: dict[str, str] = {}
    inicio = time.monotonic()
    grupos = grupos_de_ejecucion(nombres)
    with ThreadPoolExecutor(max_workers=max(1, args.paralelo)) as pool:
        for futuro in [pool.submit(ejecutar_grupo, g, resumen) for g in grupos]:
            futuro.result()

    log.info("RESUMEN DE LA INGESTA (%.0f s)", time.monotonic() - inicio)
    for k in nombres:
        log.info("  %-16s %s", k, resumen.get(k, "no ejecutada"))


if __name__ == "__main__":
    main()
