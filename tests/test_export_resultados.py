import pandas as pd
import pytest

from src.resultados import contrato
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


def test_tabla_de_resultados_comun_llena_las_puntuaciones(tmp_path):
    campos = [campo for _, criterios in CRITERIOS.values() for campo, *_ in criterios]
    campos += [campo for campo, *_ in CONTEXTO]
    base = {"ine": "01001", "municipio": "Alegría-Dulantzi", "provincia": "Araba/Álava",
            "ccaa": "País Vasco", "lat": 42.8, "lon": -2.5}
    pd.DataFrame([dict.fromkeys(campos) | base]).to_parquet(tmp_path / "dash_municipios.parquet")
    pd.DataFrame(columns=["nudo", "mw_libres", "lat", "lon"]).to_parquet(tmp_path / "dash_nudos.parquet")
    pd.DataFrame(columns=["nombre", "estado", "lat", "lon"]).to_parquet(tmp_path / "dash_cpd.parquet")
    # La tabla común solo puntúa sus criterios; los del simulador que no están quedan sin nota.
    notas = {f"nota_{clave}": 10.0 * i for i, clave in enumerate(contrato.CRITERIOS, 1)}
    tabla = base | notas | {"fuente": "modelo_marc", "indice": 80.0, "puesto": 1,
                            "fortaleza": "coste", "debilidad": "energia", "datos_faltantes": 0}
    ruta = tmp_path / "resultados_municipio.parquet"
    pd.DataFrame([tabla]).to_parquet(ruta)
    datos = construir(tmp_path, ruta)
    fila = datos["municipios"][0]
    assert datos["modelo"] == "modelo_marc"
    assert fila["puntuaciones"] == {clave: notas.get(f"nota_{clave}") for clave in CRITERIOS}
    assert fila["puntuaciones"]["regulacion"] is None
    assert fila["fortaleza"] == "coste" and fila["indice"] == 80.0


def test_formula_desempata_por_nota_bruta(tmp_path):
    """Puesto de la fórmula: con la nota global empatada en 100,0 decide la nota bruta, no el INE."""
    from src.warehouse.export_resultados import _formula
    pd.DataFrame({"ine": ["39008", "48902", "39080"], "nota_global": [100.0, 100.0, 100.0],
                  "nota_bruta": [70.93, 72.03, 70.95], "veredicto_referencia": ["viable"] * 3,
                  "motivos": [""] * 3}).to_parquet(tmp_path / "viabilidad_municipios.parquet")
    formula = _formula(tmp_path)
    assert {ine: f["puesto"] for ine, f in formula.items()} == {"48902": 1, "39080": 2, "39008": 3}
    assert formula["48902"]["nota_bruta"] == 72.03
