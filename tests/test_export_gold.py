"""Tests de src/warehouse/export_gold.py (capa GOLD del dashboard)."""
from __future__ import annotations

import duckdb
import pandas as pd
import pytest

from config.settings import WAREHOUSE_DIR
from src.warehouse.export_gold import (
    _asignar_municipio_cercano, _estado_grupo, _sql_precio_mensual, _validar_nudos_en_ccaa,
)


def test_estado_grupo_agrupa_operativos_y_mantiene_el_resto():
    estado = pd.Series(["operativo", "operativo_sin_verificar", "en_construccion", "planificado"])

    assert _estado_grupo(estado).tolist() == [
        "operativo", "operativo", "en_construccion", "planificado",
    ]


def test_agregacion_mensual_de_precios_con_datos_inventados():
    precios = pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-01-02", "2025-02-01"]).date,
        "tipo": ["spot", "spot", "spot", "pvpc"],
        "precio_eur_mwh": [10.0, 20.0, 30.0, 50.0],
    })
    con = duckdb.connect()
    con.register("precios", precios)

    mensual = con.execute(_sql_precio_mensual("precios")).df()
    con.close()

    enero = mensual[(mensual["tipo"] == "spot")].iloc[0]
    assert str(pd.Timestamp(enero["mes"]).date()) == "2025-01-01"
    assert enero["precio_medio"] == pytest.approx(20.0)
    assert enero["precio_min"] == pytest.approx(10.0)
    assert enero["precio_max"] == pytest.approx(30.0)
    assert enero["n_horas"] == 3
    assert len(mensual) == 2


def test_dash_municipios_tiene_8135_ine_unicos():
    path = WAREHOUSE_DIR / "dash_municipios.parquet"
    if not path.exists():
        pytest.skip("Falta data/gold/dash_municipios.parquet: ejecuta python -m src.warehouse.export_gold")

    df = pd.read_parquet(path, columns=["ine"])

    assert len(df) == 8135
    assert df["ine"].nunique() == 8135


def test_dash_cpd_sin_nulos_geograficos_ni_tipo_vacio():
    path = WAREHOUSE_DIR / "dash_cpd.parquet"
    if not path.exists():
        pytest.skip("Falta data/gold/dash_cpd.parquet: ejecuta python -m src.warehouse.export_gold")

    df = pd.read_parquet(path)

    assert df[["provincia", "ccaa"]].notna().all().all()
    assert df["tipo"].notna().all()
    assert set(df["estado_grupo"]) <= {"operativo", "en_construccion", "planificado"}


def _geo_sintetica() -> pd.DataFrame:
    return pd.DataFrame({
        "ine": ["50001", "25001"],
        "municipio": ["Zaragoza", "Lleida"],
        "provincia": ["Zaragoza", "Lleida"],
        "ccaa": ["Aragón", "Cataluña"],
        "lat": [41.65, 41.62],
        "lon": [-0.88, 0.62],
    })


def test_nudo_solo_se_asigna_a_municipio_de_su_ccaa():
    # El nudo de Aragón está más cerca de Lleida (Cataluña) que de Zaragoza
    nudos = pd.DataFrame({
        "id_nudo": [1], "ccaa": ["Aragón"], "lat": [41.6], "lon": [0.6],
    })

    resultado = _asignar_municipio_cercano(nudos, _geo_sintetica())

    assert resultado.loc[0, "ine"] == "50001"
    assert resultado.loc[0, "provincia"] == "Zaragoza"


def test_validacion_lanza_si_provincia_esta_fuera_de_la_ccaa():
    geo = _geo_sintetica()
    nudos = pd.DataFrame({
        "id_nudo": [1], "ccaa": ["Aragón"], "ine": ["25001"],
        "municipio": ["Lleida"], "provincia": ["Lleida"],
    })

    with pytest.raises(RuntimeError):
        _validar_nudos_en_ccaa(nudos, geo)
