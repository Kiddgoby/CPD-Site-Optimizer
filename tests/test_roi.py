"""Retorno de la inversión: flujos, VAN, TIR, recuperación y escenarios."""
import pytest

from src.models import roi


def test_van_y_tir_de_un_caso_conocido():
    caja = roi.flujos(100, 30, 5)
    assert caja == [-100, 30, 30, 30, 30, 30]
    assert roi.van(caja, 0) == pytest.approx(50)
    assert roi.tir(caja) == pytest.approx(15.24, abs=0.05)
    assert roi.van(caja, roi.tir(caja)) == pytest.approx(0, abs=0.1)


def test_recuperacion_dentro_y_fuera_de_la_vida_util():
    assert roi.recuperacion(100, 25, 10) == 4
    assert roi.recuperacion(100, 5, 10) is None
    assert roi.recuperacion(100, -1, 10) is None


def test_sin_cambio_de_signo_no_hay_tir():
    assert roi.tir([-100, -10, -10]) is None


def test_ingresos_por_kw_contratado():
    # 10 MW IT, 80 % ocupado, 100 €/kW/mes -> 10.000 kW × 0,8 × 100 × 12
    assert roi.ingresos(10, 100, 80) == pytest.approx(9_600_000)


def test_pesimista_nunca_mejor_que_optimista():
    coste = {"total": {"min": 5e6, "max": 9e6}, "partidas": {"electricidad": {"min": 3e6, "max": 6e6}}}
    r = roi.retorno(200, coste, 20, "colocation")
    assert r["pesimista"]["flujo_anual"] < r["optimista"]["flujo_anual"]
    assert r["pesimista"]["van"] < r["optimista"]["van"]
    assert r["pesimista"]["roi_pct"] < r["optimista"]["roi_pct"]
    assert roi.retorno(None, coste, 20, "colocation") is None
    assert roi.retorno(200, {"total": None}, 20, "colocation") is None


def test_refacturacion_de_la_energia():
    coste = {"total": {"min": 5e6, "max": 9e6}, "partidas": {"electricidad": {"min": 3e6, "max": 6e6}}}
    r = roi.retorno(200, coste, 20, "colocation", pue=1.5)
    assert r["pesimista"]["electricidad_refacturada"] == pytest.approx(4e6)  # 6 M€ ÷ 1,5: solo la IT
    assert r["optimista"]["electricidad_refacturada"] == pytest.approx(3e6)  # toda la factura
