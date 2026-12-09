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
    # 40 MW de colocation Tier III: 40 × 8,5 + 40 × 1.500 m² × (500 €/m² de vivienda × 10 % industrial) = 343 M€
    minimo = presupuesto_minimo(datos, 40, "colocation", 3)
    assert minimo["ine"] == "37274" and minimo["millones"] == pytest.approx(343)
    assert inversion(40, "colocation", 3, 500) == pytest.approx(343)
    # el CPD más barato de todos: el más pequeño de cada tipo, Tier I. El hiperescala no
    # puede bajar de 20 MW, así que gana un colocation de 1 MW: 8,5 × 0,5 + 0,75
    barato_total = cpd_mas_barato(datos)
    assert barato_total["tipo"] == "colocation" and barato_total["millones"] == pytest.approx(8.5 * 0.5 + 0.075, abs=0.01)
    puntos = puntuar(datos)
    poco = evaluar(datos, Proyecto(mw=40, tipo="colocation", presupuesto=300), puntos)["presupuesto"]  # mínimo 343
    assert not poco["suficiente"] and poco["alcanza"] == 0
    justo = evaluar(datos, Proyecto(mw=40, tipo="colocation", presupuesto=350), puntos)["presupuesto"]
    assert justo["suficiente"] and justo["alcanza"] == 1


def test_valores_irreales_se_rechazan_con_un_mensaje_claro():
    for kw, texto in [(dict(tipo="hiperescala", mw=2), "hiperescala"), (dict(pue=1.0), "PUE"),
                      (dict(mw=40, salas=1), "salas"), (dict(trafico_medio_gbps=10, trafico_pico_gbps=5), "pico"),
                      (dict(personal=3), "personas"), (dict(vida_util=50), "vida útil"),
                      (dict(mw=10, superficie_m2=100), "superficie")]:
        with pytest.raises(ValueError, match=texto):
            Proyecto(**kw)


def test_caracteristicas_del_cpd_cambian_coste_retorno_e_inversion():
    m = _municipio("09059", 466, 1)
    m["razones"]["coste"]["valor_tasado_eur_m2"] = 1000
    m["razones"]["conectividad"]["dist_ix_km"] = 300
    datos = {"municipios": [m], "historico": {"precio_electricidad": {"valor": 80, "origen": "REE", "periodo": "2025"}}}
    puntos = puntuar(datos)
    base = evaluar(datos, Proyecto(mw=20), puntos)["municipios"][0]["simulacion"]
    otro = evaluar(datos, Proyecto(mw=20, superficie_m2=10_000, personal=40, vida_util=25, trafico_medio_gbps=100,
                                   trafico_pico_gbps=400, operadores=3, salas=2, tflops=1000),
                   puntos)["municipios"][0]["simulacion"]
    # suelo: 10.000 m² en vez de 20 × 1.500 = 30.000 m², a 100 €/m² industrial → 2 M€ menos
    assert base["capex_millones"] - otro["capex_millones"] == pytest.approx(2)
    assert otro["coste_operativo"]["plantilla"]["min"] == 40
    assert otro["coste_operativo"]["partidas"]["conectividad"]["min"] == pytest.approx(100_000 * 0.03 * 12)
    assert otro["retorno"]["vida_util"] == {"min": 25, "max": 25}
    c = otro["caracteristicas"]
    assert c["mw_por_sala"] == 10 and c["avisos"]
    assert "conectividad" not in base["coste_operativo"]["partidas"]
