"""Tests de src/models/prevision.py (F1-F6 y calendario de refrigeración), de src/etl/series_modelos.py
y del ajuste fino de src/models/clasificador.py, con datos inventados."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.etl import series_modelos as sm
from src.models import clasificador, split
from src.models import prevision as pv


def _serie(n=120, tendencia=0.002, semilla=0, inicio="2014-01-01"):
    idx = pd.date_range(inicio, periods=n, freq="MS")
    rng = np.random.default_rng(semilla)
    log_y = 4 + 0.1 * np.sin(2 * np.pi * idx.month / 12) + tendencia * np.arange(n) + rng.normal(0, 0.02, n)
    return pd.Series(np.exp(log_y), index=idx)


# ------------------------------------------------------------------ F1-F5
def test_ajustar_no_ve_nada_despues_del_corte():
    s = _serie()
    L, idx = np.log(s.to_numpy()), s.index
    p = pv.REJILLA[0]
    a = pv.ajustar(L, idx, None, None, 72, p, con_cuantiles=False)
    L2 = L.copy()
    L2[72:] += 5                                 # el futuro cambia por completo
    b = pv.ajustar(L2, idx, None, None, 72, p, con_cuantiles=False)
    fila = np.array([pv._fila(L, 72, idx[72].month, 0.0, None)])
    assert a.central.predict(fila) == pytest.approx(b.central.predict(fila))


def test_recursivo_respeta_la_salvaguarda_de_nivel():
    class Disparado:                             # un modelo que siempre predice una subida enorme
        def predict(self, X):
            return np.full(len(X), 3.0)
    s = _serie(60)
    L = np.log(s.to_numpy())
    idx = s.index.append(pd.date_range(s.index[-1] + pd.offsets.MonthBegin(1), periods=48, freq="MS"))
    camino, _ = pv.recursivo(Disparado(), L, idx, None, None, 48)
    assert camino.max() <= L.max() + pv.MARGEN_NIVEL + 1e-9


def test_recortado_no_sale_del_rango_de_entrenamiento():
    class Fijo:
        def predict(self, X):
            return np.array([-9.0, 0.5, 9.0])
    r = pv.Recortado(Fijo(), np.array([-1.0, 0.0, 1.0]))
    assert list(r.predict(np.zeros((3, 1)))) == [-1.0, 0.5, 1.0]


def test_banda_contiene_el_centro_y_se_abre_con_el_horizonte():
    h = 24
    centro = np.full(h, 100.0)
    log_c = np.log(centro)
    bandas = {0.1: log_c - 0.05, 0.9: log_c + 0.05}
    bajo, alto = pv._banda(centro, log_c, bandas, 0.01, np.log(np.array([50.0, 150.0])))
    assert np.all(bajo <= centro) and np.all(alto >= centro)
    assert (alto - bajo)[-1] > (alto - bajo)[0]
    assert alto.max() <= 300 + 1e-9             # techo: máximo de la historia × 2


def test_calibrar_banda_ensancha_si_la_realidad_se_sale():
    centro = np.full(12, 100.0)
    log_c = np.log(centro)
    bandas = {0.1: log_c - 0.01, 0.9: log_c + 0.01}
    assert pv.calibrar_banda(centro * 1.2, centro, log_c, bandas) > 0
    assert pv.calibrar_banda(centro, centro, log_c, bandas) <= 0


def test_exogena_sin_fuga():
    s = _serie(96, inicio="2016-01-01")
    ex = pv.Exogena(s, pv.REJILLA[0])
    corte = s.index[59]
    idx = s.index.append(pd.date_range(s.index[-1] + pd.offsets.MonthBegin(1), periods=12, freq="MS"))
    a = ex.camino(idx, corte, corte)
    s2 = s.copy()
    s2.iloc[60:] *= 10                          # lo posterior al corte no puede influir
    b = pv.Exogena(s2, pv.REJILLA[0]).camino(idx, corte, corte)
    assert np.allclose(a, b)
    assert np.allclose(a[:60], np.log(s.to_numpy()[:60]))


def test_evaluar_serie_reserva_60_20_20_y_preve_hasta_el_final():
    s = _serie(130)
    cfg = pv.Serie("FX", "prueba", "u", lambda: s)
    met, tabla = pv.evaluar_serie(cfg, {}, reentrenar_todo=False)
    b = met["bloques"]
    assert (b["entrenamiento"]["n"], b["validacion"]["n"], b["prueba"]["n"]) == (78, 26, 26)
    assert b["entrenamiento"]["hasta"] < b["validacion"]["desde"] < b["prueba"]["desde"]
    assert met["entrenado_con"] == "60 %"
    fut = tabla[tabla["tipo"] == "prevision"]
    assert fut["fecha"].max() == pd.Timestamp(f"{pv.ANIO_FIN}-12-01")
    assert fut[["valor", "p10", "p90"]].notna().all().all()
    assert (fut["p10"] <= fut["valor"]).all() and (fut["valor"] <= fut["p90"]).all()
    assert met["metodo_app"] in ("gradient_boosting", met["referencia"])
    # lo predicho en validación y prueba se guarda junto al dato real, en sus fechas
    for bloque, n in (("validacion", 26), ("prueba", 26)):
        ev = tabla[tabla["tipo"] == bloque]
        assert len(ev) == n and ev["real"].notna().all()
        assert ev["fecha"].min() == pd.Timestamp(b[bloque]["desde"])


# ------------------------------------------------------------------ refrigeración
def test_semaforo():
    r = pv.semaforo(np.array([25.0, 29.0, 31.0]), np.array([28.0, 31.0, 33.0]), 30.0)
    assert list(r) == ["verde", "ambar", "rojo"]


def test_tramos_une_el_invierno_que_cruza_el_anio():
    modos = ["aire"] * 3 + ["adiabatica"] * 6 + ["aire"] * 3
    assert pv.tramos(modos) == "aire: oct-mar; adiabatica: abr-sep"
    assert pv.tramos(["aire"] * 12) == "aire: todo el año"
    assert pv.tramos(["a", "b"] * 6).startswith("a: ene, mar")


def _clima_dos_puntos():
    filas = []
    for anio in range(pv.ANIO_FIN - 9, pv.ANIO_FIN + 1):
        for mes in range(1, 13):
            verano = mes in (6, 7, 8, 9)
            for punto, lat, caliente in (("sevilla", 37.4, True), ("norte", 43.3, False)):
                tmax = (41.0 if verano else 22.0) if caliente else 24.0
                tw = (24.0 if verano else 15.0) if caliente else 17.0
                fecha = pd.Timestamp(anio, mes, 1)
                for var, v in (("temp_max_mes_c", tmax), ("bulbo_humedo_max_c", tw)):
                    filas.append({"punto": punto, "lat": lat, "lon": -5.0, "fecha": fecha, "variable": var,
                                  "p10": v - 1, "p50": v, "p90": v + 1})
    return pd.DataFrame(filas)


def test_calendario_sevilla_en_julio_no_puede_usar_aire_exterior():
    cal = pv.calendario(_clima_dos_puntos())
    sev = cal[cal["punto"] == "sevilla"].set_index("mes")
    assert sev.loc[7, "riesgo_aire_exterior"] == "rojo"
    assert sev.loc[7, "modo_recomendado"] == "adiabatica"
    assert sev.loc[1, "modo_recomendado"] == "aire_exterior"
    norte = cal[cal["punto"] == "norte"]
    assert (norte["modo_recomendado"] == "aire_exterior").all()
    assert pv.tramos(sev.sort_index()["modo_recomendado"].tolist()) == "aire_exterior: oct-may; adiabatica: jun-sep"


# ------------------------------------------------------------------ ETL
def test_bulbo_humedo_stull():
    # ejemplo del artículo de Stull (2011): 20 ºC y 50 % de humedad -> 13,7 ºC
    assert float(sm.bulbo_humedo(20.0, 50.0)) == pytest.approx(13.7, abs=0.1)
    assert float(sm.bulbo_humedo(30.0, 99.0)) == pytest.approx(30.0, abs=0.5)


def test_precio_mensual_quita_meses_incompletos():
    # como el silver ree_precio_hora: una fila por hora, con el día en «fecha»
    horas = pd.date_range("2026-01-01", periods=31 * 24, freq="h").append(
        pd.date_range("2026-02-01", periods=10 * 24, freq="h"))
    horas = pd.DataFrame({"tipo": "spot", "fecha": horas.strftime("%Y-%m-%d"), "hora_local": horas.hour,
                          "precio_eur_mwh": 50.0})
    out = sm.precio_mensual(horas)
    assert list(out["mes"]) == [pd.Timestamp("2026-01-01")]
    assert out["dias"].iloc[0] == 31


def test_clima_refrigeracion_por_mes():
    idx = pd.date_range("2020-07-01", "2020-07-31", freq="D")
    d = pd.DataFrame({"T2M": 28.0, "T2M_MAX": [36.0] * 5 + [30.0] * 26, "RH2M": 40.0}, index=idx)
    out = sm.clima_refrigeracion(d)
    assert len(out) == 1
    assert out["temp_max_mes_c"].iloc[0] == 36.0
    assert out["dias_mas_35c"].iloc[0] == 5
    assert out["bulbo_humedo_max_c"].iloc[0] < 28.0


# ------------------------------------------------------------------ M1: ajuste fino
def test_rejilla_fina_y_cv_agrupada():
    rej = clasificador.rejilla_fina()
    assert len(rej) == 24 and {"balanced", None} == {p["class_weight"] for p in rej}
    rng = np.random.default_rng(0)
    n = 600
    df = pd.DataFrame({"x": rng.normal(size=n), split.GRUPO: np.repeat([f"p{i}" for i in range(20)], 30)})
    df[split.ETIQUETA] = (df["x"] + rng.normal(0, 0.3, n) > 1.5).astype(int)
    pr = clasificador.cv_agrupada(clasificador.gradient_boosting(rej[0]), df, ["x"])
    assert len(pr) == 5 and np.mean(pr) > df[split.ETIQUETA].mean()
