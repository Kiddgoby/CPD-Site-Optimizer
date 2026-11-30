"""Pestaña «Centros de datos»: KPIs, drill-down, mapa, operadores y tabla."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import (
    ETIQUETA_ESTADO,
    ORDEN_ESTADO,
    barras,
    formatear_numero,
    mapa_puntos,
)

# Nombres de columna legibles para la tabla.
COLUMNAS_TABLA = {
    "nombre": "Nombre",
    "operador": "Operador",
    "tipo": "Tipo",
    "estado": "Estado",
    "potencia_it_mw": "MW IT",
    "municipio": "Municipio",
    "provincia": "Provincia",
}


def _kpis(sel: pd.DataFrame) -> None:
    """Cuatro métricas de la selección actual."""
    operativos = int((sel["estado_grupo"] == "operativo").sum())
    en_curso = len(sel) - operativos
    con_mw = int(sel["potencia_it_mw"].notna().sum())
    mw = sel["potencia_it_mw"].sum()

    columnas = st.columns(4)
    columnas[0].metric("Centros de datos", formatear_numero(len(sel), ".0f"))
    columnas[1].metric("Operativos", formatear_numero(operativos, ".0f"))
    columnas[2].metric("En construcción o planificados", formatear_numero(en_curso, ".0f"))
    columnas[3].metric(
        "MW IT conocidos",
        formatear_numero(mw, ",.1f") if con_mw else "Sin dato",
        help=f"{con_mw} de {len(sel)} centros tienen potencia informada.",
    )


def _mapa(sel: pd.DataFrame) -> None:
    """Mapa de los centros de la selección, coloreados por estado."""
    st.subheader("Mapa")
    if sel.dropna(subset=["lat", "lon"]).empty:
        st.info("Ningún centro de la selección tiene coordenadas.")
        return
    datos_mapa = sel.assign(
        operador=sel["operador"].fillna("Sin dato"),
        mw=sel["potencia_it_mw"].map(
            lambda v: f"{formatear_numero(v, ',.1f')} MW" if pd.notna(v) else "MW sin dato"
        ),
    )
    fig = mapa_puntos(datos_mapa, color="estado_grupo", hover=["nombre", "operador", "mw"])
    st.plotly_chart(fig, width="stretch", key="cpd_mapa")


def _operadores(sel: pd.DataFrame) -> None:
    """Barras horizontales con los 10 operadores con más centros de la selección."""
    st.subheader("Operadores")
    if sel.empty:
        st.info("No hay centros para esta selección.")
        return
    conteo = (
        sel.assign(operador=sel["operador"].fillna("Sin dato"))
        .groupby("operador").size().sort_values(ascending=False).head(10)
        .rename("n").reset_index()
    )
    fig = barras(conteo, x="operador", y="n", orientacion="h",
                 titulo="Centros por operador (top 10)",
                 eje_x="Operador", eje_valor="Centros de datos", formato=",.0f")
    st.plotly_chart(fig, width="stretch", key="cpd_operadores")


def _tabla(sel: pd.DataFrame) -> None:
    """Tabla con los centros de la selección."""
    st.subheader("Centros de la selección")
    tabla = sel[list(COLUMNAS_TABLA)].rename(columns=COLUMNAS_TABLA)
    st.dataframe(tabla, hide_index=True, width="stretch")


def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave="cpd")

    todos = datos.cpd()
    estados = st.pills(
        "Estado", options=ORDEN_ESTADO, selection_mode="multi", default=ORDEN_ESTADO,
        format_func=lambda e: ETIQUETA_ESTADO[e], key="cpd_estados",
    )
    if not estados:
        st.info("Selecciona al menos un estado para ver centros de datos.")
        return
    base = todos[todos["estado_grupo"].isin(estados)]

    _kpis(territorio.filtrar(base))
    sel = territorio.drill_barras(
        base, valor=None, agregacion="count",
        titulo="Centros de datos por territorio",
        clave="cpd", etiqueta_valor="Centros de datos",
        color="estado_grupo",
    )

    columna_mapa, columna_ops = st.columns([3, 2])
    with columna_mapa:
        _mapa(sel)
    with columna_ops:
        _operadores(sel)

    _tabla(sel)
