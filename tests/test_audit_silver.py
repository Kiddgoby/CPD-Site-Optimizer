"""Tests de las funciones puras de src/quality/audit_silver.py (DataFrames inventados)."""
import pandas as pd
import pytest

from src.quality.audit_silver import atipicos_iqr, check_ine, duplicados_clave, huecos_temporales


def test_duplicados_por_clave_cuenta_repeticiones_no_primeras():
    df = pd.DataFrame({"ine": ["01001", "01001", "01002", "01003", "01002"], "v": [1, 2, 3, 4, 5]})
    # Repetidas: la segunda aparición de 01001 y la segunda de 01002.
    assert duplicados_clave(df, ["ine"]) == 2
    # Sin la columna de clave no hay medida.
    assert duplicados_clave(df, ["no_existe"]) is None


def test_atipicos_iqr_marca_solo_el_valor_fuera_de_los_bigotes():
    # Q1 = 3,5; Q3 = 8,5; IQR = 5; límite superior = 16. Solo el 100 es atípico.
    serie = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 100], dtype="float64")
    n, pct = atipicos_iqr(serie)
    assert n == 1
    assert pct == pytest.approx(9.09, abs=0.01)


def test_check_ine_detecta_formato_y_codigos_ajenos():
    serie = pd.Series(["01001", "1001", None, "48027", "99999"])
    validos = {"01001", "48027"}
    formato_malo, fuera = check_ine(serie, validos)
    # "1001" tiene 4 dígitos (formato malo y fuera); "99999" es válido pero no está en geografía.
    assert formato_malo == 1
    assert fuera == 2


def test_huecos_temporales_cuenta_anios_que_faltan_por_municipio():
    df = pd.DataFrame({
        "ine": ["A", "A", "A", "B", "B", "B", "B"],
        "anio": [2015, 2016, 2018, 2015, 2016, 2017, 2018],
    })
    faltantes, con_hueco, evaluados = huecos_temporales(df, ["ine"], "anio", "A")
    # A: rango 2015-2018 (4 años) con 3 presentes -> 1 hueco. B completo.
    assert faltantes == 1
    assert con_hueco == 1
    assert evaluados == 2
