"""Tests de las vistas «Infraestructuras» y «Tabla de datos».

Lógica pura (sin Streamlit) y arranque de la app con AppTest.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import datos
from src.dashboard.vistas import infraestructuras as infra
from src.dashboard.vistas import tabla

APP = Path(__file__).resolve().parents[1] / "src" / "dashboard" / "app.py"


@pytest.fixture
def municipios_prueba() -> pd.DataFrame:
    """Cuatro municipios con las cuatro distancias de accesibilidad."""
    return pd.DataFrame({
        "municipio": ["A", "B", "C", "D"],
        "provincia": ["P1", "P1", "P2", "P2"],
        "ccaa": ["X", "X", "Y", "Y"],
        "dist_autopista_km": [1.0, 2.0, 4.0, 0.0],
        "dist_subestacion_km": [1.0, 2.0, 2.0, 2.0],
        "dist_aeropuerto_km": [10.0, 5.0, 5.0, 5.0],
        "dist_ix_km": [100.0, 50.0, 200.0, 200.0],
    })


# --- Accesibilidad combinada ----------------------------------------------

def test_normaliza_por_maximo_y_suma(municipios_prueba):
    puntuacion = infra.accesibilidad_combinada(municipios_prueba)
    # Máximos: autopista 4, subestación 2, aeropuerto 10, IX 200.
    esperado_a = 1 / 4 + 1 / 2 + 10 / 10 + 100 / 200
    assert puntuacion.iloc[0] == pytest.approx(esperado_a)


def test_puntuacion_queda_entre_0_y_numero_de_columnas(municipios_prueba):
    puntuacion = infra.accesibilidad_combinada(municipios_prueba)
    assert (puntuacion >= 0).all()
    assert (puntuacion <= len(infra.COLUMNAS_ACCESIBILIDAD)).all()


def test_maximo_cero_no_divide_por_cero():
    df = pd.DataFrame({c: [0.0, 0.0] for c in infra.COLUMNAS_ACCESIBILIDAD})
    puntuacion = infra.accesibilidad_combinada(df)
    assert (puntuacion == 0).all()


def test_nan_en_una_distancia_deja_puntuacion_nan(municipios_prueba):
    municipios_prueba.loc[1, "dist_ix_km"] = np.nan
    puntuacion = infra.accesibilidad_combinada(municipios_prueba)
    assert np.isnan(puntuacion.iloc[1])
    assert puntuacion.drop(index=1).notna().all()


def test_mejores_ordenados_de_menor_a_mayor_y_sin_nan(municipios_prueba):
    municipios_prueba.loc[2, "dist_ix_km"] = np.nan  # el municipio C queda fuera
    tabla_top = infra.mejores_accesibilidad(municipios_prueba, n=15)
    assert "C" not in tabla_top["municipio"].tolist()
    assert tabla_top["puntuacion"].is_monotonic_increasing
    assert len(tabla_top) == 3


def test_mejores_respeta_el_limite(municipios_prueba):
    assert len(infra.mejores_accesibilidad(municipios_prueba, n=2)) == 2


def test_todas_las_variables_del_selector_existen_en_los_datos():
    columnas = set(datos.municipios().columns)
    assert set(infra.VARIABLES) <= columnas
    assert set(infra.COLUMNAS_ACCESIBILIDAD) <= columnas


# --- Selección de columnas por grupo ----------------------------------------

def test_identificacion_siempre_primero():
    columnas = tabla.columnas_de_grupos(["Clima"])
    assert columnas[0] == "municipio"
    assert "temp_media_anual_c" in columnas
    assert "nudo_ree_cercano" not in columnas


def test_grupos_sin_duplicados_y_en_orden_fijo():
    columnas = tabla.columnas_de_grupos(["Electricidad", "Identificación", "Electricidad"])
    assert len(columnas) == len(set(columnas))
    assert columnas[: len(tabla.GRUPOS["Identificación"])] == tabla.GRUPOS["Identificación"]


def test_sin_grupos_solo_identificacion():
    assert tabla.columnas_de_grupos([]) == tabla.GRUPOS["Identificación"]


def test_todas_las_columnas_de_grupos_existen_y_tienen_etiqueta():
    df = datos.municipios()
    todas = [c for grupo in tabla.GRUPOS.values() for c in grupo]
    assert set(todas) <= set(df.columns)
    assert set(todas) <= set(tabla.ESPECIFICACION)
    assert len(todas) == len(set(todas))


# --- Búsqueda y CSV ---------------------------------------------------------

def test_filtrar_por_nombre_sin_distinguir_mayusculas(municipios_prueba):
    assert tabla.filtrar_por_nombre(municipios_prueba, "a")["municipio"].tolist() == ["A"]
    assert len(tabla.filtrar_por_nombre(municipios_prueba, "  ")) == 4


def test_csv_tiene_bom_y_separador_espanol(municipios_prueba):
    contenido = tabla.csv_descargable(municipios_prueba)
    assert contenido.startswith(b"\xef\xbb\xbf")
    primera_linea = contenido.decode("utf-8-sig").splitlines()[0]
    assert primera_linea.startswith("municipio;")


# --- App completa -----------------------------------------------------------

@pytest.mark.parametrize("ccaa", [None, "Galicia"])
def test_app_arranca_sin_excepciones(ccaa):
    at = AppTest.from_file(str(APP))
    if ccaa is not None:
        at.session_state["sel_ccaa"] = ccaa
    at.run(timeout=90)
    assert not at.exception, [e.value for e in at.exception]
    assert at.selectbox(key="infra_variable") is not None
    assert at.text_input(key="tabla_busqueda") is not None
