import pandas as pd
import pytest

pytest.importorskip("catboost")

from src.models.catboost_yixin import comparar_escenario, metricas


def test_recall_distingue_los_primeros_municipios():
    objetivo = pd.Series([1] + [0] * 10 + [1])
    assert metricas(objetivo, pd.Series(range(12, 0, -1)))["recall@10"] == 0.5


def test_el_modelo_no_puede_reintroducir_municipios_fuera_del_filtro():
    municipios = pd.DataFrame({
        "ine": ["09059", "37274", "01059"],
        "municipio": ["Burgos", "Salamanca", "Vitoria-Gasteiz"],
        "mw_libres_max_50km": [466.0, 53.0, None],
        "bws_score": [4.0, 0.8, 1.0],
        "pct_inundable_t100": [1.4, 7.3, 0.0],
        "puntuacion_oof": [0.2, 0.9, 0.99],
        "primer_cpd_cartera": [False, True, True],
    })
    escenario = {"mw_ti": 50, "pue": 1.3, "peso_agua": 1}
    comparacion = comparar_escenario(municipios, escenario)

    assert comparacion["mw_requeridos"] == 65
    assert comparacion["municipios_sin_datos_completos"] == 1
    for metodo in ("reglas", "reglas_y_modelo"):
        assert [fila["ine"] for fila in comparacion[metodo]["top10"]] == ["09059"]

    comparacion = comparar_escenario(municipios, {**escenario, "mw_ti": 20})
    assert comparacion["municipios_elegibles"] == 2
    assert comparacion["positivos_elegibles"] == 1
