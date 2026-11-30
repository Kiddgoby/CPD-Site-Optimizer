from __future__ import annotations

import pandas as pd

from src.etl import electricidad as etl


def test_parse_precios_y_conversion_utc_con_offset_mixto():
    payload = {"included": [
        {"attributes": {"title": "PVPC", "values": [
            {"value": 100.0, "percentage": 0.5, "datetime": "2025-03-01T00:00:00.000+01:00"},
            {"value": 50.5, "percentage": 0.5, "datetime": "2025-03-30T03:00:00.000+02:00"},
        ]}},
        {"attributes": {"title": "Otra serie", "values": [
            {"value": 1.0, "percentage": 0.1, "datetime": "2025-03-01T00:00:00.000+01:00"},
        ]}},
    ]}
    filas = pd.DataFrame(etl.parse_precios(payload),
                         columns=["datetime_raw", "tipo", "precio_eur_mwh"])
    assert set(filas["tipo"]) == {"pvpc"}  # la serie desconocida se descarta

    silver = etl.build_precios(filas)

    assert list(silver.columns) == ["datetime_utc", "fecha", "hora_local", "tipo", "precio_eur_mwh"]
    # 00:00 +01:00 del 1 de marzo = 23:00 UTC del 28 de febrero; hora local 0
    primera = silver.iloc[0]
    assert primera["datetime_utc"] == pd.Timestamp("2025-02-28 23:00", tz="UTC")
    assert primera["hora_local"] == 0
    assert str(primera["fecha"]) == "2025-03-01"
    # 03:00 +02:00 (cambio de hora) = 01:00 UTC; en Madrid son las 03:00 CEST
    ultima = silver.iloc[-1]
    assert ultima["datetime_utc"] == pd.Timestamp("2025-03-30 01:00", tz="UTC")
    assert ultima["hora_local"] == 3


def test_spot_en_cuartos_de_hora_se_agrega_a_hora_con_media():
    filas = pd.DataFrame(
        [
            ("2025-10-01T00:00:00.000+02:00", "spot", 10.0),
            ("2025-10-01T00:15:00.000+02:00", "spot", 20.0),
            ("2025-10-01T00:30:00.000+02:00", "spot", 30.0),
            ("2025-10-01T00:45:00.000+02:00", "spot", 40.0),
            # duplicado exacto de un cuarto: no debe contar dos veces
            ("2025-10-01T00:15:00.000+02:00", "spot", 20.0),
        ],
        columns=["datetime_raw", "tipo", "precio_eur_mwh"],
    )

    silver = etl.build_precios(filas)

    assert len(silver) == 1
    assert silver.iloc[0]["datetime_utc"] == pd.Timestamp("2025-09-30 22:00", tz="UTC")
    assert silver.iloc[0]["precio_eur_mwh"] == 25.0


def test_normalizar_nombre_quita_acentos_y_mayusculas():
    assert etl.normalizar_nombre("Andalucía") == "andalucia"
    assert etl.normalizar_nombre("Región de Murcia") == etl.normalizar_nombre("REGION DE MURCIA")
    assert etl.normalizar_nombre("  Castilla-La  Mancha ") == "castilla-la mancha"


def test_parse_ccaa_anidado_descarta_total_de_generacion():
    data = {"included": [
        {"type": "Generación total", "attributes": {"title": "Generación total", "values": [
            {"value": 900.0, "datetime": "2024-01-01T00:00:00.000+01:00"}]}},
        {"type": "Eólica", "attributes": {"title": "Eólica", "content": [
            {"attributes": {"title": "Eólica", "values": [
                {"value": 300.0, "datetime": "2024-01-01T00:00:00.000+01:00"}]}}]}},
    ]}

    filas = etl.parse_ccaa(data, "generacion", "16", "Extremadura")

    assert len(filas) == 1
    assert filas[0] == {"cod_ccaa": "16", "ccaa": "Extremadura", "anio": 2024,
                        "grupo": "generacion", "indicador": "eólica", "valor_mwh": 300.0}
