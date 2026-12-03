"""Tests de src/models/forecasting.py y src/etl/series_temporales.py con datos inventados."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.etl.series_temporales import clima_mensual, precio_diario
from src.models import forecasting as fc


def test_metricas_del_ejemplo_de_clase():
    # "Let's analyse something": ventas reales y predichas de 5 días
    m = fc.metricas([100, 120, 130, 90, 110], [110, 115, 140, 80, 100])
    assert m["mae"] == pytest.approx(9.0)
    assert m["mse"] == pytest.approx(85.0)
    assert m["rmse"] == pytest.approx(np.sqrt(85))
    assert m["mape"] == pytest.approx(8.41, abs=0.01)
    assert m["r2"] == pytest.approx(0.575)


def test_particion_temporal_60_20_20_en_orden():
    tr, va, te = fc.particion_temporal(360)
    assert (tr.stop, va.stop - va.start, te.stop - te.start) == (216, 72, 72)
    assert tr.stop == va.start and va.stop == te.start      # contiguos: el futuro no entra en el pasado
    tr, va, te = fc.particion_temporal(154)
    assert (tr.stop, va.stop - va.start, te.stop - te.start) == (92, 31, 31)
    with pytest.raises(fc.DataValidationError):
        fc.particion_temporal(5)


def _serie_mensual(n=144, tendencia=0.0, ruido=0.3, semilla=0):
    idx = pd.date_range("2010-01-01", periods=n, freq="MS")
    rng = np.random.default_rng(semilla)
    estacional = 10 * np.sin(2 * np.pi * (idx.month - 4) / 12)
    return pd.Series(15 + estacional + tendencia * np.arange(n) + rng.normal(0, ruido, n), index=idx)


def test_regla_sin_modelo_si_no_mejora_un_5_por_ciento():
    # serie sin tendencia: la media de cada mes ya es casi perfecta, no compensa un modelo
    ev = fc.evaluar(_serie_mensual(), fc.metodos_mensuales())
    assert ev["eleccion"]["es_modelo"] is False
    # serie con tendencia fuerte: la regresión con tendencia gana de sobra
    ev = fc.evaluar(_serie_mensual(tendencia=0.2), fc.metodos_mensuales())
    assert ev["eleccion"]["es_modelo"] is True
    assert ev["eleccion"]["mejora_pct"] >= 100 * fc.MEJORA_MINIMA


def test_metodos_devuelven_el_horizonte_pedido():
    s = _serie_mensual()
    for m in fc.metodos_mensuales():
        p = m.predecir(s, 30)
        assert len(p) == 30 and np.isfinite(p).all(), m.nombre
    assert np.allclose(fc.ingenuo_estacional(12)(s, 12), s.to_numpy()[-12:])


def test_quitar_mes_incompleto():
    s = _serie_mensual(n=25) + 100
    s.iloc[-1] = 20                                          # el mes en curso, a medias
    assert len(fc.quitar_mes_incompleto(s)) == 24
    assert len(fc.quitar_mes_incompleto(s.iloc[:-1])) == 24  # si está completo no se toca


def test_clima_mensual_y_dias_de_free_cooling():
    idx = pd.date_range("2020-01-01", "2020-02-29", freq="D")
    d = pd.DataFrame({"T2M": np.where(idx.month == 1, 10.0, 17.5), "T2M_MAX": 20.0, "PRECTOTCORR": 1.0}, index=idx)
    m = clima_mensual(d)
    ene, feb = m.iloc[0], m.iloc[1]
    assert ene["temp_media_c"] == 10 and ene["dias_free_cooling"] == 31 and ene["precipitacion_mm"] == 31
    assert feb["dias_free_cooling"] == 29 and feb["dias_free_cooling_mas_1c"] == 0  # 17,5 + 1 >= 18


def test_precio_diario_quita_dias_incompletos():
    horas = pd.DataFrame({"fecha": ["2024-01-01"] * 24 + ["2024-01-02"] * 5, "tipo": "spot",
                          "precio_eur_mwh": list(range(24)) + [50] * 5})
    p = precio_diario(horas)
    assert len(p) == 1 and p["precio_medio"].iloc[0] == pytest.approx(11.5)
    assert p["precio_min"].iloc[0] == 0 and p["precio_max"].iloc[0] == 23


def test_no_negativos_recorta_a_cero():
    s = pd.Series(np.r_[np.zeros(30), -np.ones(6)], index=pd.date_range("2020-01-01", periods=36, freq="MS"))
    for m in fc.no_negativos(fc.metodos_mensuales()[:2]):
        assert (m.predecir(s, 12) >= 0).all()


def test_poblacion_metodos_y_particion_7_2_2():
    anios = list(range(2015, 2026))
    crece = 1000 * 1.02 ** np.arange(11)                      # municipio que crece un 2 % al año
    baja = np.linspace(500, 400, 11)                          # municipio que pierde población
    P = pd.DataFrame([crece, baja, np.full(11, 50.0)], columns=anios, index=["1", "2", "3"])
    ev = fc.evaluar_panel(P, fc.metodos_poblacion())
    b = ev["bloques"]
    assert (b["entrenamiento"]["n"], b["validacion"]["n"], b["prueba"]["n"]) == (7, 2, 2)
    assert b["prueba"]["hasta"] == "2025"
    H = P.to_numpy()
    assert fc.pob_crecimiento(None)(H, 1)[0, 0] == pytest.approx(crece[-1] * 1.02)   # crecimiento medio exacto
    assert fc.pob_ultimo(H, 3)[2].tolist() == [50, 50, 50]
    assert (fc.pob_tendencia_lineal(H, 10) >= 0).all()
    assert fc.pob_regresion_global(H, 5).shape == (3, 5)


def test_sesgo_en_las_metricas():
    assert fc.metricas([10, 10, 10], [8, 8, 8])["sesgo"] == pytest.approx(-2)
