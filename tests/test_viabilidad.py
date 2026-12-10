"""Tests de la fórmula de viabilidad (src/models/viabilidad.py) con datos inventados."""
import numpy as np
import pandas as pd
import pytest

from src.models import viabilidad as v


def test_todas_las_variables_tienen_papel_valido():
    for var, (papel, bloque, sentido, fuente, desc) in v.VARIABLES.items():
        assert papel in v.PAPELES, var
        assert (bloque in v.BLOQUES) == (papel in ("nota", "eliminatoria")), var
        assert sentido in (-1, 0, 1) and (sentido != 0) == (papel in ("nota", "eliminatoria")), var
        assert fuente and desc, var
    assert set(v.PESOS) == set(v.BLOQUES)


def test_ninguna_variable_de_cpd_existentes_puntua():
    for var, (papel, *_ ) in v.VARIABLES.items():
        if "cpd" in var or "hiperescala" in var or "peeringdb" in var:
            assert papel == "comprobacion", var


def _tabla(n=50, semilla=0):
    rng = np.random.default_rng(semilla)
    t = pd.DataFrame({"ine": [f"{i:05d}" for i in range(n)]})
    for var in v.VARIABLES:
        if var != "ine":
            t[var] = rng.normal(size=n)
    return t


def test_notas_en_0_100_y_sentido():
    t = _tabla()
    t["mw_libres_max_50km"] = np.arange(len(t))          # más es mejor
    t["dist_nudo_ree_km"] = np.arange(len(t))            # menos es mejor
    notas = v.calcular(t)
    cols = [c for c in notas if c.startswith("nota_")]
    assert notas[cols].stack().between(0, 100).all()
    p_mw = v.percentil(t["mw_libres_max_50km"], +1)
    p_dist = v.percentil(t["dist_nudo_ree_km"], -1)
    assert p_mw.iloc[-1] == 100 and p_dist.iloc[0] == 100
    assert notas.attrs["variables_usadas"] == sum(len(x) for x in v.variables_nota().values())


def test_dato_que_falta_ni_premia_ni_castiga():
    t = _tabla()
    t.loc[0, "pct_ftth"] = np.nan
    notas = v.calcular(t)
    assert notas.loc[0, "datos_faltantes"] == 1


def test_eliminatorias():
    ok = {"mw_libres_max_50km": 100.0, "bws_score": 4.5, "pct_inundable_t100": 10.0}
    assert v.eliminatorias(ok, 26, "aire") == []
    assert any("agua" in f for f in v.eliminatorias(ok, 26, "agua"))
    assert any("red" in f for f in v.eliminatorias(ok, 130, "aire"))
    assert v.eliminatorias({**ok, "pct_inundable_t100": 60.0}, 26, "aire") == []       # no descarta...
    cond = v.condiciones_terreno({**ok, "pct_inundable_t100": 60.0})                    # ...pero es condición
    assert cond and v.veredicto(90, [], 1e6, otras_condiciones=cond)["veredicto"] == "viable con condiciones"
    assert any("sin dato" in f for f in v.eliminatorias({**ok, "mw_libres_max_50km": np.nan}, 26, "aire"))


def test_veredicto():
    assert v.veredicto(90, ["la red no tiene capacidad"])["veredicto"] == "no viable"
    assert v.veredicto(90, [], van_optimista=-1e6, van_pesimista=-5e6)["veredicto"] == "no viable"
    r = v.veredicto(90, [], van_optimista=5e6, van_pesimista=-5e6, notas={"agua": 70, "clima": 60})
    assert r["veredicto"] == "viable" and r["avisos"]
    r = v.veredicto(90, [], van_optimista=5e6, notas={"agua": 10})
    assert r["veredicto"] == "viable con condiciones" and "agua" in r["motivos"][0]
    assert v.veredicto(40, [], van_optimista=5e6)["veredicto"] == "viable con condiciones"


def test_evaluar_proyecto_con_fila_del_simulador():
    fila = {"indice": 80.0, "puntuaciones": {"energia": 70, "agua": 60},
            "razones": {"energia": {"mw_libres_max_50km": 200}, "agua": {"bws_score": 2.0},
                        "riesgo": {"pct_inundable_t100": 0.0}}}
    sim = {"retorno": {"optimista": {"van": 1e7}, "pesimista": {"van": -1e7}}}
    r = v.evaluar_proyecto(fila, sim, 26, "aire")
    assert r["veredicto"] == "viable" and r["nota_global"] == 80.0
    assert v.evaluar_proyecto(fila, sim, 260, "aire")["veredicto"] == "no viable"


def test_documentacion_se_genera(tmp_path):
    ruta = v.documentar(tmp_path / "variables.md")
    texto = ruta.read_text(encoding="utf-8")
    assert "Por fuente descargada" in texto and "mw_libres_max_50km" in texto


def test_mejorar_un_dato_nunca_baja_la_nota():
    t = _tabla(80, semilla=3)
    antes = v.calcular(t)
    t2 = t.copy()
    t2.loc[5, "mw_libres_max_50km"] = t["mw_libres_max_50km"].max() + 1     # más capacidad: mejor
    t2.loc[5, "dias_tmax_mayor_35_anual"] = t["dias_tmax_mayor_35_anual"].min() - 1   # menos calor: mejor
    despues = v.calcular(t2)
    assert despues.loc[5, "nota_energia"] >= antes.loc[5, "nota_energia"]
    assert despues.loc[5, "nota_clima"] >= antes.loc[5, "nota_clima"]
    assert despues.loc[5, "nota_bruta"] >= antes.loc[5, "nota_bruta"]


def test_desempate_por_nota_bruta_y_luego_ine():
    """Con la misma nota global va primero la de mayor nota bruta; el INE solo si ambas coinciden."""
    t = pd.DataFrame({"ine": ["39008", "48902", "39080", "00001", "00002"],
                      "nota_global": [100.0, 100.0, 100.0, 99.9, 99.9],
                      "nota_bruta": [70.93, 72.03, 70.95, 69.0, 69.0],
                      "veredicto_referencia": ["viable"] * 5})
    assert v.ordenar(t)["ine"].tolist() == ["48902", "39080", "39008", "00001", "00002"]
    # El veredicto va antes que la nota.
    t.loc[t["ine"] == "48902", "veredicto_referencia"] = "viable con condiciones"
    assert v.ordenar(t)["ine"].tolist()[-1] == "48902"
    assert v.ordenar(t, por_veredicto=False)["ine"].tolist()[0] == "48902"


def test_puesto_de_la_web_usa_la_nota_bruta():
    t = _tabla(200)
    notas = v.calcular(t)
    orden = v.ordenar(notas, por_veredicto=False)
    assert orden["nota_bruta"].is_monotonic_decreasing

def test_sensibilidad_pesos_no_modifica_pesos_ni_variables():
    import copy
    from src.models import comprobar_viabilidad as cv
    pesos, variables = copy.deepcopy(v.PESOS), copy.deepcopy(v.VARIABLES)
    esc = cv.escenarios_pesos()
    assert {"actual", "energia_3_modelo_05", "clima_075", "combinado", "propuesta_externa",
            "regulacion_bloque_propio"} == set(esc)
    assert esc["actual"]["pesos"] == v.PESOS and esc["combinado"]["pesos"]["energia"] == 3
    assert esc["regulacion_bloque_propio"]["variables"][cv.REGULACION][1] == "regulacion"
    t = _tabla(120)
    t["ccaa"] = ["Aragón", "Cantabria", "Madrid"] * 40
    t["municipio"] = t["ine"]
    op = np.zeros(len(t), bool); op[:6] = True
    car = np.zeros(len(t), bool); car[10:16] = True
    out = cv.sensibilidad_pesos(t, None, op, car, np.where(car, 50.0, 0.0))
    assert set(out) == set(esc) and len(out["actual"]["top10"]) == 10
    lo, hi = out["actual"]["auc_cartera_ic95"]
    assert 0 <= lo <= hi <= 1
    # Con la regulación como bloque propio aparece su nota y «coste» la pierde.
    n = v.calcular(t, None, esc["regulacion_bloque_propio"]["pesos"], esc["regulacion_bloque_propio"]["variables"])
    assert "nota_regulacion" in n
    assert v.PESOS == pesos and v.VARIABLES == variables
    assert "regulacion" not in v.variables_nota()
