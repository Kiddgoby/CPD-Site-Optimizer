"""Carga de datos del dashboard desde el Data Warehouse (capa gold).

Solo lectura: el dashboard abre DuckDB con read_only=True, así que nunca
escribe en el almacén ni bloquea a src/warehouse/build.py.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

from config.settings import WAREHOUSE_DIR

DB_PATH: Path = WAREHOUSE_DIR / "cpd_warehouse.duckdb"

# Columnas que usa el dashboard de la vista plana vw_features_municipio.
COLUMNAS_MUNICIPIO = [
    "ine", "municipio", "provincia", "ccaa", "lat", "lon",
    "tiene_cpd_operativo", "n_cpd_operativos", "mw_cpd_operativos",
    "poblacion", "renta_neta_persona", "tasa_paro_aprox_pct",
    "mw_libres_max_50km", "dist_nudo_ree_km", "dist_universidades_km",
    "dist_autopista_km", "dist_aeropuerto_km", "n_industrial_10km",
    "altitud_m", "pct_inundable_t500", "n_sismos_50km",
    "valor_tasado_eur_m2", "indice_aridez",
]


class WarehouseNoDisponible(RuntimeError):
    """El Data Warehouse todavía no existe: hay que construirlo primero."""


def _consulta(sql: str) -> pd.DataFrame:
    """Ejecuta una consulta de solo lectura sobre el Data Warehouse."""
    if not DB_PATH.exists():
        raise WarehouseNoDisponible(
            f"No encuentro {DB_PATH}. Construye el almacén con "
            "`python -m src.warehouse.build` y vuelve a cargar la página."
        )
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        return con.execute(sql).fetchdf()
    finally:
        con.close()


@st.cache_data(ttl="1h", show_spinner="Leyendo el Data Warehouse...")
def cargar_municipios() -> pd.DataFrame:
    """Una fila por municipio (8.135) con las variables del dashboard."""
    columnas = ", ".join(COLUMNAS_MUNICIPIO)
    return _consulta(f"SELECT {columnas} FROM vw_features_municipio")


@st.cache_data(ttl="1h", show_spinner=False)
def cargar_cpd() -> pd.DataFrame:
    """Centros de datos de España con su municipio (tabla de hechos fact_cpd)."""
    return _consulta(
        """
        SELECT c.nombre, c.operador, c.estado, c.potencia_it_mw,
               c.lat, c.lon, c.ine, g.municipio
        FROM fact_cpd AS c
        LEFT JOIN dim_geografia AS g ON g.ine = c.ine
        """
    )


@st.cache_data(ttl="1h", show_spinner=False)
def listar_tablas() -> list[str]:
    """Nombres de todas las tablas y vistas del Data Warehouse."""
    tablas = _consulta(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'main' ORDER BY table_name"
    )
    return tablas["table_name"].tolist()


@st.cache_data(ttl="1h", show_spinner="Leyendo la tabla...")
def cargar_tabla(nombre: str) -> pd.DataFrame:
    """Tabla completa. Solo acepta nombres que existen en el almacén."""
    if nombre not in listar_tablas():
        raise ValueError(f"La tabla «{nombre}» no existe en el Data Warehouse.")
    return _consulta(f'SELECT * FROM "{nombre}"')
