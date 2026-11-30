"""Tests de la pestaña Electricidad (src/dashboard/vistas/electricidad.py)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.vistas import electricidad as vista

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "src" / "dashboard" / "app.py"


def _energia() -> pd.DataFrame:
    """Serie energética mínima: dos comunidades, dos años."""
    filas = [
        # ccaa, anio, grupo, indicador, valor_mwh, valor_gwh
        ("Cataluña", 2024, "renovable", "renovable", 60.0, 0.06),
        ("Cataluña", 2024, "renovable", "no renovable", 40.0, 0.04),
        ("Cataluña", 2025, "renovable", "renovable", 75.0, 0.075),
        ("Cataluña", 2025, "renovable", "no renovable", 25.0, 0.025),
        ("Galicia", 2025, "renovable", "renovable", 10.0, 0.01),
        ("Galicia", 2025, "renovable", "no renovable", 30.0, 0.03),
        ("Cataluña", 2025, "generacion", "eólica", 50.0, 0.05),
        ("Cataluña", 2025, "generacion", "nuclear", 50.0, 0.05),
        ("Cataluña", 2025, "demanda", "demanda", 200.0, 0.2),
        ("Cataluña", 2024, "demanda", "demanda", 180.0, 0.18),
    ]
    return pd.DataFrame(filas, columns=["ccaa", "anio", "grupo", "indicador",
                                        "valor_mwh", "valor_gwh"])


def test_pct_renovable_espana_y_ccaa():
    energia = _energia()
    # España 2025, grupo renovable: renovable (75 + 10) sobre total (100 + 40)
    assert vista._pct_renovable(energia, 2025) == pytest.approx(100 * 85 / 140)
    assert vista._pct_renovable(energia, 2025, "Cataluña") == pytest.approx(75.0)
    assert vista._pct_renovable(energia, 2025, "Galicia") == pytest.approx(25.0)


def test_pct_renovable_sin_datos_es_nan():
    assert pd.isna(vista._pct_renovable(_energia(), 2019))
    assert pd.isna(vista._pct_renovable(_energia(), 2025, "Madrid"))


def test_pct_renovable_por_ccaa_ordenado_y_sin_nan():
    pct = vista._pct_renovable_por_ccaa(_energia(), 2025)
    assert list(pct["ccaa"]) == ["Cataluña", "Galicia"]
    assert pct["pct_renovable"].tolist() == pytest.approx([75.0, 25.0])
    assert not pct["pct_renovable"].isna().any()


def test_ultimo_anio():
    assert vista._ultimo_anio(_energia()) == 2025


def test_generacion_y_demanda_por_comunidad():
    energia = _energia()
    gen = vista._generacion_por_tecnologia(energia, "Cataluña")
    assert set(gen["indicador"]) == {"eólica", "nuclear"}
    assert gen["anio"].tolist() == ["2025", "2025"]
    dem = vista._demanda_anual(energia, "Cataluña")
    assert dem["anio"].tolist() == ["2024", "2025"]
    assert dem["valor_gwh"].tolist() == pytest.approx([0.18, 0.2])


def test_ultimo_mes_completo_ignora_mes_parcial():
    precio = pd.DataFrame({
        "mes": ["2026-09-01", "2026-09-01", "2026-10-01", "2026-10-01", "2026-11-01", "2026-11-01"],
        "tipo": ["pvpc", "spot"] * 3,
        "precio_medio": [100.0, 90.0, 200.0, 190.0, 223.0, 204.0],
        "n_horas": [720, 720, 745, 745, 216, 240],
    })
    hoy = date(2026, 11, 28)
    assert vista._ultimo_mes_completo(precio, hoy) == pd.Timestamp("2026-10-01")
    assert vista._precio_pvpc(precio, pd.Timestamp("2026-10-01")) == pytest.approx(200.0)


def test_es_parcial():
    hoy = date(2026, 11, 28)
    assert vista._es_parcial(pd.Timestamp("2026-11-01"), hoy)
    assert not vista._es_parcial(pd.Timestamp("2026-10-01"), hoy)


def test_formato_pct():
    assert vista._formato_pct(float("nan")) == "Sin dato"
    assert vista._formato_pct(12.345) == "12,3 %"


def test_app_carga_sin_excepciones():
    at = AppTest.from_file(str(APP))
    at.run(timeout=90)
    assert not at.exception, [e.value for e in at.exception]


def test_app_con_ccaa_seleccionada_sin_excepciones():
    at = AppTest.from_file(str(APP))
    at.session_state["sel_ccaa"] = "Cataluña"
    at.run(timeout=90)
    assert not at.exception, [e.value for e in at.exception]
