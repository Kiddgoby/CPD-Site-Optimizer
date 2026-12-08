"""Entradas avanzadas: Tier, racks y servidores, generación propia y latencia."""
import pytest

from src.models import entradas
from src.models.escenarios import REGLAS, Proyecto, evaluar, puntuar


def test_racks_mandan_sobre_servidores_y_formulario():
    assert entradas.potencia_it(20, 1000, 7.5, 5000, 300) == {"mw": 7.5, "origen": "racks"}
    assert entradas.potencia_it(20, 0, 7.5, 10_000, 300) == {"mw": 3.0, "origen": "servidores"}
    assert entradas.potencia_it(20) == {"mw": 20, "origen": "formulario"}


def test_solar_toma_la_ciudad_pvgis_mas_cercana():
    assert entradas.produccion_solar(43.3, -2.9)["ciudad"] == "Bilbao"
    assert entradas.produccion_solar(36.9, -2.4)["valor"] == 1723
    assert entradas.produccion_solar(None, None)["ciudad"] is None


def test_autoconsumo_con_horquilla_eolica():
    a = entradas.autoconsumo(1000, 1, 40.4, -3.7)  # Madrid: 1.620 kWh/kWp
    assert a["solar_mwh"] == pytest.approx(1620)
    assert a["min"] == pytest.approx(1620 + 0.20 * 8760)
    assert a["max"] == pytest.approx(1620 + 0.22 * 8760)


def test_latencia_excluye_solo_si_el_caso_optimista_no_cumple():
    # 100 km: 1,2 a 2,0 ms de ida y vuelta
    assert entradas.latencia(100)["min"] == pytest.approx(1.2)
    assert entradas.latencia(100, 1.0)["estado"] == "excluye"
    assert entradas.latencia(100, 1.5)["estado"] == "aviso"
    assert entradas.latencia(100, 3)["estado"] == "cumple"
    assert entradas.latencia(None, 3) is None


def test_tier_invalido_y_racks_fuera_de_rango():
    with pytest.raises(ValueError):
        Proyecto(tier=5)
    with pytest.raises(ValueError):
        Proyecto(racks=1, kw_por_rack=0.05)  # 0,05 kW IT: por debajo de 0,1 MW


def _datos(dist_ix):
    razones = {clave: dict.fromkeys(columnas, 10) for clave, columnas in REGLAS.items()}
    razones["energia"].update(mw_libres_max_50km=500, co2_kg_mwh=100)
    razones["coste"]["valor_tasado_eur_m2"] = 800
    razones["conectividad"]["dist_ix_km"] = dist_ix
    return {"municipios": [{"ine": "28079", "ccaa": "Comunidad de Madrid", "lat": 40.4, "lon": -3.7,
                            "razones": razones}],
            "historico": {"precio_electricidad": {"valor": 60, "origen": "x", "periodo": None}}}


def test_simulacion_aplica_tier_autoconsumo_y_latencia():
    datos = _datos(300)
    base = evaluar(datos, Proyecto(), puntuar(datos))["municipios"][0]
    sim = base["simulacion"]
    assert sim["tier"]["nivel"] == 3 and sim["energia_red_mwh"] == sim["energia_mwh"]
    tier4 = evaluar(datos, Proyecto(tier=4), puntuar(datos))["municipios"][0]["simulacion"]
    assert tier4["capex_por_mw"] == pytest.approx(sim["capex_por_mw"] * 1.09)
    solar = evaluar(datos, Proyecto(solar_kwp=10_000), puntuar(datos))["municipios"][0]["simulacion"]
    assert solar["energia_red_mwh"] == pytest.approx(sim["energia_mwh"] - 16_200)
    assert solar["co2_t"] < sim["co2_t"]
    lejos = evaluar(datos, Proyecto(latencia_max_ms=1), puntuar(datos))["municipios"][0]
    assert lejos["estado"] == "Latencia estimada superior al máximo" and not lejos["elegible"]
