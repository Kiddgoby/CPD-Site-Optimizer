"""
Previsiones a 10 años con los métodos elegidos en la comparación de modelos.

Lee docs/comparacion/elegidos.json (python -m src.models.eleccion), entrena el
método elegido de cada serie con **toda** la historia disponible y prevé los
próximos 10 años. El método es el mismo código que pasó la prueba común
(src/models/candidatos/), así que lo que se publica es exactamente lo que se
evaluó.

Salidas en data/gold/:
    prevision_series.parquet        series nacionales: serie, fecha, valor, tipo (real / prevision), origen
    prevision_demanda.parquet       demanda eléctrica de España (la lee la aplicación)
    prevision_poblacion_municipio.parquet   población de cada municipio año a año
    prevision_precio_electricidad.parquet,
    prevision_factor_emision.parquet         precio y CO2 por comunidad (src/previsiones/por_comunidad.py)

    python -m src.previsiones.finales
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import WAREHOUSE_DIR
from src.models import comparar as cmp
from src.models.eleccion import ELEGIDOS

log = logging.getLogger("previsiones")
HORIZONTE_MESES = 120
HORIZONTE_ANIOS = 10
# tarea de la comparación -> nombre de la serie en prevision_series.parquet
SERIES = {
    "demanda": "F1_demanda",
    "precio_mensual": "F2_precio_electricidad",
    "co2": "F3_co2",
    "agua": "F4_agua",
    "gas": "F5_gas",
    "temperatura": "clima_temperatura",
    "lluvia": "clima_lluvia",
    "calor_extremo": "clima_calor_extremo",
    "humedad": "clima_humedad",
}


def _candidato(candidatos, tarea: str, metodo: str, autor: str):
    for c in candidatos:
        if c.tarea == tarea and c.nombre == metodo and c.autor == autor:
            return c
    raise KeyError(f"No encuentro el método elegido {metodo} ({autor}) de la tarea {tarea}")


def _origen(e: dict) -> str:
    quien = "regla sin modelo" if not e["es_modelo"] else e["autor"]
    return f"{e['metodo']} ({quien}) · {e['veredicto']}"


def series(elegidos: dict, tareas, candidatos) -> pd.DataFrame:
    partes = []
    for tarea, nombre in SERIES.items():
        e = elegidos.get(tarea)
        if e is None or tarea not in tareas:
            log.warning("%s: no está en la elección, se salta", tarea)
            continue
        t = tareas[tarea]
        s = t.cargar().dropna()
        c = _candidato(candidatos, tarea, e["metodo"], e["autor"])
        p = cmp._llamar(c, t, tareas, s, HORIZONTE_MESES)
        futuras = cmp._futuras(s, HORIZONTE_MESES)
        partes.append(pd.DataFrame({"serie": nombre, "fecha": s.index, "valor": s.to_numpy(float), "tipo": "real"}))
        partes.append(pd.DataFrame({"serie": nombre, "fecha": futuras, "valor": p, "tipo": "prevision"}))
        partes[-1]["origen"] = partes[-2]["origen"] = _origen(e)
        log.info("%s: %s, %d meses de historia -> %d previstos", nombre, e["metodo"], len(s), HORIZONTE_MESES)
    tabla = pd.concat(partes, ignore_index=True)
    tabla["p10"] = tabla["p90"] = np.nan          # sin bandas: el formato las permite vacías
    return tabla[["serie", "fecha", "valor", "p10", "p90", "tipo", "origen"]]


def poblacion(elegidos: dict, tareas, candidatos) -> pd.DataFrame:
    e = elegidos["poblacion"]
    t = tareas["poblacion"]
    P = t.cargar()
    c = _candidato(candidatos, "poblacion", e["metodo"], e["autor"])
    p = cmp._llamar(c, t, tareas, P.to_numpy(float), HORIZONTE_ANIOS)
    anios = range(int(P.columns[-1]) + 1, int(P.columns[-1]) + 1 + HORIZONTE_ANIOS)
    tabla = pd.DataFrame(p, index=P.index, columns=list(anios)).rename_axis("ine").reset_index()
    tabla = tabla.melt(id_vars="ine", var_name="anio", value_name="poblacion_prevista")
    tabla["ultimo_dato"] = tabla["ine"].map(P.iloc[:, -1])
    tabla["origen"] = _origen(e)
    log.info("población: %s, %d municipios, %d-%d", e["metodo"], len(P), anios[0], anios[-1])
    return tabla


def run(gold: Path = WAREHOUSE_DIR) -> dict[str, Path]:
    if not ELEGIDOS.is_file():
        raise FileNotFoundError(f"Falta {ELEGIDOS}: ejecuta antes python -m src.models.eleccion")
    elegidos = {e["tarea"]: e for e in json.loads(ELEGIDOS.read_text(encoding="utf-8"))}
    tareas, candidatos, errores = cmp.descubrir()
    for err in errores:
        log.warning("candidato con error: %s", err)
    salidas = {}
    tabla = series(elegidos, tareas, candidatos)
    salidas["series"] = gold / "prevision_series.parquet"
    tabla.to_parquet(salidas["series"], index=False)

    dem = tabla[(tabla["serie"] == "F1_demanda") & (tabla["tipo"] == "prevision")]
    salidas["demanda"] = gold / "prevision_demanda.parquet"
    pd.DataFrame({"mes": pd.to_datetime(dem["fecha"]).to_numpy(), "demanda_prevista_gwh": dem["valor"].to_numpy(),
                  "metodo": elegidos["demanda"]["metodo"]}).to_parquet(salidas["demanda"], index=False)

    salidas["poblacion"] = gold / "prevision_poblacion_municipio.parquet"
    poblacion(elegidos, tareas, candidatos).to_parquet(salidas["poblacion"], index=False)

    # precio y CO2 por comunidad, en el formato que lee el simulador
    from src.previsiones import contrato, por_comunidad
    municipios = pd.read_parquet(gold / "dash_municipios.parquet", columns=["ccaa", "co2_kg_mwh"])
    energia = pd.read_parquet(gold / "dash_ccaa_energia.parquet")
    for clave, t in por_comunidad.construir(tabla, municipios, energia).items():
        salidas[clave] = contrato.guardar(t, clave, gold, set(municipios["ccaa"].dropna()))
    for k, v in salidas.items():
        log.info("%s -> %s", k, v.name)
    return salidas


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, default=WAREHOUSE_DIR)
    run(ap.parse_args(argv).gold)


if __name__ == "__main__":
    main()
