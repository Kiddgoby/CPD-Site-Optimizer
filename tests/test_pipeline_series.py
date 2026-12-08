"""Las series que usan la comparación de modelos y las previsiones tienen su código en main."""
import importlib

import pytest


@pytest.mark.parametrize("modulo", ["src.ingest.mibgas", "src.ingest.eurostat_precios", "src.ingest.ine_ipc",
                                    "src.ingest.ree_co2", "src.etl.series_modelos", "src.etl.series_temporales"])
def test_modulo_importa_y_tiene_run(modulo):
    assert callable(importlib.import_module(modulo).run)


def test_run_all_conoce_las_fuentes_nuevas():
    pytest.importorskip("osmium")
    from src.ingest import run_all
    assert {"mibgas", "eurostat_precios", "ine_ipc"} <= set(run_all.SOURCES)


def test_las_salidas_son_las_que_leen_los_modelos():
    from config.settings import PROCESSED_DIR
    from src.models import comparar
    from src.models.candidatos import arnau_prevision
    assert comparar.CLIMA_MENSUAL.parent == PROCESSED_DIR and comparar.PRECIO_DIARIO.parent == PROCESSED_DIR
    import inspect
    texto = inspect.getsource(importlib.import_module("src.etl.series_modelos"))
    for fichero in ("serie_precio_electricidad", "serie_co2_electricidad", "serie_gas", "serie_agua_ipc"):
        assert fichero in texto
    assert set(arnau_prevision.TAREAS) == {"precio_mensual", "co2", "gas", "agua"}
    texto_t = inspect.getsource(importlib.import_module("src.etl.series_temporales"))
    assert comparar.CLIMA_MENSUAL.name in texto_t and comparar.PRECIO_DIARIO.name in texto_t
