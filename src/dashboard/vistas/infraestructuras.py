"""Pestaña «Infraestructuras»: distancias a red eléctrica, conectividad y transporte.

Todo sale de la capa gold (datos.municipios()). Las distancias son en línea recta.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import caja, formatear_numero, mapa_puntos
from src.dashboard.compat import con_alt

# columna -> (etiqueta, unidad, agregación del drill-down, por qué importa para un CPD)
VARIABLES: dict[str, tuple[str, str, str, str]] = {
    "dist_autopista_km": (
        "Distancia a autopista", "km", "median",
        "Acceso por carretera para camiones de obra, equipos y personal de operación.",
    ),
    "dist_aeropuerto_km": (
        "Distancia a aeropuerto", "km", "median",
        "Facilita la llegada de técnicos y proveedores internacionales para mantenimiento.",
    ),
    "dist_puerto_km": (
        "Distancia a puerto", "km", "median",
        "Importante para importar equipos voluminosos (racks, generadores, climatización).",
    ),
    "dist_subestacion_km": (
        "Distancia a subestación eléctrica", "km", "median",
        "Cuanto más cerca, menos obra de línea de alta tensión y menor coste de conexión.",
    ),
    "dist_nudo_ree_km": (
        "Distancia a nudo de REE", "km", "median",
        "El nudo de Red Eléctrica de España es el punto de conexión a la red de transporte.",
    ),
    "dist_ix_km": (
        "Distancia a punto neutro de Internet (IX)", "km", "median",
        "Cerca de un IX se reduce la latencia y el coste de tránsito de datos.",
    ),
    "dist_amarre_cable_km": (
        "Distancia a amarre de cable submarino", "km", "median",
        "Conectividad internacional por cable submarino; más lejos, más latencia y coste.",
    ),
    "dist_universidades_km": (
        "Distancia a universidades", "km", "median",
        "Cercanía a talento técnico para operación, ingeniería y formación.",
    ),
    "dist_industrial_km": (
        "Distancia a suelo industrial", "km", "median",
        "Suelo industrial cercano suele tener urbanización, accesos y permisos más sencillos.",
    ),
    "n_industrial_10km": (
        "Zonas de suelo industrial a 10 km", "nº", "median",
        "Más zonas industriales cerca amplían la oferta de parcelas viables (más es mejor).",
    ),
    "dist_embalse_km": (
        "Distancia a embalse", "km", "median",
        "Fuente de agua para refrigeración en algunas tecnologías; también afecta a riesgos.",
    ),
    "altitud_m": (
        "Altitud", "m", "median",
        "Influye en el clima (refrigeración free-cooling) y en la complejidad de la obra.",
    ),
    "pendiente_media_pct": (
        "Pendiente media", "%", "median",
        "Terrenos llanos reducen movimientos de tierra y coste de cimentación.",
    ),
}

# Variables en las que más valor es mejor (el resto: menos es mejor).
MAS_ES_MEJOR = {"n_industrial_10km"}

# Distancias normalizadas que entran en la accesibilidad combinada.
COLUMNAS_ACCESIBILIDAD = [
    "dist_autopista_km",
    "dist_subestacion_km",
    "dist_aeropuerto_km",
    "dist_ix_km",
]
N_ACCESIBILIDAD = 15


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def _etiqueta_con_unidad(columna: str) -> str:
    """Nombre legible y unidad, p. ej. 'Distancia a autopista (km)'."""
    etiqueta, unidad, _, _ = VARIABLES[columna]
    return f"{etiqueta} ({unidad})"


def _normalizar(df: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    """Cada columna dividida por su máximo en df (0 a 1; 0 si el máximo no es positivo)."""
    normalizado = pd.DataFrame(index=df.index)
    for columna in columnas:
        maximo = df[columna].max()
        if pd.notna(maximo) and maximo > 0:
            normalizado[columna] = df[columna] / maximo
        else:
            normalizado[columna] = 0.0
    return normalizado


def accesibilidad_combinada(df: pd.DataFrame,
                            columnas: list[str] | None = None) -> pd.Series:
    """Suma de distancias normalizadas por su máximo en df. Menor = mejor.

    Rango 0 a len(columnas). Si a un municipio le falta alguna distancia, su
    puntuación es NaN (no se compara con una puntuación incompleta).
    """
    columnas = columnas or COLUMNAS_ACCESIBILIDAD
    return _normalizar(df, columnas).sum(axis=1, skipna=False)


def mejores_accesibilidad(df: pd.DataFrame, n: int = N_ACCESIBILIDAD) -> pd.DataFrame:
    """Los n municipios con menor accesibilidad combinada, de mejor a peor."""
    columnas = COLUMNAS_ACCESIBILIDAD
    puntuacion = accesibilidad_combinada(df, columnas).dropna()
    orden = puntuacion.nsmallest(n).index
    salida = df.loc[orden, ["municipio", "provincia", "ccaa", *columnas]].copy()
    salida["puntuacion"] = puntuacion.loc[orden]
    return salida.reset_index(drop=True)


def _valores(df: pd.DataFrame, columna: str) -> pd.Series:
    """Valores de la columna sin nulos (para resúmenes y KPIs)."""
    return df[columna].dropna()


# ---------------------------------------------------------------------------
# Componentes de la vista
# ---------------------------------------------------------------------------

def _kpis(sel: pd.DataFrame) -> None:
    """Cuatro métricas de la selección: medianas de distancia y nº con suelo industrial."""
    columnas = st.columns(4)
    columnas[0].metric(
        "Mediana distancia a autopista",
        f"{formatear_numero(_valores(sel, 'dist_autopista_km').median(), ',.1f')} km",
        help="Menos es mejor.",
    )
    columnas[1].metric(
        "Mediana distancia a subestación",
        f"{formatear_numero(_valores(sel, 'dist_subestacion_km').median(), ',.1f')} km",
        help="Menos es mejor.",
    )
    columnas[2].metric(
        "Mediana distancia a IX",
        f"{formatear_numero(_valores(sel, 'dist_ix_km').median(), ',.0f')} km",
        help="Menos es mejor. Los IX solo están en Madrid, Barcelona, Valencia y Elche.",
    )
    con_industrial = int((sel["n_industrial_10km"] > 0).sum()) if not sel.empty else 0
    columnas[3].metric(
        "Municipios con suelo industrial a menos de 10 km",
        formatear_numero(con_industrial, ".0f"),
        help=f"De {len(sel)} municipios de la selección.",
    )


def _mapa(sel: pd.DataFrame, variable: str) -> None:
    """Mapa de puntos de los municipios de la selección, coloreados por la variable."""
    if sel.dropna(subset=["lat", "lon"]).empty:
        st.info("Ningún municipio de la selección tiene coordenadas.")
        return
    fig = mapa_puntos(
        sel.assign(provincia=sel["provincia"].fillna("Sin dato")),
        color=variable,
        hover=["municipio", "provincia"],
    )
    fig.update_layout(coloraxis_colorbar={"title": {"text": VARIABLES[variable][1]}})
    con_alt(st.plotly_chart, fig, width="stretch", key="infra_mapa", alt="Mapa de municipios coloreados por la variable elegida")


def _histograma(sel: pd.DataFrame, variable: str) -> None:
    """Histograma de los municipios de una provincia (no hay subnivel más bajo)."""
    etiqueta = _etiqueta_con_unidad(variable)
    fig = px.histogram(sel.dropna(subset=[variable]), x=variable, nbins=30)
    fig.update_traces(marker_color="#3D6FB6")
    fig.update_layout(
        title={"text": f"Municipios por {etiqueta.lower()}", "x": 0, "font": {"size": 15}},
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        separators=",.", showlegend=False, height=460, bargap=0.1,
    )
    fig.update_xaxes(title_text=etiqueta)
    fig.update_yaxes(title_text="Municipios")
    st.plotly_chart(fig, width="stretch", key="infra_histograma")


def _caja_o_histograma(sel: pd.DataFrame, variable: str, ccaa: str | None,
                       provincia: str | None) -> None:
    """Diagrama de caja por CCAA o por provincia, o histograma si hay provincia."""
    etiqueta = _etiqueta_con_unidad(variable)
    if provincia is not None:
        _histograma(sel, variable)
        st.caption("Cada barra agrupa municipios con un valor similar.")
        return
    if ccaa is None:
        subnivel, titulo, eje_x = "ccaa", "Distribución por comunidad autónoma", "Comunidad autónoma"
    else:
        subnivel, titulo, eje_x = "provincia", "Distribución por provincia", "Provincia"
    fig = caja(sel.dropna(subset=[variable]), x=subnivel, y=variable, titulo=titulo,
               eje_x=eje_x, eje_valor=etiqueta)
    st.plotly_chart(fig, width="stretch", key=f"infra_caja_{subnivel}")
    st.caption("Línea central = mediana; la caja abarca el 50 % central de los municipios.")


def _accesibilidad(sel: pd.DataFrame) -> None:
    """Tabla de los 15 municipios mejor conectados según el índice combinado."""
    st.subheader("Accesibilidad combinada")
    st.caption(
        "Índice orientativo: para cada distancia (autopista, subestación, aeropuerto e IX) "
        "se divide cada valor entre el máximo de la selección, así todas quedan entre 0 y 1; "
        "después se suman. Rango 0 a 4: menor = mejor. No es el modelo de viabilidad."
    )
    if sel.empty:
        st.info("No hay municipios para esta selección.")
        return
    tabla = mejores_accesibilidad(sel)
    if tabla.empty:
        st.info("Ningún municipio tiene las cuatro distancias informadas.")
        return
    con_alt(st.dataframe,
        tabla,
        hide_index=True,
        width="stretch",
        alt="Los 15 municipios con mejor accesibilidad combinada",
        column_config={
            "municipio": st.column_config.TextColumn("Municipio"),
            "provincia": st.column_config.TextColumn("Provincia"),
            "ccaa": st.column_config.TextColumn("Comunidad autónoma"),
            "dist_autopista_km": st.column_config.NumberColumn("Autopista (km)", format="%.1f"),
            "dist_subestacion_km": st.column_config.NumberColumn("Subestación (km)", format="%.1f"),
            "dist_aeropuerto_km": st.column_config.NumberColumn("Aeropuerto (km)", format="%.1f"),
            "dist_ix_km": st.column_config.NumberColumn("IX (km)", format="%.0f"),
            "puntuacion": st.column_config.NumberColumn(
                "Índice combinado (0-4)", format="%.2f",
                help="Suma de distancias normalizadas. Menor = mejor.",
            ),
        },
    )


def _limitaciones() -> None:
    """Advertencias sobre la calidad de las distancias."""
    st.caption(
        "Limitaciones: las distancias son en línea recta, no por carretera. Los puntos de "
        "intercambio de Internet (IX) están localizados por ciudad: solo hay IX en Madrid, "
        "Barcelona, Valencia y Elche. Hay 168 nudos de REE sin coordenadas, que no entran "
        "en la distancia a nudo."
    )


def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave="infra")

    base = datos.municipios()
    sel = territorio.filtrar(base)
    ccaa, provincia = territorio.seleccion()

    variable = st.selectbox(
        "Variable",
        options=list(VARIABLES),
        format_func=_etiqueta_con_unidad,
        key="infra_variable",
    )
    etiqueta, unidad, agregacion, porque = VARIABLES[variable]
    st.caption(f"Por qué importa para un CPD: {porque}"
               + ("" if variable in MAS_ES_MEJOR else " Para distancias, menos es mejor."))

    _kpis(sel)

    territorio.drill_barras(
        base, valor=variable, agregacion=agregacion,
        titulo=f"{etiqueta} por territorio",
        clave="infra", etiqueta_valor=_etiqueta_con_unidad(variable),
    )

    columna_mapa, columna_caja = st.columns(2)
    with columna_mapa:
        st.subheader("Mapa")
        _mapa(sel, variable)
    with columna_caja:
        st.subheader("Dispersión")
        if sel.empty:
            st.info("No hay municipios para esta selección.")
        else:
            _caja_o_histograma(sel, variable, ccaa, provincia)

    _accesibilidad(sel)
    _limitaciones()
