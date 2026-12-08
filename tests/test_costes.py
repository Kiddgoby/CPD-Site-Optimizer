"""Coste operativo como horquilla: partidas, margen de seguridad y uso en el simulador."""
import pytest

from src.models import costes, supuestos
from src.models.escenarios import REGLAS, Proyecto, evaluar, puntuar


def test_horquilla_suma_el_margen_solo_al_maximo():
    assert costes.horquilla(100, 200, margen=0.10) == pytest.approx({"min": 100, "max": 220})
    assert costes.horquilla(300, 100, margen=0) == {"min": 100, "max": 300}
    assert costes.horquilla(None, 100) is None


def test_electricidad_va_del_anio_mas_barato_al_mas_caro_con_peajes():
    d = supuestos.DIFERENCIAL_EMPRESA_EUR_MWH
    precio = {"valor": 100, "p10": 5, "p90": 500}  # la banda mensual no se usa
    historico = {"anuales": [60, 80, 120]}
    assert costes.electricidad(1000, precio, historico, margen=0) == pytest.approx(
        {"min": 1000 * (60 + d), "max": 1000 * (120 + d)})
    assert costes.electricidad(1000, {"valor": 100}, None, margen=0) == pytest.approx(
        {"min": 1000 * (100 + d), "max": 1000 * (100 + d)})
    assert costes.electricidad(1000, None) is None


def test_agua_usa_su_comunidad_y_si_no_la_media_de_espana():
    madrid = costes.agua(1000, "Comunidad de Madrid", margen=0)
    rara = costes.agua(1000, "Narnia", margen=0)
    espana = supuestos.AGUA_EUR_M3["España"]
    assert rara == pytest.approx({"min": 1000 * espana["min"], "max": 1000 * espana["max"]})
    assert madrid["min"] <= madrid["max"]


def test_plantilla_nunca_baja_del_minimo_24x7_y_crece_con_la_potencia():
    pequeno = costes.plantilla(0.5, "edge")
    grande = costes.plantilla(200, "hiperescala")
    assert pequeno["min"] >= supuestos.PERSONAL["edge"]["minimo"]
    assert grande["max"] > costes.plantilla(20, "hiperescala")["max"]
    assert grande["min"] <= grande["max"]


def test_total_es_la_suma_de_las_partidas_y_falta_si_falta_una():
    sim = {"energia_mwh": 100_000, "agua_m3": 20_000, "capex_millones": 200, "capex_por_mw": 8.5,
           "precio": {"valor": 80, "p10": 50, "p90": 120}}
    c = costes.coste_operativo(sim, 20, "colocation", "Aragón")
    assert c["total"]["min"] == pytest.approx(sum(p["min"] for p in c["partidas"].values()))
    assert c["total"]["max"] == pytest.approx(sum(p["max"] for p in c["partidas"].values()))
    assert c["total"]["min"] < c["total"]["max"]
    assert c["partidas"]["mantenimiento"]["min"] == pytest.approx(20 * 8.5e6 * 0.02)  # sin el suelo
    sin_precio = costes.coste_operativo(sim | {"precio": None}, 20, "colocation", "Aragón")
    assert sin_precio["total"] is None and sin_precio["partidas"]["agua"] is not None


def test_el_simulador_devuelve_el_coste_operativo():
    razones = {clave: dict.fromkeys(columnas, 10) for clave, columnas in REGLAS.items()}
    razones["energia"].update(mw_libres_max_50km=500, co2_kg_mwh=100)
    razones["coste"]["valor_tasado_eur_m2"] = 800
    datos = {"municipios": [{"ine": "22125", "ccaa": "Aragón", "razones": razones}],
             "historico": {"precio_electricidad": {"valor": 80, "anuales": [60, 80, 120],
                                                   "origen": "REE", "periodo": "2025"}}}
    sim = evaluar(datos, Proyecto(), puntuar(datos))["municipios"][0]["simulacion"]
    electricidad = sim["coste_operativo"]["partidas"]["electricidad"]
    d = supuestos.DIFERENCIAL_EMPRESA_EUR_MWH
    assert electricidad["min"] == pytest.approx(sim["energia_mwh"] * (60 + d))
    assert electricidad["max"] == pytest.approx(sim["energia_mwh"] * (120 + d) * (1 + supuestos.MARGEN_MAXIMO))
    assert sim["coste_operativo"]["total"] is not None
