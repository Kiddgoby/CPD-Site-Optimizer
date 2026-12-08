"""Tests de src/models/comparar.py (prueba común de modelos) con datos inventados."""
from __future__ import annotations

import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

from src.models import comparar as cmp


def test_corte_de_demanda_excluye_el_mes_sin_confirmar(tmp_path, monkeypatch):
    ruta = tmp_path / "demanda.parquet"
    pd.DataFrame({"mes": pd.date_range("2026-08-01", periods=4, freq="MS"),
                  "demanda_mwh": [1000, 2000, 3000, 4000]}).to_parquet(ruta)
    monkeypatch.setattr(cmp, "DEMANDA", ruta)
    serie = cmp.cargar_demanda(pd.Period("2026-10", freq="M"))
    assert serie.index[-1] == pd.Timestamp("2026-10-01")
    assert serie.tolist() == [1, 2, 3]


def test_particion_60_20_20_en_orden():
    tr, va, te = cmp.particion_temporal(360)
    assert (tr.stop, va.stop - va.start, te.stop - te.start) == (216, 72, 72)
    assert tr.stop == va.start and va.stop == te.start
    assert [x.stop - x.start for x in cmp.particion_temporal(11)] == [7, 2, 2]
    with pytest.raises(cmp.DataValidationError):
        cmp.particion_temporal(5)


def test_metricas_del_ejemplo_de_clase():
    m = cmp.metricas_regresion([100, 120, 130, 90, 110], [110, 115, 140, 80, 100])
    assert m["mae"] == pytest.approx(9.0) and m["rmse"] == pytest.approx(np.sqrt(85))
    assert m["mape"] == pytest.approx(8.41, abs=0.01) and m["r2"] == pytest.approx(0.575)
    c = cmp.metricas_clasificacion([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9])
    assert c["pr_auc"] == pytest.approx(1.0) and c["roc_auc"] == pytest.approx(1.0)


def _fila(nombre, rmse, ref=False, autor="X"):
    return {"candidato": nombre, "autor": "referencia" if ref else autor, "sin_modelo": ref,
            "val": {"rmse": rmse}, "prueba": {"rmse": rmse}}


def test_regla_del_5_por_ciento():
    d = cmp.decidir("serie", [_fila("ref", 10, True), _fila("modelo", 9.6)])     # mejora 4 %: no compensa
    assert d["ganador"] == "ref" and d["es_modelo"] is False
    d = cmp.decidir("serie", [_fila("ref", 10, True), _fila("modelo", 9.0, autor="Yixin")])
    assert d["ganador"] == "modelo" and d["autor"] == "Yixin" and d["mejora_pct"] == pytest.approx(10)
    d = cmp.decidir("serie", [_fila("ref", 10, True)])
    assert d["es_modelo"] is False and "no hay candidatos" in d["motivo"]


def _serie(n=120, semilla=0):
    idx = pd.date_range("2010-01-01", periods=n, freq="MS")
    rng = np.random.default_rng(semilla)
    return pd.Series(20 + 10 * np.sin(2 * np.pi * idx.month / 12) + 0.1 * np.arange(n) + rng.normal(0, 0.5, n),
                     index=idx)


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Tareas inventadas y un paquete de candidatos temporal con casos buenos y malos."""
    rng = np.random.default_rng(1)
    X = pd.DataFrame({"log_poblacion": rng.normal(8, 1, 300), "senal": rng.normal(0, 1, 300)})
    y = pd.Series((X["senal"] + rng.normal(0, 0.3, 300) > 1.5).astype(int))
    bloque = pd.Series(np.repeat(["train", "val", "test"], [180, 60, 60]))

    def base():
        mens = cmp._refs_mensuales()
        return {
            "demanda": cmp.Tarea("demanda", "serie", lambda: _serie(), "demanda inventada", "GWh", referencias=mens),
            "temperatura": cmp.Tarea("temperatura", "serie", lambda: _serie(semilla=3), "temp", referencias=mens),
            "poblacion": cmp.Tarea("poblacion", "panel", lambda: pd.DataFrame(
                np.outer(np.linspace(100, 5000, 40), 1.01 ** np.arange(11)), columns=range(2015, 2026)),
                "pob", no_negativa=True, referencias=[("ultimo_valor", cmp._pob_ultimo, "último")]),
            "viabilidad": cmp.Tarea("viabilidad", "clasificacion", lambda: {"X": X, "y": y, "bloque": bloque},
                                    "clase", referencias=[("ordenar_por_poblacion", cmp._ordenar_por_poblacion, "")]),
        }
    monkeypatch.setattr(cmp, "tareas_base", base)
    monkeypatch.setattr(cmp, "SALIDA", tmp_path / "comparacion")
    monkeypatch.setattr(cmp, "FIGURAS", tmp_path / "img")
    pkg = tmp_path / "cands_prueba"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "_plantilla.py").write_text("raise RuntimeError('no se tiene que importar')")
    (pkg / "ana.py").write_text(textwrap.dedent('''
        import numpy as np, pandas as pd
        from sklearn.linear_model import LinearRegression, LogisticRegression
        AUTOR = "Ana"
        def tendencia_mes(s, h):
            idx = s.index.append(pd.date_range(s.index[-1], periods=h + 1, freq="MS")[1:])
            x = pd.get_dummies(idx.month, prefix="m").astype(float).assign(t=np.arange(len(idx)))
            return LinearRegression().fit(x[:len(s)], s.to_numpy()).predict(x[len(s):])
        def con_temperatura(s, h, contexto):
            t = contexto["serie"]("temperatura")
            assert t.index.max() <= s.index[-1], "le han pasado el futuro"
            assert len(contexto["fechas_futuras"]) == h
            return np.resize(s.to_numpy()[-12:], h)
        def mal_tamano(s, h):
            return np.zeros(h + 1)
        def explota(s, h):
            raise ZeroDivisionError("vaya")
        def logistica(Xtr, ytr, Xev):
            return LogisticRegression().fit(Xtr, ytr).predict_proba(Xev)[:, 1]
        CANDIDATOS = [
            {"tarea": "demanda", "nombre": "tendencia_mes", "predecir": tendencia_mes},
            {"tarea": "demanda", "nombre": "con_temperatura", "predecir": con_temperatura},
            {"tarea": "demanda", "nombre": "mal_tamano", "predecir": mal_tamano},
            {"tarea": "demanda", "nombre": "explota", "predecir": explota},
            {"tarea": "viabilidad", "nombre": "logistica", "predecir": logistica},
            {"tarea": "no_existe", "nombre": "perdido", "predecir": tendencia_mes},
        ]
    '''))
    (pkg / "luis.py").write_text(textwrap.dedent('''
        import numpy as np, pandas as pd
        AUTOR = "Luis"
        def cargar():
            idx = pd.date_range("2020-01-01", periods=60, freq="D")
            return pd.Series(np.arange(60, dtype=float), index=idx)
        TAREAS = {"lineal": {"tipo": "serie", "cargar": cargar, "descripcion": "recta"},
                  "demanda": {"tipo": "serie", "cargar": cargar, "descripcion": "pisa una existente"}}
        def recta(s, h):
            return s.to_numpy()[-1] + np.arange(1, h + 1)
        CANDIDATOS = [{"tarea": "lineal", "nombre": "recta", "predecir": recta}]
    '''))
    (pkg / "roto.py").write_text("import modulo_que_no_existe\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "cands_prueba"
    for m in [m for m in sys.modules if m.startswith("cands_prueba")]:
        del sys.modules[m]


def test_comparacion_completa(entorno):
    sal = cmp.run(paquete=entorno)
    por = {r["tarea"]: r for r in sal["tareas"]}
    assert set(por) == {"demanda", "viabilidad", "lineal"}     # temperatura y población: sin candidatos, se saltan
    dem = {f["candidato"]: f for f in por["demanda"]["filas"]}
    assert "error" not in dem["tendencia_mes"] and "error" not in dem["con_temperatura"]
    assert "forma" in dem["mal_tamano"]["error"] and "ZeroDivisionError" in dem["explota"]["error"]
    assert por["demanda"]["decision"]["ganador"] == "tendencia_mes"         # la serie tiene tendencia: gana el modelo
    assert por["lineal"]["decision"]["ganador"] == "recta"                   # tarea nueva de una sola persona
    assert por["viabilidad"]["decision"]["metrica"] == "pr_auc"
    assert por["viabilidad"]["bloques"]["prueba"]["n"] == 60
    errores = " ".join(e["error"] for e in sal["errores"])
    assert "tarea desconocida 'no_existe'" in errores and "ya existe" in errores and "importar" in errores
    assert sal["autores"] == ["Ana", "Luis"]
    assert (cmp.SALIDA / "informe.md").read_text(encoding="utf-8").count("## ") >= 4
    csv = pd.read_csv(cmp.SALIDA / "resultados.csv")
    assert csv["ganador"].sum() == 3 and (cmp.FIGURAS / "resumen.png").exists()


def test_filtros_por_tarea_y_autor(entorno):
    sal = cmp.run(["temperatura"], paquete=entorno, guardar=False)       # pedida a mano: sale aunque no haya candidatos
    assert [r["tarea"] for r in sal["tareas"]] == ["temperatura"]
    assert sal["tareas"][0]["decision"]["es_modelo"] is False
    sal = cmp.run(autores_pedidos=["luis"], paquete=entorno, guardar=False)
    assert [r["tarea"] for r in sal["tareas"]] == ["lineal"]
    with pytest.raises(cmp.DataValidationError):
        cmp.run(["inventada"], paquete=entorno, guardar=False)


def test_candidatos_reales_se_cargan():
    tareas, cands, errores = cmp.descubrir()
    assert not errores
    assert {"temperatura", "precio", "demanda", "poblacion", "viabilidad"} <= set(tareas)
    assert any(c.autor == "Marc" for c in cands)


def test_candidatos_de_arnau_con_series_inventadas(tmp_path, monkeypatch):
    from src.models.candidatos import arnau_prevision as ap
    idx = pd.date_range("2005-01-01", periods=150, freq="MS")
    rng = np.random.default_rng(2)
    val = 50 + 10 * np.sin(2 * np.pi * idx.month / 12) + 0.05 * np.arange(150) + rng.normal(0, 0.5, 150)
    for fichero, col in (("serie_agua_ipc.parquet", "ipc_agua"), ("serie_gas.parquet", "precio_eur_mwh")):
        pd.DataFrame({"mes": idx, col: val}).to_parquet(tmp_path / fichero)
    monkeypatch.setattr(ap, "PROCESSED_DIR", tmp_path)
    s = pd.Series(val, index=idx)
    p = ap.gradient_boosting(ap._params(0.1, 7, 10))(s.iloc[:100], 24)
    assert p.shape == (24,) and np.isfinite(p).all() and (p > 0).all()
    assert p.min() >= s.iloc[:100].min() / 2 and p.max() <= s.iloc[:100].max() * 2     # salvaguarda del nivel
    assert abs(p.mean() - s.iloc[100:124].mean()) < 0.2 * s.mean()                    # la estacionalidad se aprende
    assert len(ap.TAREAS["agua"]["cargar"]()) == 150
    with pytest.raises(ValueError):
        ap.gradient_boosting(ap._params(0.1, 7, 10))(s.iloc[:100] - 100, 12)          # valores <= 0: no hay logaritmo


def test_modelo_que_falla_no_se_confunde_con_tarea_sin_candidatos():
    f = _fila("gb", 0)
    f.pop("val"); f.pop("prueba"); f["error"] = "ValueError: historia demasiado corta"
    d = cmp.decidir("serie", [_fila("ref", 10, True), f])
    assert d["es_modelo"] is False and "no se pueden evaluar" in d["motivo"] and "gb" in d["motivo"]


def test_clima_de_arnau_con_serie_inventada():
    from src.models.candidatos import arnau_prevision as ap
    s = _serie(240).asfreq("MS")
    base = ap.climatologia_tendencia(s, 24)
    gb = ap.gradient_boosting_clima()(s, 24)
    assert base.shape == gb.shape == (24,) and np.isfinite(gb).all()
    real = 20 + 10 * np.sin(2 * np.pi * np.asarray(pd.date_range(s.index[-1], periods=25, freq="MS")[1:].month) / 12) \
        + 0.1 * np.arange(240, 264)
    assert np.abs(base - real).mean() < 1.5          # climatología + tendencia sigue la serie
