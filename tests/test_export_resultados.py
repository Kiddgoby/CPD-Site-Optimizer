import pandas as pd
import pytest

from src.warehouse.export_resultados import CONTEXTO, CRITERIOS, construir, publicar


def test_resultado_preserva_ine_cero_y_rechaza_ranking_de_otra_instantanea(tmp_path):
    campos = [campo for _, criterios in CRITERIOS.values() for campo, *_ in criterios]
    campos += [campo for campo, *_ in CONTEXTO]
    municipio = dict.fromkeys(campos) | {"ine": "01001", "municipio": "Alegría-Dulantzi",
                                         "provincia": "Araba/Álava", "ccaa": "País Vasco",
                                         "lat": 42.8, "lon": -2.5, "mw_libres_max_50km": 0}
    pd.DataFrame([municipio]).to_parquet(tmp_path / "dash_municipios.parquet")
    pd.DataFrame(columns=["nudo", "mw_libres", "lat", "lon"]).to_parquet(tmp_path / "dash_nudos.parquet")
    pd.DataFrame(columns=["nombre", "estado", "lat", "lon"]).to_parquet(tmp_path / "dash_cpd.parquet")
    ranking = tmp_path / "ranking.parquet"
    pd.DataFrame([{"ine": "01001", "puesto": 1, "indice_viabilidad": 100}]).to_parquet(ranking)
    datos = construir(tmp_path, ranking)
    fila = datos["municipios"][0]
    assert fila["ine"] == "01001"
    assert fila["razones"]["energia"]["mw_libres_max_50km"] == 0
    assert fila["razones"]["agua"]["bws_score"] is None
    assert fila["puntuaciones"]["energia"] is None
    referencia = construir(tmp_path, None)
    assert referencia["modelo"] == "referencia_poblacion"
    assert referencia["municipios"][0]["puesto"] == 1
    salida = tmp_path / "resultados.json"
    publicar(datos, salida)
    assert '"ine":"01001"' in salida.read_text(encoding="utf-8")
    pd.DataFrame([{"ine": "01002", "puesto": 1, "indice_viabilidad": 100}]).to_parquet(ranking)
    with pytest.raises(ValueError, match="mismos municipios"):
        construir(tmp_path, ranking)
