import pandas as pd
import pytest

from src.models.escenarios import REGLAS, Proyecto, evaluar, puntuar


def _municipio(ine, capacidad, estres):
    razones = {clave: dict.fromkeys(columnas, 10) for clave, columnas in REGLAS.items()}
    razones["energia"].update(mw_libres_max_50km=capacidad, co2_kg_mwh=100)
    razones["agua"]["bws_score"] = estres
    return {"ine": ine, "ccaa": "Castilla y León", "razones": razones}


def test_prioridad_y_potencia_cambian_resultado_con_la_misma_instantanea():
    datos = {"municipios": [_municipio("09059", 466, 4), _municipio("37274", 53, 1),
                            _municipio("01001", None, 1)]}
    puntos = puntuar(datos)
    assert pd.isna(puntos.loc["01001", "energia"])
    energia = evaluar(datos, Proyecto(prioridad="energia"), puntos)
    agua = evaluar(datos, Proyecto(prioridad="agua"), puntos)
    assert energia["municipios"][0]["ine"] == "09059"
    assert agua["municipios"][0]["ine"] == "37274"
    grande = evaluar(datos, Proyecto(mw=50, prioridad="agua"), puntos)
    assert grande["elegibles"] == 1
    por_ine = {fila["ine"]: fila for fila in grande["municipios"]}
    assert por_ine["37274"]["simulacion"]["margen_mw"] == pytest.approx(-12)
    assert por_ine["37274"]["puesto"] is None
    assert por_ine["01001"]["estado"] == "Capacidad eléctrica sin dato"


def test_simulacion_usa_prevision_del_indicador_y_recurre_al_historico():
    datos = {"municipios": [_municipio("09059", 466, 4)],
             "historico": {"precio_electricidad": {"valor": 80, "origen": "REE", "periodo": "2025"}},
             "previsiones": {"precio_electricidad": {"España": {
                 "unidad": "€/MWh", "ambito": "España", "origen": "prueba",
                 "serie": [{"mes": f"2027-{mes:02d}", "valor": 100} for mes in range(1, 13)],
             }}}}
    puntos = puntuar(datos)
    proyecto = Proyecto(refrigeracion="agua")
    sim = evaluar(datos, proyecto, puntos)["municipios"][0]["simulacion"]
    assert sim["potencia_mw"] == 26
    assert sim["energia_mwh"] == 170820
    assert sim["agua_m3"] == 236520
    assert sim["coste_eur"] == 17082000
    assert sim["co2_t"] == 17082
    assert sim["precio"]["origen"] == "Previsión · prueba"
    datos["previsiones"]["precio_electricidad"]["España"]["serie"].pop()
    sim = evaluar(datos, proyecto, puntos)["municipios"][0]["simulacion"]
    assert sim["coste_eur"] == 13665600
    assert sim["precio"]["origen"] == "REE"


def test_presupuesto_minimo_usa_el_suelo_mas_barato_y_avisa_si_no_llega():
    from src.models.escenarios import cpd_mas_barato, inversion, presupuesto_minimo
    caro, barato = _municipio("09059", 466, 1), _municipio("37274", 466, 1)
    caro["razones"]["coste"]["valor_tasado_eur_m2"] = 2000
    barato["razones"]["coste"]["valor_tasado_eur_m2"] = 500
    datos = {"municipios": [caro, barato]}
    # 40 MW de colocation Tier III: 40 × (8,5 + 1.500 m² × 500 €/m²) = 370 M€
    minimo = presupuesto_minimo(datos, 40, "colocation", 3)
    assert minimo["ine"] == "37274" and minimo["millones"] == pytest.approx(370)
    assert inversion(40, "colocation", 3, 500) == pytest.approx(370)
    # el CPD más barato de todos: 1 MW, Tier I, el tipo con la obra más barata
    assert cpd_mas_barato(datos)["millones"] == pytest.approx(7 * 0.5 + 0.75)
    puntos = puntuar(datos)
    poco = evaluar(datos, Proyecto(mw=40, tipo="colocation", presupuesto=300), puntos)["presupuesto"]
    assert not poco["suficiente"] and poco["alcanza"] == 0
    justo = evaluar(datos, Proyecto(mw=40, tipo="colocation", presupuesto=400), puntos)["presupuesto"]
    assert justo["suficiente"] and justo["alcanza"] == 1
