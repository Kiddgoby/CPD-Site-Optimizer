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


# --- Series de las previsiones ------------------------------------------------

def test_serie_corta_huecos_y_rango():
    import pandas as pd
    from src.quality import audit_silver as a
    meses = pd.date_range("2024-01-01", periods=34, freq="MS").delete(5)        # falta un mes
    df = pd.DataFrame({"mes": meses, "precio_eur_mwh": 60.0})
    df.loc[3, "precio_eur_mwh"] = 5000                                         # imposible
    r = a.auditar_serie("serie_precio_electricidad", df, hoy=pd.Timestamp("2026-12-09"))
    assert r["corta"] and r["huecos"] == 1 and r["fuera_de_rango"] == 1 and r["dup_clave"] == 0
    textos = " ".join(a.hallazgos_series([r]))
    assert "33 meses" in textos and "periodos faltantes" in textos and "fuera del rango" in textos


def test_saltos_robustos_y_series_a_escalones():
    import numpy as np
    import pandas as pd
    from src.quality import audit_silver as a
    rng = np.random.default_rng(0)
    normal = pd.Series(100 + rng.normal(0, 1, 120).cumsum())
    assert a.saltos(normal) == 0
    con_salto = normal.copy()
    con_salto.iloc[60:] += 80
    assert a.saltos(con_salto) == 1
    escalones = pd.Series(np.repeat([100.0, 101.0, 102.5, 104.0], 30))         # IPC: meses sin cambio
    assert a.saltos(escalones) == 0


def test_huecos_diarios_por_tipo():
    import pandas as pd
    from src.quality import audit_silver as a
    dias = pd.date_range("2024-01-01", periods=10, freq="D")
    df = pd.DataFrame({"fecha": list(dias) + list(dias.delete(4)), "tipo": ["spot"] * 10 + ["pvpc"] * 9,
                       "precio_medio": 50.0})
    r = a.auditar_serie("precio_diario", df, hoy=pd.Timestamp("2024-01-12"))
    assert r["huecos"] == 1 and r["series"] == 2 and not r["corta"]
