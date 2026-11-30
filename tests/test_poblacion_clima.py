"""Tests de las funciones puras de poblacion_serie y clima (datos inventados, sin disco)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.etl.clima import agregar_punto, asignar_punto_cercano
from src.etl.poblacion_serie import padron_a_largo


def test_padron_a_largo_pasa_a_formato_largo_con_ceros_y_sin_nombre():
    padron = {
        "1001": {"nombre": "Pueblo", "2025": 73.0, "2024": 74.4},
        "44001": {"nombre": "Ababuj", "2025": 70.0, "2024": None},
    }
    largo = padron_a_largo(padron)

    assert list(largo.columns) == ["ine", "anio", "poblacion"]
    assert set(largo["ine"]) == {"01001", "44001"}
    assert len(largo) == 4
    assert str(largo["poblacion"].dtype) == "Int64"
    fila = largo[(largo["ine"] == "01001") & (largo["anio"] == 2024)]
    assert fila["poblacion"].iloc[0] == 74
    assert pd.isna(largo[(largo["ine"] == "44001") & (largo["anio"] == 2024)]["poblacion"].iloc[0])


def test_agregar_punto_ignora_nan_y_cuenta_dias():
    daily = {
        "time": ["2025-01-01", "2025-01-02", "2025-01-03"],
        "temperature_2m_mean": [20.0, 17.0, np.nan],
        "temperature_2m_max": [31.0, 28.0, 29.0],
        "relative_humidity_2m_mean": [60.0, np.nan, 80.0],
        "wind_speed_10m_mean": [10.0, 12.0, 14.0],
        "precipitation_sum": [1.0, np.nan, 2.0],
        "et0_fao_evapotranspiration": [3.0, 3.0, 3.0],
    }
    r = agregar_punto(daily)

    assert r["temp_media_anual_c"] == 18.5          # (20 + 17) / 2, el NaN no cuenta
    assert r["temp_max_anual_c"] == 31.0
    assert r["dias_tmax_mayor_30"] == 1             # solo 31 > 30
    assert r["dias_tmedia_menor_18"] == 1           # solo 17 < 18
    assert r["humedad_media_pct"] == 70.0
    assert r["precipitacion_anual_mm"] == 3.0       # suma ignorando NaN


def test_agregar_punto_sin_datos_de_precipitacion_devuelve_nan():
    daily = {
        "time": ["2025-01-01"],
        "temperature_2m_mean": [15.0],
        "temperature_2m_max": [20.0],
        "relative_humidity_2m_mean": [50.0],
        "wind_speed_10m_mean": [5.0],
        "precipitation_sum": [np.nan],
        "et0_fao_evapotranspiration": [2.0],
    }
    r = agregar_punto(daily)
    assert np.isnan(r["precipitacion_anual_mm"])
    assert r["dias_tmedia_menor_18"] == 1


def test_asignar_punto_cercano_elige_el_mas_proximo():
    # Madrid y Barcelona; dos municipios cerca de cada uno
    lat = np.array([40.4, 41.4])
    lon = np.array([-3.7, 2.2])
    lat_pts = np.array([40.5, 41.3])
    lon_pts = np.array([-3.6, 2.1])
    idx, dist = asignar_punto_cercano(lat, lon, lat_pts, lon_pts)

    assert list(idx) == [0, 1]
    assert (dist < 20).all()
