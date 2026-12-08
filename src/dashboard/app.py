"""Dashboard del CPD-Site-Optimizer: viabilidad de centros de datos por municipio.

Lee solo la capa gold (data/gold/*.parquet). No hace ingeniería de datos.

Ejecutar desde la raíz del proyecto:
    streamlit run src/dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Permite importar config/ y src/ cuando Streamlit ejecuta este fichero directamente.
RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import streamlit as st  # noqa: E402

from src.dashboard import datos, territorio  # noqa: E402
from src.dashboard.datos import DatosNoDisponibles  # noqa: E402
from src.dashboard.vistas import (  # noqa: E402
    clima_riesgos,
    cpd,
    electricidad,
    infraestructuras,
    poblacion,
    ranking,
    recomendaciones,
    tabla,
    viabilidad,
)

st.set_page_config(page_title="CPD Site Optimizer", layout="wide")
st.title("CPD Site Optimizer")
st.caption("Viabilidad de centros de datos por municipio en España.")

# Pestañas y el módulo que dibuja cada una.
PESTANAS = [
    ("Recomendaciones", recomendaciones),
    ("Ranking", ranking),
    ("Viabilidad", viabilidad),
    ("Centros de datos", cpd),
    ("Electricidad", electricidad),
    ("Clima y riesgos", clima_riesgos),
    ("Población y economía", poblacion),
    ("Infraestructuras", infraestructuras),
    ("Tabla de datos", tabla),
]


def _renderizar(modulo) -> None:
    """Dibuja una pestaña; si faltan datos gold, muestra el error en vez de romper la app."""
    try:
        modulo.render()
    except DatosNoDisponibles as error:
        st.error(str(error))


try:
    municipios = datos.municipios()
except DatosNoDisponibles as error:
    st.error(str(error))
    st.stop()

st.sidebar.caption("Origen de los datos: capa gold (data/gold/*.parquet), solo lectura.")
territorio.selector_sidebar(municipios)

nombres = [nombre for nombre, _ in PESTANAS]
for pestana, (_, modulo) in zip(st.tabs(nombres), PESTANAS):
    with pestana:
        _renderizar(modulo)
