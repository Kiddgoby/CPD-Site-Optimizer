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


def test_particion_fija_no_depende_de_la_version_de_sklearn(tmp_path, monkeypatch):
    import pandas as pd
    from src.models import split
    df = pd.DataFrame({"ine": ["01001", "01002", "08019"], "provincia": ["A", "A", "B"],
                       split.ETIQUETA: [0, 1, 0]})
    ruta = tmp_path / "p.csv"
    pd.DataFrame({"ine": ["01001", "01002", "08019"], "pliegue": [0, 1, 3]}).to_csv(ruta, index=False)
    monkeypatch.setattr(split, "PARTICION_FIJA", ruta)
    assert split.pliegues(df).tolist() == [0, 1, 3]
    partes = split.particionar(df)
    assert [len(partes[b]) for b in ("test", "val", "train")] == [1, 1, 1]
    assert split.PARTICION_FIJA.name == "p.csv"


def test_fichero_de_particion_del_repo():
    import pandas as pd
    from src.models import split
    p = pd.read_csv(split.PARTICION_FIJA, dtype={"ine": str})
    assert p["ine"].is_unique and set(p["pliegue"]) == {0, 1, 2, 3, 4}
    assert (p.groupby("provincia")["pliegue"].nunique() == 1).all()      # una provincia, un solo grupo
