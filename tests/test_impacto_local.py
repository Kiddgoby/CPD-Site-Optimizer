"""Impacto local: porcentajes frente al consumo del municipio y de la comunidad."""
import pytest

from src.models import impacto_local as il


def test_niveles_por_umbral():
    assert il.nivel(None) is None
    assert il.nivel(0.5) == "bajo"
    assert il.nivel(1) == "moderado"
    assert il.nivel(49.9) == "alto"
    assert il.nivel(50) == "muy alto"


def test_reparto_por_poblacion_y_agua_domestica():
    # Comunidad: 1.000 GWh y 1 M hab.; municipio de 10.000 hab. -> 10.000 MWh
    sim = {"energia_mwh": 1_000, "agua_m3": 365}
    r = il.impacto(sim, 10_000, "Cataluña", {"demanda_gwh": 1_000, "anio": 2025, "poblacion": 1_000_000})
    assert r["electricidad"]["pct_ccaa"] == pytest.approx(0.1)
    assert r["electricidad"]["pct_municipio"] == pytest.approx(10)
    assert r["electricidad"]["nivel"] == "alto"
    # 10.000 hab. × 100 L/día (Cataluña) × 365 / 1000 = 365.000 m³
    assert r["agua"]["pct_municipio"] == pytest.approx(0.1)
    assert r["agua"]["nivel"] == "bajo"


def test_sin_datos_no_inventa_porcentajes():
    r = il.impacto({"energia_mwh": 1, "agua_m3": 1}, None, "Comunidad inventada", {})
    assert r["electricidad"]["pct_municipio"] is None and r["electricidad"]["pct_ccaa"] is None
    assert r["agua"]["pct_municipio"] is None
    assert r["agua"]["litros_hab_dia"] == 128  # media de España


def test_todas_las_comunidades_tienen_litros():
    for ccaa in ("Andalucía", "Comunidad de Madrid", "País Vasco", "Ceuta", "Melilla"):
        assert ccaa in il.AGUA_L_HAB_DIA
