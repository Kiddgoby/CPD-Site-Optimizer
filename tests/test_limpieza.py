"""Tests de src/models/limpieza.py con datos inventados (no lee data/)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.ingest.common import DataValidationError
from src.models.limpieza import LOGARITMO, REDUNDANTES, TOPE_RIO_KM, limpiar


def _datos(n: int = 6) -> pd.DataFrame:
    base = {
        "ine": [f"0800{i}" for i in range(n)],
        "municipio": [f"M{i}" for i in range(n)],
        "provincia": ["Barcelona"] * (n - 1) + ["Palmas, Las"],
        "ccaa": ["Cataluña"] * (n - 1) + ["Canarias"],
        "lat": np.linspace(41.0, 41.1, n),
        "lon": np.linspace(2.0, 2.1, n),
        "tiene_cpd_operativo": [True] + [False] * (n - 1),
        "regulacion_provisional": [True] * n,
        "nudo_ree_cercano": ["A"] * n,
        "amarre_cable_cercano": ["Barcelona"] * n,
        "valor_tasado_origen": ["municipio"] + ["media_provincia"] * (n - 1),
        "dias_tmedia_menor_18": [180, 200, 220, 240, 260, 365],
        "mag_max_50km": [4.0, 3.5] + [np.nan] * (n - 2),
        "dist_nudo_100mw_km": [10.0, 20.0, 10.0, 20.0, 10.0, np.nan],
        "dist_rio_principal_km": [5.0] * (n - 1) + [874.0],
        "crecimiento_poblacion_pct": [-90.0] + [0.0] * (n - 2) + [200.0],
        "renta_neta_persona": [12000.0, 13000.0, 14000.0, 15000.0, 16000.0, np.nan],
        "nudo_cercano_en_concurso": [False] * n,
    }
    for col in REDUNDANTES:
        if col != "dias_tmedia_menor_18_anual":   # si está, manda en pct_free_cooling
            base.setdefault(col, range(n))
    for col in LOGARITMO:
        if col not in base and col != "poblacion_50km":
            base[col] = [100.0, 50.0, 10.0, 0.0, 5.0, 20.0]
    return pd.DataFrame(base)


def test_no_pierde_municipios_y_quita_lo_que_sobra():
    df, resumen = limpiar(_datos())
    assert len(df) == 6 and df["ine"].is_unique
    for col in ["regulacion_provisional", "nudo_ree_cercano", "amarre_cable_cercano",
                "valor_tasado_origen", *REDUNDANTES]:
        assert col not in df.columns
    assert resumen["filas"] == 6


def test_vacios_con_significado_y_marcas():
    df, _ = limpiar(_datos())
    assert df["mag_max_50km"].isna().sum() == 0
    assert df["mag_max_50km"].iloc[2] == 0.0
    assert df["sin_nudo_100mw"].tolist() == [0, 0, 0, 0, 0, 1]
    assert df["dist_nudo_100mw_km"].iloc[-1] == 20.0
    assert df["falta_renta_neta_persona"].tolist() == [0, 0, 0, 0, 0, 1]
    assert pd.isna(df["renta_neta_persona"].iloc[-1])   # se imputa en el modelo, no aquí


def test_recortes_logaritmos_y_variables_nuevas():
    df, _ = limpiar(_datos())
    assert df["dist_rio_principal_km"].max() == TOPE_RIO_KM
    assert df["crecimiento_poblacion_pct"].between(-90, 200).all()
    assert df["crecimiento_poblacion_pct"].min() > -90
    assert "log_poblacion" in df and "poblacion" not in df
    assert df["log_poblacion"].iloc[0] == pytest.approx(np.log1p(100.0), abs=1e-4)
    assert df["es_insular"].tolist() == [0, 0, 0, 0, 0, 1]
    assert df["pct_free_cooling"].iloc[0] == pytest.approx(180 / 365, abs=1e-3)
    assert df["valor_tasado_provincial"].tolist() == [0, 1, 1, 1, 1, 1]
    # Todos los municipios están a menos de 50 km entre sí: cada uno suma la población de los 6.
    assert df["log_poblacion_50km"].iloc[0] == pytest.approx(np.log1p(185.0), abs=1e-4)
    assert df["tiene_cpd_operativo"].dtype.kind == "i"


def test_rechaza_valores_negativos_en_logaritmo():
    datos = _datos()
    datos.loc[0, "n_sismos_50km"] = -1
    with pytest.raises(DataValidationError):
        limpiar(datos)


def test_columnas_del_enunciado():
    datos = _datos()
    datos["dias_tmedia_menor_18_anual"] = [219.0] * 6            # media de 30 años
    datos["empresas_total"] = [10, 0, 5, 0, 8, 3]
    datos["pct_empresas_industria"] = [10.0, np.nan, 20.0, np.nan, 0.0, 33.3]
    datos["pct_empresas_tic"] = [1.0, np.nan, 0.0, np.nan, 2.0, 0.0]
    datos["k_ncse02"] = [1.0, np.nan, 1.3, np.nan, np.nan, 1.1]
    datos["ncse02_listado"] = [True, False, True, False, False, True]
    datos["pct_ftth"] = [90.0, 80.0, np.nan, 50.0, 100.0, 70.0]
    datos["pct_5g"] = [99.0, 98.0, np.nan, 90.0, 100.0, 95.0]
    datos["pct_ftth_anio_anterior"] = [85.0, 80.0, np.nan, 40.0, 100.0, 60.0]
    df, resumen = limpiar(datos)
    # El free cooling usa la media de 30 años si está.
    assert df["pct_free_cooling"].iloc[0] == pytest.approx(219 / 365, abs=1e-3)
    # Sin empresas, el % de empresas es 0 (no un vacío); empresas_total se quita.
    assert df["pct_empresas_industria"].tolist() == [10.0, 0.0, 20.0, 0.0, 0.0, 33.3]
    assert "empresas_total" not in df and "falta_pct_empresas_industria" not in df
    # Municipios no listados en la norma sísmica: k = 1.
    assert df["k_ncse02"].tolist() == [1.0, 1.0, 1.3, 1.0, 1.0, 1.1]
    assert "ncse02_listado" not in df
    # Variación de fibra en puntos y una sola marca para las columnas que faltan juntas.
    assert df["var_ftth_pp"].iloc[3] == 10.0 and "pct_ftth_anio_anterior" not in df
    assert "falta_pct_ftth" in df and "falta_pct_5g" not in df and "falta_var_ftth_pp" not in df
    assert df["falta_pct_ftth"].tolist() == [0, 0, 1, 0, 0, 0]

