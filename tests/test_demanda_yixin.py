import numpy as np
import pandas as pd
import pytest

from src.ingest.common import DataValidationError
from src.models import demanda_yixin as demanda


def test_serie_mensual_excluye_lo_posterior_al_corte():
    df = pd.DataFrame({
        "mes": pd.to_datetime(["2026-03-01", "2026-01-01", "2026-02-01"]),
        "demanda_mwh": [1_000, 20_000_000, 21_000_000],
    })
    serie = demanda.cargar_serie(df, pd.Period("2026-02", "M"))
    assert serie.tolist() == [20_000, 21_000]
    with pytest.raises(DataValidationError, match="huecos"):
        demanda.cargar_serie(df.iloc[:2], pd.Period("2026-03", "M"))


def test_referencia_repite_doce_meses_durante_diez_anos():
    historia = pd.Series(np.arange(24, dtype=float))
    previsiones = demanda.estacional(historia, 120)
    np.testing.assert_array_equal(previsiones.reshape(10, 12), np.tile(np.arange(12, 24), (10, 1)))


def test_seleccion_por_validacion_con_prueba_reservada(monkeypatch):
    meses = pd.period_range("2014-01", periods=154, freq="M")
    serie = pd.Series(np.full(len(meses), 20_000.0), index=meses)
    serie.iloc[-24:] = 21_000
    limites = []

    def peor_en_validacion(historia, horizonte):
        limites.append(historia.index[-1])
        return np.full(horizonte, 21_000)

    monkeypatch.setitem(demanda.METODOS, demanda.SARIMA, peor_en_validacion)
    resultados, prueba = demanda.evaluar(serie)

    assert resultados["metodo_elegido"] == demanda.REFERENCIA
    assert resultados["prueba"][demanda.SARIMA]["rmse_gwh"] == 0
    assert len(prueba) == 24
    assert limites == list(meses[[57, 81, 105, 129]])
