"""Tests de las vistas «Clima y riesgos» y «Población y economía»."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.vistas import clima_riesgos, poblacion

APP = Path(__file__).resolve().parents[1] / "src" / "dashboard" / "app.py"


@pytest.fixture
def municipios_prueba() -> pd.DataFrame:
    """Municipios sintéticos de dos CCAA y tres provincias."""
    return pd.DataFrame({
        "ccaa": ["Andalucía", "Andalucía", "Andalucía", "Galicia"],
        "provincia": ["Sevilla", "Sevilla", "Cádiz", "Lugo"],
        "municipio": ["Sevilla", "Dos Hermanas", "Jerez", "Lugo"],
        "temp_media_anual_c": [18.0, 17.0, 19.0, 12.0],
        "valor_tasado_eur_m2": [1500.0, np.nan, 1200.0, 900.0],
    })


@pytest.fixture
def serie_prueba() -> pd.DataFrame:
    """Serie de población sintética: 3 CCAA, 3 años (2023-2025)."""
    filas = []
    municipios = [
        ("01", "Madrid", "Madrid", "Madrid", "Madrid", [3000, 3100, 3200]),
        ("02", "Sevilla", "Sevilla", "Sevilla", "Andalucía", [700, 710, 720]),
        ("03", "Cádiz", "Cádiz", "Cádiz", "Andalucía", [100, 105, 110]),
        ("04", "Lugo", "Lugo", "Lugo", "Galicia", [90, 88, 86]),
        ("05", "Murcia", "Murcia", "Murcia", "Murcia", [400, 410, 420]),
        ("06", "Valencia", "Valencia", "Valencia", "C. Valenciana", [800, 790, 780]),
        ("07", "Bilbao", "Bizkaia", "Bizkaia", "País Vasco", [350, 350, 350]),
    ]
    for ine, muni, prov, _, ccaa, valores in municipios:
        for anio, valor in zip([2023, 2024, 2025], valores):
            filas.append({"ine": ine, "anio": anio, "poblacion": valor,
                          "municipio": muni, "provincia": prov, "ccaa": ccaa})
    return pd.DataFrame(filas)


# --- Arranque de la app ---------------------------------------------------

def test_app_arranca_sin_excepciones():
    at = AppTest.from_file(str(APP)).run(timeout=90)
    assert not at.exception


def test_app_con_comunidad_seleccionada_sin_excepciones():
    at = AppTest.from_file(str(APP))
    at.session_state["sel_ccaa"] = "Andalucía"
    at.run(timeout=90)
    assert not at.exception


# --- Clima: lógica pura -----------------------------------------------------

def test_clima_caja_por_ccaa_ordena_por_mediana(municipios_prueba):
    caja = clima_riesgos.preparar_caja(municipios_prueba, "temp_media_anual_c", "ccaa")
    assert list(caja["territorio"].unique()) == ["Andalucía", "Galicia"]
    assert set(caja.columns) == {"territorio", "valor"}


def test_clima_caja_descarta_nulos(municipios_prueba):
    caja = clima_riesgos.preparar_caja(municipios_prueba, "valor_tasado_eur_m2", "provincia")
    assert len(caja) == 3  # el municipio sin dato no entra


def test_clima_caja_rechaza_nivel_municipio(municipios_prueba):
    with pytest.raises(ValueError):
        clima_riesgos.preparar_caja(municipios_prueba, "temp_media_anual_c", "municipio")


def test_clima_formato_y_etiqueta():
    assert clima_riesgos.etiqueta_completa("temp_media_anual_c") == "Temperatura media anual (°C)"
    assert clima_riesgos.etiqueta_completa("indice_aridez") == "Índice de aridez"
    assert clima_riesgos.formato_d3("dias_tmax_mayor_30") == ",.0f"
    assert clima_riesgos.formato_d3("temp_media_anual_c") == ",.1f"


def test_clima_todas_las_variables_existen_en_el_diccionario():
    for columna, (_, _, agregacion, explicacion) in clima_riesgos.VARIABLES.items():
        assert agregacion == "median"
        assert explicacion


# --- Población: lógica pura ---------------------------------------------------

def test_serie_espana_muestra_cinco_ccaa_mas_pobladas(serie_prueba):
    salida = poblacion.preparar_serie(serie_prueba, None, None)
    etiquetas = set(salida["etiqueta"])
    assert len(etiquetas) == poblacion.CCAA_SERIE
    assert "Madrid" in etiquetas
    assert "Galicia" not in etiquetas  # la menos poblada de las 6 se queda fuera


def test_serie_espana_suma_habitantes_por_ccaa(serie_prueba):
    salida = poblacion.preparar_serie(serie_prueba, None, None)
    madrid = salida[(salida["etiqueta"] == "Madrid") & (salida["anio"] == 2025)]
    assert madrid["poblacion"].iloc[0] == 3200


def test_serie_ccaa_una_linea_por_provincia(serie_prueba):
    salida = poblacion.preparar_serie(serie_prueba, "Andalucía", None)
    assert set(salida["etiqueta"]) == {"Sevilla", "Cádiz"}
    sevilla = salida[(salida["etiqueta"] == "Sevilla") & (salida["anio"] == 2024)]
    assert sevilla["poblacion"].iloc[0] == 710


def test_serie_provincia_limita_a_municipios_mas_poblados(serie_prueba):
    muchos = pd.concat([serie_prueba] + [
        serie_prueba[serie_prueba["ine"] == "02"].assign(
            ine=f"x{i}", municipio=f"Pueblo {i}", poblacion=10 * i)
        for i in range(10)
    ])
    salida = poblacion.preparar_serie(muchos, "Andalucía", "Sevilla")
    assert len(set(salida["etiqueta"])) == poblacion.MUNICIPIOS_SERIE
    assert "Sevilla" in set(salida["etiqueta"])


def test_serie_vacia_no_rompe(serie_prueba):
    salida = poblacion.preparar_serie(serie_prueba, "Canarias", None)
    assert salida.empty


def test_dispersion_descarta_municipios_sin_renta_o_paro():
    sel = pd.DataFrame({
        "municipio": ["A", "B", "C"],
        "provincia": ["P", "P", "P"],
        "renta_neta_persona": [15000.0, np.nan, 20000.0],
        "tasa_paro_aprox_pct": [3.0, 4.0, np.nan],
        "poblacion": pd.array([100, 200, 300], dtype="Int32"),
    })
    base = poblacion.preparar_dispersion(sel)
    assert list(base["municipio"]) == ["A"]


def test_tamanos_puntos_entre_4_y_30():
    tamanos = poblacion.tamanos_puntos(pd.Series([0.0, 100.0, 10000.0]))
    assert tamanos.min() >= 4 and tamanos.max() <= 30.0 + 1e-9
    assert tamanos[2] > tamanos[1] > tamanos[0]


def test_poblacion_variables_con_agregacion_valida():
    for _, (_, _, agregacion, _) in poblacion.VARIABLES.items():
        assert agregacion in ("sum", "median")
    assert poblacion.VARIABLES["poblacion"][2] == "sum"
