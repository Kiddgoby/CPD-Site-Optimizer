"""Carga de datos del dashboard desde la capa gold (Parquet).

Solo lectura: cada función lee un Parquet de data/gold/ y lo cachea.
El dashboard no hace ingeniería de datos (ni DuckDB, ni silver, ni bronze).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from config.settings import WAREHOUSE_DIR

INSTRUCCIONES_GOLD = (
    "Genera la capa gold con `python -m src.warehouse.build` y "
    "`python -m src.warehouse.export_gold`, y vuelve a cargar la página."
)


class DatosNoDisponibles(RuntimeError):
    """Falta un fichero de la capa gold; el mensaje indica cómo generarlo."""


def _ruta(nombre: str) -> Path:
    """Ruta absoluta de un Parquet de la capa gold."""
    return WAREHOUSE_DIR / f"{nombre}.parquet"


def _leer(nombre: str) -> pd.DataFrame:
    """Lee un Parquet de la capa gold o lanza DatosNoDisponibles si no existe."""
    ruta = _ruta(nombre)
    if not ruta.exists():
        raise DatosNoDisponibles(f"No encuentro {ruta}. {INSTRUCCIONES_GOLD}")
    return pd.read_parquet(ruta)


@st.cache_data(ttl="1h", show_spinner="Leyendo municipios...")
def municipios() -> pd.DataFrame:
    """Una fila por municipio (8.135) con todas las variables del dashboard."""
    return _leer("dash_municipios")


@st.cache_data(ttl="1h", show_spinner=False)
def resultados() -> pd.DataFrame:
    """Tabla de resultados común (índice, puesto y notas por criterio), ya validada."""
    from src.resultados import contrato

    try:
        return contrato.leer()
    except FileNotFoundError as error:
        raise DatosNoDisponibles(str(error)) from error


@st.cache_data(ttl="1h", show_spinner=False)
def cpd() -> pd.DataFrame:
    """Centros de datos de España con su municipio, provincia y comunidad."""
    return _leer("dash_cpd")


@st.cache_data(ttl="1h", show_spinner=False)
def nudos() -> pd.DataFrame:
    """Nudos de la red de transporte eléctrico con capacidad libre."""
    return _leer("dash_nudos")


@st.cache_data(ttl="1h", show_spinner=False)
def poblacion_serie() -> pd.DataFrame:
    """Serie de población por municipio y año."""
    return _leer("dash_poblacion_serie")


@st.cache_data(ttl="1h", show_spinner=False)
def precio_mensual() -> pd.DataFrame:
    """Precio mensual de la electricidad."""
    return _leer("dash_precio_mensual")


@st.cache_data(ttl="1h", show_spinner=False)
def precio_perfil_horario() -> pd.DataFrame:
    """Perfil horario medio del precio de la electricidad."""
    return _leer("dash_precio_perfil_horario")


@st.cache_data(ttl="1h", show_spinner=False)
def demanda_mensual() -> pd.DataFrame:
    """Demanda eléctrica mensual."""
    return _leer("dash_demanda_mensual")


@st.cache_data(ttl="1h", show_spinner=False)
def ccaa_energia() -> pd.DataFrame:
    """Resumen energético por comunidad autónoma."""
    return _leer("dash_ccaa_energia")


@st.cache_data(ttl="1h", show_spinner="Leyendo la viabilidad...")
def viabilidad() -> pd.DataFrame:
    """Fórmula de viabilidad por municipio (python -m src.models.viabilidad)."""
    try:
        return _leer("viabilidad_municipios")
    except DatosNoDisponibles as error:
        raise DatosNoDisponibles(f"{error} Después ejecuta `python -m src.models.viabilidad`.") from error


@st.cache_data(ttl="1h", show_spinner=False)
def comprobaciones_viabilidad() -> dict | None:
    """Resultado de python -m src.models.comprobar_viabilidad (None si aún no se ha ejecutado)."""
    import json

    from config.settings import ROOT_DIR

    ruta = ROOT_DIR / "docs" / "viabilidad" / "comprobaciones.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else None
