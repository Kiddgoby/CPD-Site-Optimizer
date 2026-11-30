"""Drill-down territorial compartido por todas las pestañas del dashboard.

Estado global en st.session_state:
    sel_ccaa      comunidad autónoma elegida (None = toda España)
    sel_provincia provincia elegida (None = todas las provincias de la CCAA)

Niveles: CCAA -> provincia -> municipio. Las funciones de la sección "lógica
pura" no llaman a Streamlit y se prueban en tests/test_dashboard.py.
"""
from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from src.dashboard.graficos import ETIQUETA_ESTADO, barras

CLAVE_CCAA = "sel_ccaa"
CLAVE_PROVINCIA = "sel_provincia"

# Claves de los widgets de la barra lateral (distintas del estado global).
_W_CCAA = "_w_sel_ccaa"
_W_PROVINCIA = "_w_sel_provincia"

TODA_ESPANA = "Toda España"
TODAS_PROVINCIAS = "Todas las provincias"

# Nº de barras a partir del cual los municipios se dibujan en horizontal.
UMBRAL_HORIZONTAL = 12

_ACCION = {"count": "Recuento", "sum": "Suma", "median": "Mediana", "mean": "Media"}
_NIVEL_PLURAL = {"ccaa": "comunidad", "provincia": "provincia", "municipio": "municipio"}
_CLAVES = {
    "ccaa": ["ccaa"],
    "provincia": ["provincia"],
    "municipio": ["municipio", "provincia"],
}


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def nivel_drill(ccaa: Optional[str], provincia: Optional[str]) -> str:
    """Nivel que se muestra según la selección: 'ccaa', 'provincia' o 'municipio'."""
    if ccaa is None:
        return "ccaa"
    if provincia is None:
        return "provincia"
    return "municipio"


def filtrar_df(df: pd.DataFrame, ccaa: Optional[str], provincia: Optional[str]) -> pd.DataFrame:
    """Filas de df que pertenecen a la selección (columnas ccaa y provincia)."""
    salida = df
    if ccaa is not None:
        salida = salida[salida["ccaa"] == ccaa]
    if provincia is not None:
        salida = salida[salida["provincia"] == provincia]
    return salida


def agregar_por_nivel(df: pd.DataFrame, nivel: str, valor: Optional[str] = None,
                      agregacion: str = "count", color: Optional[str] = None,
                      top: Optional[int] = None) -> pd.DataFrame:
    """Agrega df por el nivel indicado.

    Devuelve columnas: etiqueta (nombre del territorio), [color], valor.
    Ordenado de mayor a menor total. Con `top`, solo las n primeras etiquetas.
    agregacion: 'count' (filas), 'sum', 'median' o 'mean' sobre la columna `valor`.
    """
    if nivel not in _CLAVES:
        raise ValueError(f"Nivel desconocido: {nivel!r}")
    if agregacion not in _ACCION:
        raise ValueError(f"Agregación desconocida: {agregacion!r}")
    if agregacion != "count" and valor is None:
        raise ValueError("Hace falta indicar la columna 'valor' para esta agregación")

    claves = list(_CLAVES[nivel]) + ([color] if color else [])
    agrupado = df.groupby(claves)
    if agregacion == "count":
        resultado = agrupado.size().rename("valor").reset_index()
    else:
        resultado = agrupado[valor].agg(agregacion).rename("valor").reset_index()

    resultado = resultado.rename(columns={nivel: "etiqueta"})
    totales = resultado.groupby("etiqueta")["valor"].sum().sort_values(ascending=False)
    if top is not None:
        totales = totales.head(top)
    orden = {nombre: i for i, nombre in enumerate(totales.index)}
    resultado = resultado[resultado["etiqueta"].isin(totales.index)].copy()
    resultado["_orden"] = resultado["etiqueta"].map(orden)
    columnas = ["etiqueta"] + ([color] if color else []) + ["valor"]
    return resultado.sort_values(["_orden"] + ([color] if color else []))[columnas].reset_index(drop=True)


def criterio(nivel: str, agregacion: str, etiqueta_valor: str) -> str:
    """Texto que explica qué se agrega y cómo, para el pie del gráfico."""
    if agregacion == "count":
        que = "Recuento de filas"
    else:
        que = f"{_ACCION[agregacion]} de {etiqueta_valor.lower()}"
    if nivel == "municipio":
        return f"{que} por municipio"
    if agregacion == "count":
        return f"{que} por {_NIVEL_PLURAL[nivel]}"
    return f"{que}: {_ACCION[agregacion].lower()} de los municipios de cada {_NIVEL_PLURAL[nivel]}"


# ---------------------------------------------------------------------------
# Estado y widgets
# ---------------------------------------------------------------------------

def seleccion() -> tuple[str | None, str | None]:
    """(ccaa, provincia) elegidas en el estado global. None = sin seleccionar."""
    return (st.session_state.get(CLAVE_CCAA), st.session_state.get(CLAVE_PROVINCIA))


def _cambia_ccaa() -> None:
    """Callback del selectbox de CCAA: actualiza el estado y borra la provincia."""
    valor = st.session_state[_W_CCAA]
    st.session_state[CLAVE_CCAA] = None if valor == TODA_ESPANA else valor
    st.session_state[CLAVE_PROVINCIA] = None
    st.session_state[_W_PROVINCIA] = TODAS_PROVINCIAS


def _cambia_provincia() -> None:
    """Callback del selectbox de provincia: actualiza el estado global."""
    valor = st.session_state[_W_PROVINCIA]
    st.session_state[CLAVE_PROVINCIA] = None if valor == TODAS_PROVINCIAS else valor


def _ir_a_espana() -> None:
    """Migas: vuelve a toda España."""
    st.session_state[CLAVE_CCAA] = None
    st.session_state[CLAVE_PROVINCIA] = None
    st.session_state[_W_CCAA] = TODA_ESPANA
    st.session_state[_W_PROVINCIA] = TODAS_PROVINCIAS


def _ir_a_ccaa() -> None:
    """Migas: vuelve a la comunidad autónoma sin provincia."""
    st.session_state[CLAVE_PROVINCIA] = None
    st.session_state[_W_PROVINCIA] = TODAS_PROVINCIAS


def selector_sidebar(municipios_df: pd.DataFrame) -> None:
    """Dos selectbox en la barra lateral sincronizados con el estado global."""
    ccaas = sorted(municipios_df["ccaa"].dropna().unique().tolist())
    ccaa, provincia = seleccion()
    if ccaa not in ccaas:
        ccaa = None
    provincias = []
    if ccaa is not None:
        provincias = sorted(
            municipios_df.loc[municipios_df["ccaa"] == ccaa, "provincia"].dropna().unique().tolist()
        )
    if provincia not in provincias:
        provincia = None
    st.session_state[CLAVE_CCAA] = ccaa
    st.session_state[CLAVE_PROVINCIA] = provincia

    # Los widgets toman su valor del estado global antes de crearse (así un clic
    # en un gráfico también actualiza el selectbox).
    # Los selectbox usan textos («Toda España») en vez de None: con None Streamlit
    # muestra el marcador vacío «Choose an option».
    st.session_state[_W_CCAA] = ccaa or TODA_ESPANA
    st.session_state[_W_PROVINCIA] = provincia or TODAS_PROVINCIAS

    st.sidebar.subheader("Territorio")
    st.sidebar.selectbox(
        "Comunidad autónoma",
        options=[TODA_ESPANA] + ccaas,
        key=_W_CCAA,
        on_change=_cambia_ccaa,
    )
    st.sidebar.selectbox(
        "Provincia",
        options=[TODAS_PROVINCIAS] + provincias,
        key=_W_PROVINCIA,
        on_change=_cambia_provincia,
        disabled=ccaa is None,
    )


def migas(clave: str = "migas") -> None:
    """Migas de pan (España › CCAA › Provincia) con botones para subir de nivel.

    `clave` debe ser única por pestaña (p. ej. 'cpd'): los botones son widgets.
    """
    ccaa, provincia = seleccion()
    partes = ["España"] + ([ccaa] if ccaa else []) + ([provincia] if provincia else [])
    botones = []
    if ccaa:
        botones.append(("↩ España", f"{clave}_btn_espana", _ir_a_espana))
    if provincia:
        botones.append((f"↩ {ccaa}", f"{clave}_btn_ccaa", _ir_a_ccaa))

    texto = " › ".join(partes)
    if not botones:
        st.markdown(f"**{texto}**")
        return
    columnas = st.columns([6] + [2] * len(botones))
    columnas[0].markdown(f"**{texto}**")
    for columna, (etiqueta, clave_boton, accion) in zip(columnas[1:], botones):
        columna.button(etiqueta, key=clave_boton, on_click=accion)


def filtrar(df: pd.DataFrame) -> pd.DataFrame:
    """Filtra df por la selección global (columnas ccaa y provincia)."""
    ccaa, provincia = seleccion()
    return filtrar_df(df, ccaa, provincia)


# ---------------------------------------------------------------------------
# Componente central: gráfico de barras con drill-down
# ---------------------------------------------------------------------------

def _formato_por_defecto(agregacion: str) -> str:
    """Formato d3 de las etiquetas según la agregación."""
    return ",.0f" if agregacion in ("count", "sum") else ",.1f"


def drill_barras(df: pd.DataFrame, valor: Optional[str], agregacion: str, titulo: str,
                 clave: str, etiqueta_valor: str, color: Optional[str] = None,
                 top_municipios: int = 30, formato: Optional[str] = None) -> pd.DataFrame:
    """Gráfico de barras que baja de CCAA a provincia y de provincia a municipio.

    df: columnas ccaa, provincia, municipio y `valor` (no hace falta con count).
    agregacion: 'count', 'sum', 'median' o 'mean'.
    clave: identificador único del gráfico en la página (se usa en la key de Plotly).
    color: columna para apilar las barras (p. ej. 'estado_grupo').
    formato: formato d3 de las etiquetas (por defecto ',.0f' o ',.1f').

    Las barras de CCAA y provincia son clicables: al hacer clic se actualiza el
    estado global y se vuelve a pintar la página. Devuelve df filtrado por la selección.
    """
    ccaa, provincia = seleccion()
    datos = filtrar_df(df, ccaa, provincia)
    nivel = nivel_drill(ccaa, provincia)
    top = top_municipios if nivel == "municipio" else None
    agregados = agregar_por_nivel(datos, nivel, valor, agregacion, color, top)

    if agregados.empty:
        st.info("No hay datos para esta selección.")
        return datos

    horizontal = nivel == "municipio" and agregados["etiqueta"].nunique() > UMBRAL_HORIZONTAL
    fig = barras(
        agregados, x="etiqueta", y="valor", color=color,
        orientacion="h" if horizontal else "v",
        titulo=titulo,
        eje_x=_NIVEL_PLURAL[nivel].capitalize(),
        eje_valor=etiqueta_valor,
        formato=formato or _formato_por_defecto(agregacion),
        ordenar_total=True,
    )
    if color == "estado_grupo":
        fig.for_each_trace(lambda t: t.update(name=ETIQUETA_ESTADO.get(t.name, t.name)))

    clave_grafico = f"{clave}_{nivel}_{ccaa}_{provincia}_{color}_{agregacion}"
    if nivel == "municipio":
        st.plotly_chart(fig, width="stretch", key=clave_grafico, on_select="ignore")
    else:
        evento = st.plotly_chart(
            fig, width="stretch", key=clave_grafico,
            on_select="rerun", selection_mode="points",
        )
        puntos = evento.selection.points if evento is not None else []
        if puntos and puntos[0].get("x") is not None:
            pulsado = str(puntos[0]["x"])
            if nivel == "ccaa":
                st.session_state[CLAVE_CCAA] = pulsado
                st.session_state[CLAVE_PROVINCIA] = None
            else:
                st.session_state[CLAVE_PROVINCIA] = pulsado
            st.rerun()

    pie = criterio(nivel, agregacion, etiqueta_valor)
    if nivel == "municipio":
        pie += f" · top {top_municipios} municipios"
    else:
        pie += " · haz clic en una barra para bajar de nivel"
    st.caption(pie)
    return datos
