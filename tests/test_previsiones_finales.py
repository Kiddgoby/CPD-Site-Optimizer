"""Tests de la elección de métodos (src/models/eleccion.py) y de las previsiones finales."""
import json

import numpy as np
import pandas as pd
import pytest

from src.models import eleccion


def _t(filas, tipo="serie"):
    return {"tarea": "x", "tipo": tipo, "filas": filas}


def _f(n, valor, ref=False, mejora=None, autor="Marc"):
    f = {"candidato": n, "autor": "referencia" if ref else autor, "sin_modelo": ref, "valor": valor}
    if mejora is not None:
        f["mejora_pct"] = mejora
    return f


def test_empate_usa_el_modelo_y_peor_usa_la_referencia():
    ofi = _t([{"candidato": "m", "autor": "Marc", "sin_modelo": False, "mejora_pct": -2.0}])
    d = eleccion.decidir(ofi, _t([_f("ref", 10, True), _f("m", 9.95, mejora=0.5)]))
    assert d["es_modelo"] and d["metodo"] == "m" and d["veredicto"].startswith("empate")
    d = eleccion.decidir(ofi, _t([_f("ref", 10, True), _f("m", 10.5, mejora=-5)]))
    assert not d["es_modelo"] and d["metodo"] == "ref" and d["veredicto"] == "los modelos son peores"


def test_gana_claro_solo_si_mejora_5_en_las_dos():
    ofi = _t([{"candidato": "m", "autor": "Marc", "sin_modelo": False, "mejora_pct": 10.0}])
    d = eleccion.decidir(ofi, _t([_f("ref", 10, True), _f("m", 9, mejora=10)]))
    assert d["veredicto"] == "gana claro"
    ofi["filas"][0]["mejora_pct"] = 3.0
    assert eleccion.decidir(ofi, _t([_f("ref", 10, True), _f("m", 9, mejora=10)]))["veredicto"].startswith("empate")


def test_clasificacion_mayor_es_mejor():
    ofi = _t([{"candidato": "cb", "autor": "Yixin", "sin_modelo": False, "mejora_pct": 4.0}], "clasificacion")
    d = eleccion.decidir(ofi, _t([_f("pob", 0.44, True), _f("cb", 0.45, mejora=1.5, autor="Yixin")],
                                 "clasificacion"))
    assert d["metodo"] == "cb" and d["autor"] == "Yixin"


def test_modelo_que_no_se_entrena():
    ofi = _t([])
    d = eleccion.decidir(ofi, _t([_f("ref", 10, True), {"candidato": "gb", "autor": "Arnau",
                                                         "sin_modelo": False, "error": "corta"}]))
    assert d["metodo"] == "ref" and "no se puede entrenar" in d["veredicto"]


def test_eleccion_publicada_es_coherente():
    from src.models import comparar as cmp
    if not (cmp.SALIDA / "elegidos.json").is_file():
        pytest.skip("sin elegidos.json")
    elegidos = json.loads((cmp.SALIDA / "elegidos.json").read_text(encoding="utf-8"))
    assert {e["tarea"] for e in elegidos} >= {"demanda", "poblacion", "viabilidad", "co2"}
    assert all(e["autor"] in {"Arnau", "Marc", "Yixin"} for e in elegidos if e["es_modelo"])
