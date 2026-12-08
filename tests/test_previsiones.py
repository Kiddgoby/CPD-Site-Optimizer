"""Formato común de previsiones por comunidad y su uso en el simulador."""
import pandas as pd
import pytest

from src.models.escenarios import REGLAS, Proyecto, evaluar, puntuar
from src.previsiones import contrato
from src.previsiones.por_comunidad import construir, proporcion_co2, serie_nacional


def _meses(n=12, desde="2027-01"):
    return pd.period_range(desde, periods=n, freq="M").to_timestamp()


def _tabla(ambito="Aragón", n=12, **extra):
    return pd.DataFrame({"ambito": ambito, "mes": _meses(n), "valor": 100.0, "origen": "prueba", **extra})


def test_formato_valido_y_bandas_opcionales():
    tabla = contrato.validar(_tabla(), {"Aragón"})
    assert list(tabla.columns) == contrato.COLUMNAS
    assert tabla["p10"].isna().all()


@pytest.mark.parametrize("tabla, mensaje", [
    (_tabla(n=11), "doce meses seguidos"),
    (_tabla(ambito="Narnia"), "no son comunidades"),
    (_tabla(p10=120.0, p90=130.0), "p10 ≤ valor ≤ p90"),
    (pd.concat([_tabla(), _tabla()]), "repetidos"),
    (_tabla(valor=-1.0), "no negativo"),
])
def test_formato_rechaza_tablas_malas(tabla, mensaje):
    with pytest.raises(contrato.PrevisionInvalida, match=mensaje):
        contrato.validar(tabla, {"Aragón"})


def test_serie_nacional_solo_toma_meses_de_prevision():
    entrada = pd.DataFrame({"serie": "F3_co2", "fecha": _meses(14, "2026-11"),
                            "tipo": ["real", "real", *["prevision"] * 12], "valor": 100.0,
                            "p10": 80.0, "p90": 120.0})
    serie = serie_nacional(entrada, "F3_co2")
    assert len(serie) == 12 and serie["mes"].iloc[0] == pd.Timestamp("2027-01-01")


def test_proporcion_co2_pondera_por_generacion():
    municipios = pd.DataFrame({"ccaa": ["A", "B"], "co2_kg_mwh": [50.0, 250.0]})
    energia = pd.DataFrame({"ccaa": ["A", "B", "A"], "grupo": "generacion", "anio": [2025, 2025, 2024],
                            "valor_gwh": [300.0, 100.0, 999.0]})
    proporcion = proporcion_co2(municipios, energia)  # nacional = (50·300 + 250·100) / 400 = 100
    assert proporcion == pytest.approx({"A": 0.5, "B": 2.5})


def test_construir_reparte_precio_igual_y_co2_por_mix():
    filas = []
    for serie in ("F2_precio_electricidad", "F3_co2"):
        filas.append(pd.DataFrame({"serie": serie, "fecha": _meses(), "tipo": "prevision",
                                   "valor": 100.0, "p10": 90.0, "p90": 110.0}))
    municipios = pd.DataFrame({"ccaa": ["A", "B"], "co2_kg_mwh": [50.0, 150.0]})
    energia = pd.DataFrame({"ccaa": ["A", "B"], "grupo": "generacion", "anio": 2025, "valor_gwh": [1.0, 1.0]})
    tablas = construir(pd.concat(filas), municipios, energia)
    precio = tablas["precio_electricidad"].groupby("ambito")["valor"].first()
    co2 = tablas["factor_emision"].groupby("ambito")[["valor", "p90"]].first()
    assert precio.to_dict() == {"A": 100.0, "B": 100.0}
    assert co2.loc["A"].tolist() == pytest.approx([50.0, 55.0])
    assert co2.loc["B"].tolist() == pytest.approx([150.0, 165.0])
    for tabla in tablas.values():
        contrato.validar(tabla, {"A", "B"})


def _municipio(ine, ccaa):
    razones = {clave: dict.fromkeys(columnas, 10) for clave, columnas in REGLAS.items()}
    razones["energia"].update(mw_libres_max_50km=500, co2_kg_mwh=100)
    return {"ine": ine, "ccaa": ccaa, "razones": razones}


def _prevision(ambito, valor, unidad):
    return {"ambito": ambito, "unidad": unidad, "origen": f"prueba {ambito}",
            "serie": [{"mes": f"2027-{m:02d}", "valor": valor, "p10": valor - 10, "p90": valor + 10}
                      for m in range(1, 13)]}


def test_simulador_prefiere_comunidad_luego_espana_luego_historico():
    datos = {"municipios": [_municipio("22125", "Aragón"), _municipio("28079", "Comunidad de Madrid")],
             "historico": {"precio_electricidad": {"valor": 80, "origen": "REE", "periodo": "2025"}},
             "previsiones": {
                 "precio_electricidad": {"Aragón": _prevision("Aragón", 120, "€/MWh"),
                                         "España": _prevision("España", 100, "€/MWh")},
                 "factor_emision": {"Aragón": _prevision("Aragón", 60, "kg CO2/MWh")},
             }}
    sims = {f["ine"]: f["simulacion"] for f in evaluar(datos, Proyecto(), puntuar(datos))["municipios"]}
    assert sims["22125"]["precio"]["valor"] == 120 and sims["22125"]["precio"]["p90"] == 130
    assert sims["28079"]["precio"]["valor"] == 100
    assert sims["22125"]["factor"]["valor"] == 60
    assert sims["28079"]["factor"]["origen"].startswith("Gold")  # sin previsión: histórico de Gold
    del datos["previsiones"]["precio_electricidad"]["España"]
    sims = {f["ine"]: f["simulacion"] for f in evaluar(datos, Proyecto(), puntuar(datos))["municipios"]}
    assert sims["28079"]["precio"]["origen"] == "REE"
