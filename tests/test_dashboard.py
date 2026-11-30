"""Tests del dashboard: lógica pura del drill-down y arranque de la app."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import territorio
from src.dashboard.graficos import formatear_numero

APP = Path(__file__).resolve().parents[1] / "src" / "dashboard" / "app.py"


@pytest.fixture
def df_prueba() -> pd.DataFrame:
    """Municipios sintéticos con dos CCAA y tres provincias."""
    return pd.DataFrame({
        "ccaa": ["Cataluña", "Cataluña", "Cataluña", "Galicia", "Galicia"],
        "provincia": ["Barcelona", "Barcelona", "Girona", "A Coruña", "Lugo"],
        "municipio": ["Sabadell", "Terrassa", "Girona", "Ferrol", "Lugo"],
        "valor": [10.0, 30.0, 5.0, 7.0, 3.0],
        "estado_grupo": ["operativo", "planificado", "operativo", "operativo", "planificado"],
    })


# --- Lógica pura -----------------------------------------------------------

def test_nivel_drill_sigue_la_seleccion():
    assert territorio.nivel_drill(None, None) == "ccaa"
    assert territorio.nivel_drill("Cataluña", None) == "provincia"
    assert territorio.nivel_drill("Cataluña", "Girona") == "municipio"


def test_filtrar_df_por_ccaa_y_provincia(df_prueba):
    assert len(territorio.filtrar_df(df_prueba, None, None)) == 5
    assert len(territorio.filtrar_df(df_prueba, "Cataluña", None)) == 3
    assert len(territorio.filtrar_df(df_prueba, "Cataluña", "Barcelona")) == 2
    assert territorio.filtrar_df(df_prueba, "Galicia", "Girona").empty


def test_agregar_recuento_por_ccaa(df_prueba):
    resultado = territorio.agregar_por_nivel(df_prueba, "ccaa", agregacion="count")
    assert list(resultado["etiqueta"]) == ["Cataluña", "Galicia"]
    assert list(resultado["valor"]) == [3, 2]


def test_agregar_suma_por_provincia_y_orden(df_prueba):
    resultado = territorio.agregar_por_nivel(df_prueba, "provincia", "valor", "sum")
    assert list(resultado["etiqueta"]) == ["Barcelona", "A Coruña", "Girona", "Lugo"]
    assert list(resultado["valor"]) == [40.0, 7.0, 5.0, 3.0]


def test_agregar_municipio_con_top_y_mediana(df_prueba):
    resultado = territorio.agregar_por_nivel(df_prueba, "municipio", "valor", "median", top=2)
    assert list(resultado["etiqueta"]) == ["Terrassa", "Sabadell"]
    assert list(resultado["valor"]) == [30.0, 10.0]


def test_agregar_apilado_por_color(df_prueba):
    resultado = territorio.agregar_por_nivel(
        df_prueba, "ccaa", agregacion="count", color="estado_grupo"
    )
    assert {"etiqueta", "estado_grupo", "valor"} == set(resultado.columns)
    cataluna = resultado[resultado["etiqueta"] == "Cataluña"].set_index("estado_grupo")["valor"]
    assert cataluna.to_dict() == {"operativo": 2, "planificado": 1}


def test_agregar_valida_argumentos(df_prueba):
    with pytest.raises(ValueError):
        territorio.agregar_por_nivel(df_prueba, "ccaa", agregacion="sum")
    with pytest.raises(ValueError):
        territorio.agregar_por_nivel(df_prueba, "pais", agregacion="count")


def test_criterio_describe_la_agregacion():
    assert "Mediana" in territorio.criterio("provincia", "median", "Renta")
    assert "por municipio" in territorio.criterio("municipio", "count", "CPD")


def test_formatear_numero_espanol():
    assert formatear_numero(1234.5, ",.1f") == "1.234,5"
    assert formatear_numero(float("nan")) == "—"


# --- Aplicación (AppTest) ---------------------------------------------------

def test_app_arranca_sin_excepciones():
    at = AppTest.from_file(str(APP)).run(timeout=60)
    assert not at.exception


def test_seleccionar_ccaa_en_sidebar_no_rompe_la_app():
    at = AppTest.from_file(str(APP)).run(timeout=60)
    assert not at.exception
    at.sidebar.selectbox[0].select("Cataluña").run(timeout=60)
    assert not at.exception
    assert at.session_state["sel_ccaa"] == "Cataluña"
    assert at.session_state["sel_provincia"] is None
