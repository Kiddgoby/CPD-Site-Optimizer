"""Pruebas de la tabla de resultados común (src/resultados) y de la pestaña Ranking.

Las pruebas del contrato usan datos sintéticos; la de la tabla real se salta si
no se ha generado la capa gold.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.dashboard.vistas.ranking import medias_criterio, tabla_ranking
from src.resultados import contrato, criterios
from src.resultados.contrato import CRITERIOS, COLUMNAS_NOTA, ResultadosInvalidos
from src.resultados.generar import desde_clasificador


def _municipios(n: int = 6) -> pd.DataFrame:
    """Municipios sintéticos con todas las variables de los criterios."""
    rng = np.random.default_rng(0)
    df = pd.DataFrame({
        "ine": [f"{i:05d}" for i in range(1, n + 1)],
        "municipio": [f"M{i}" for i in range(1, n + 1)],
        "provincia": ["P1", "P1", "P2", "P2", "P3", "P3"][:n],
        "ccaa": ["A", "A", "A", "B", "B", "B"][:n],
        "lat": np.linspace(37, 43, n),
        "lon": np.linspace(-6, 2, n),
    })
    for v in criterios.variables_usadas():
        df[v] = rng.uniform(0, 100, n)
    return df


def _tabla_valida(n: int = 6) -> pd.DataFrame:
    m = _municipios(n)
    notas = criterios.calcular(m)
    t = m[["ine", "municipio", "provincia", "ccaa", "lat", "lon"]].merge(notas, on="ine")
    t["fuente"] = "prueba"
    t["indice"] = np.linspace(90, 10, n)
    t["puesto"] = range(1, n + 1)
    return t


# --- Contrato ---------------------------------------------------------------

def test_tabla_valida_pasa_y_sale_ordenada():
    t = _tabla_valida().sample(frac=1, random_state=1)
    out = contrato.validar(t)
    assert list(out.columns) == list(contrato.COLUMNAS)
    assert out["puesto"].tolist() == list(range(1, len(out) + 1))


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda t: t.drop(columns="nota_agua"), "Faltan columnas"),
    (lambda t: t.assign(indice=t["indice"] + 50), "fuera de 0-100"),
    (lambda t: t.assign(puesto=1), "sin repetir"),
    (lambda t: t.assign(indice=t["indice"][::-1].to_numpy()), "no sigue el orden"),
    (lambda t: t.assign(ine="123"), "5 cifras"),
    (lambda t: t.assign(fortaleza="magia"), "criterios desconocidos"),
    (lambda t: t.assign(lat=60.0), "fuera de España"),
    (lambda t: t.assign(nota_clima=np.nan), "valores vacíos"),
])
def test_contrato_rechaza_tablas_incorrectas(cambio, mensaje):
    with pytest.raises(ResultadosInvalidos, match=mensaje):
        contrato.validar(cambio(_tabla_valida()))


def test_contrato_lista_todos_los_problemas_a_la_vez():
    t = _tabla_valida().assign(indice=150.0, ine="1")
    with pytest.raises(ResultadosInvalidos) as e:
        contrato.validar(t)
    assert "5 cifras" in str(e.value) and "fuera de 0-100" in str(e.value)


def test_guardar_y_leer(tmp_path):
    ruta = contrato.guardar(_tabla_valida(), tmp_path / "r.parquet")
    pd.testing.assert_frame_equal(contrato.leer(ruta), contrato.validar(_tabla_valida()))


def test_leer_sin_fichero_explica_como_generarlo(tmp_path):
    with pytest.raises(FileNotFoundError, match="src.resultados.generar"):
        contrato.leer(tmp_path / "no.parquet")


# --- Notas por criterio -----------------------------------------------------

def test_percentil_respeta_el_sentido():
    s = pd.Series([1.0, 2.0, 3.0])
    assert criterios.percentil_orientado(s, +1).is_monotonic_increasing
    assert criterios.percentil_orientado(s, -1).is_monotonic_decreasing


def test_empates_en_el_mejor_valor_no_inflan_la_nota():
    # Error E3: con muchos ceros (lo mejor) la media del percentil invertido subía a ~0,85.
    s = pd.Series([0.0] * 70 + list(range(1, 31)), dtype=float)
    assert criterios.percentil_orientado(s, -1).mean() == pytest.approx(0.505, abs=0.01)


def test_notas_en_rango_y_fortaleza_coherente():
    notas = criterios.calcular(_municipios())
    assert notas[COLUMNAS_NOTA].stack().between(0, 100).all()
    fila = notas.iloc[0]
    assert fila[f"nota_{fila['fortaleza']}"] == max(fila[c] for c in COLUMNAS_NOTA)
    assert fila[f"nota_{fila['debilidad']}"] == min(fila[c] for c in COLUMNAS_NOTA)


def test_menos_calor_da_mejor_nota_de_clima():
    m = _municipios()
    m["dias_tmax_mayor_35_anual"] = [0, 10, 20, 30, 40, 50]
    m["dias_tmedia_menor_18_anual"] = [300, 250, 200, 150, 100, 50]
    m["temp_media_30a_c"] = [10, 12, 14, 16, 18, 20]
    assert criterios.calcular(m)["nota_clima"].is_monotonic_decreasing


def test_dato_que_falta_se_imputa_y_se_cuenta():
    m = _municipios()
    m.loc[0, "pct_ftth"] = np.nan
    notas = criterios.calcular(m)
    assert notas.loc[0, "datos_faltantes"] == 1 and notas["datos_faltantes"].sum() == 1
    assert notas[COLUMNAS_NOTA].notna().all().all()


def test_falta_una_variable_avisa():
    with pytest.raises(KeyError, match="pct_ftth"):
        criterios.calcular(_municipios().drop(columns="pct_ftth"))


# --- Adaptador del clasificador ---------------------------------------------

def test_desde_clasificador_respeta_el_orden_del_modelo():
    m = _municipios()
    # Empate a 100 en el índice: manda el puesto del propio modelo (error E1 del registro).
    ranking = pd.DataFrame({"ine": m["ine"], "indice_viabilidad": [100, 100, 80, 60, 40, 20],
                            "puesto": [2, 1, 3, 4, 5, 6]})
    out = contrato.validar(desde_clasificador(ranking, m))
    assert out["ine"].tolist()[:2] == ["00002", "00001"]
    assert set(out["fuente"]) == {"clasificador_viabilidad"}


def test_desde_clasificador_falla_si_falta_un_municipio():
    m = _municipios()
    ranking = pd.DataFrame({"ine": m["ine"][:-1], "indice_viabilidad": 50.0, "puesto": range(1, 6)})
    with pytest.raises(ValueError, match="no tienen índice"):
        desde_clasificador(ranking, m)


# --- Pestaña Ranking (lógica pura) ------------------------------------------

def test_tabla_ranking_legible():
    t = tabla_ranking(contrato.validar(_tabla_valida()), 3)
    assert len(t) == 3 and t["Puesto en España"].tolist() == [1, 2, 3]
    assert set(CRITERIOS.values()) <= set(t.columns)
    assert t["Mejor criterio"].isin(CRITERIOS.values()).all()


def test_medias_criterio_dos_zonas():
    t = contrato.validar(_tabla_valida())
    m = medias_criterio(t.head(2), t)
    assert len(m) == 2 * len(CRITERIOS) and set(m["zona"]) == {"Selección", "España"}


# --- Tabla real (si existe la capa gold) -------------------------------------

@pytest.mark.skipif(not contrato.RUTA.exists(), reason="falta data/gold/resultados_municipio.parquet")
def test_tabla_real_cumple_el_contrato():
    t = contrato.leer()
    assert len(t) > 8000
    # Con la fórmula de viabilidad (~106 variables) faltan de media ~1 dato por municipio;
    # solo tres agrupaciones de municipios sin padrón propio pasan de 30.
    assert t["datos_faltantes"].mean() <= 3
    assert (t["datos_faltantes"] > 12).sum() <= 5
