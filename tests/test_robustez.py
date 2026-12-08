"""Tests de src/models/robustez.py (validación con varios cortes) con datos inventados."""
import numpy as np
import pytest

from src.models import comparar as cmp
from src.models import robustez as rb


def test_cortes_dentro_de_la_validacion_y_el_ultimo_es_el_oficial():
    for n in (120, 154, 360):
        o, h = rb.origenes(n)
        tr, va, _ = cmp.particion_temporal(n)
        assert h == va.stop - va.start
        assert o[-1] == tr.stop and len(o) == rb.CORTES
        assert all(x + h <= va.stop for x in o)                 # nunca entra en la prueba
        assert o[0] == round(rb.DESDE * n)


def _f(nombre, valor, ref=False):
    return {"candidato": nombre, "autor": "referencia" if ref else "X", "sin_modelo": ref, "valor": valor}


def test_misma_regla_del_5_por_ciento():
    d = rb.decidir("serie", [_f("ref", 10, True), _f("m", 9.6)])
    assert d["es_modelo"] is False and d["mejora_pct"] == pytest.approx(4)
    d = rb.decidir("serie", [_f("ref", 10, True), _f("m", 9.0)])
    assert d["es_modelo"] is True and d["ganador"] == "m"
    d = rb.decidir("clasificacion", [_f("ref", 0.40, True), _f("m", 0.44)])   # PR-AUC: mayor es mejor
    assert d["es_modelo"] is True and d["mejora_pct"] == pytest.approx(10)


def test_serie_con_varios_cortes():
    import pandas as pd
    idx = pd.date_range("2000-01-01", periods=150, freq="MS")
    s = pd.Series(10 + np.sin(2 * np.pi * idx.month / 12), index=idx)
    t = cmp.Tarea("x", "serie", lambda: s, "prueba", referencias=cmp._refs_mensuales())
    cands = [cmp.Candidato("x", n, "referencia", f, d, sin_modelo=True) for n, f, d in t.referencias]
    info, filas = rb._serie_o_panel(t, cands, {"x": t})
    assert len(info["cortes"]) == rb.CORTES and all(len(f["por_corte"]) == rb.CORTES for f in filas)
