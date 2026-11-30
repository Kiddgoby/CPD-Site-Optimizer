"""Pestaña «Clima y riesgos»: temperatura, humedad, sismicidad, inundación y espacios protegidos.

Todo sale de la capa gold (municipios). Las funciones de la sección "lógica pura"
no llaman a Streamlit y se prueban en tests/test_vistas_clima_poblacion.py.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import caja, formatear_numero, mapa_puntos

CLAVE = "clima"

# columna -> (etiqueta, unidad, agregación del drill, por qué importa para un CPD)
VARIABLES = {
    "temp_media_anual_c": (
        "Temperatura media anual", "°C", "median",
        "Cuanto más calor exterior, más energía hace falta para refrigerar los equipos.",
    ),
    "temp_max_anual_c": (
        "Temperatura máxima anual", "°C", "median",
        "Las máximas dimensionan la capacidad de refrigeración en los peores momentos.",
    ),
    "dias_tmax_mayor_30": (
        "Días de calor extremo (máx. > 30 °C)", "días/año", "median",
        "Con estos días el enfriamiento depende de máquinas y no del aire exterior.",
    ),
    "dias_tmedia_menor_18": (
        "Días con media inferior a 18 °C", "días/año", "median",
        "Son los días aprovechables para el free-cooling, que ahorra electricidad.",
    ),
    "humedad_media_pct": (
        "Humedad relativa media", "%", "median",
        "La humedad alta favorece la corrosión y obliga a deshumidificar.",
    ),
    "viento_medio_kmh": (
        "Viento medio", "km/h", "median",
        "Afecta a la eficiencia de los enfriadores exteriores y a las cubiertas.",
    ),
    "precipitacion_anual_mm": (
        "Precipitación anual", "mm", "median",
        "Indica la humedad del entorno y el riesgo de filtraciones en cubiertas.",
    ),
    "indice_aridez": (
        "Índice de aridez", "", "median",
        "Valores bajos indican escasez de agua; importa si el enfriamiento usa agua.",
    ),
    "n_sismos_50km": (
        "Sismos a menos de 50 km (M≥3)", "nº", "median",
        "Mide la actividad sísmica observada cerca, que condiciona el diseño antisísmico.",
    ),
    "mag_max_50km": (
        "Magnitud máxima a menos de 50 km", "M", "median",
        "El terremoto más fuerte de la zona fija la exigencia sísmica de la obra.",
    ),
    "pct_inundable_t500": (
        "Superficie inundable (periodo de 500 años)", "%", "median",
        "Una zona inundable encarece la obra y puede dejar fuera de servicio el centro.",
    ),
    "dist_espacio_protegido_km": (
        "Distancia a un espacio protegido", "km", "median",
        "La cercanía a espacios protegidos puede exigir evaluaciones ambientales adicionales.",
    ),
}

# Variables que se muestran sin decimales.
_ENTEROS = {"dias_tmax_mayor_30", "dias_tmedia_menor_18", "n_sismos_50km"}

LIMITACIONES = (
    "Limitaciones: el clima es solo de 2025 (rejilla de Open-Meteo de unos 50 km). "
    "La sismicidad es la observada (EMSC, M≥3), no la norma NCSE-02. "
    "Un 0 % de superficie inundable significa «sin cartografiar», no «sin riesgo»."
)


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def etiqueta_completa(columna: str) -> str:
    """Nombre de la variable con su unidad, p. ej. 'Temperatura media anual (°C)'."""
    etiqueta, unidad, _, _ = VARIABLES[columna]
    return f"{etiqueta} ({unidad})" if unidad else etiqueta


def formato_d3(columna: str) -> str:
    """Formato d3 con separador de miles para las barras del drill."""
    return ",.0f" if columna in _ENTEROS else ",.1f"


def preparar_caja(df: pd.DataFrame, columna: str, nivel: str) -> pd.DataFrame:
    """Valores de `columna` agrupados por CCAA o provincia, para el diagrama de caja.

    Devuelve columnas territorio y valor, ordenadas de mayor a menor mediana.
    nivel: 'ccaa' o 'provincia'. Las filas sin dato se descartan.
    """
    if nivel not in ("ccaa", "provincia"):
        raise ValueError(f"El diagrama de caja no admite el nivel {nivel!r}")
    base = df[[nivel, columna]].dropna().rename(columns={nivel: "territorio", columna: "valor"})
    base["valor"] = base["valor"].astype(float)
    orden = base.groupby("territorio")["valor"].median().sort_values(ascending=False).index
    posicion = {nombre: i for i, nombre in enumerate(orden)}
    base = base.assign(_orden=base["territorio"].map(posicion))
    return base.sort_values("_orden")[["territorio", "valor"]].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Componentes de la vista
# ---------------------------------------------------------------------------

def _texto(valor: float, columna: str) -> str:
    """Valor con formato español y su unidad."""
    _, unidad, _, _ = VARIABLES[columna]
    decimales = ".0f" if columna in _ENTEROS else ".1f"
    texto = formatear_numero(valor, decimales)
    return f"{texto} {unidad}" if unidad else texto


def _kpis(sel: pd.DataFrame, columna: str) -> None:
    """Tres métricas de la selección: municipios, mediana y rango."""
    valores = sel[columna].dropna().astype(float)
    columnas = st.columns(3)
    columnas[0].metric(
        "Municipios", formatear_numero(len(sel), ".0f"),
        help=f"{len(valores)} con dato de esta variable.",
    )
    if valores.empty:
        columnas[1].metric("Mediana de la selección", "Sin dato")
        columnas[2].metric("Mínimo – máximo", "Sin dato")
        return
    columnas[1].metric("Mediana de la selección", _texto(valores.median(), columna))
    columnas[2].metric(
        "Mínimo – máximo",
        f"{_texto(valores.min(), columna)} – {_texto(valores.max(), columna)}",
    )


def _histograma(df: pd.DataFrame, columna: str, titulo: str) -> object:
    """Histograma de los municipios de la selección (cuando ya se baja a provincia)."""
    fig = px.histogram(df.dropna(subset=[columna]), x=columna, nbins=30)
    fig.update_traces(marker_color="#3D6FB6")
    fig.update_layout(
        title={"text": titulo, "x": 0, "font": {"size": 15}},
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        separators=",.", height=360, bargap=0.1,
    )
    fig.update_xaxes(title_text=etiqueta_completa(columna))
    fig.update_yaxes(title_text="Municipios")
    return fig


def _distribucion(municipios: pd.DataFrame, columna: str) -> None:
    """Diagrama de caja por CCAA, por provincia o histograma según la selección."""
    st.subheader("Dispersión")
    ccaa, provincia = territorio.seleccion()
    nivel = territorio.nivel_drill(ccaa, provincia)
    base = territorio.filtrar(municipios)
    etiqueta = etiqueta_completa(columna)

    if nivel == "municipio":
        titulo = f"Municipios de {provincia} por {VARIABLES[columna][0].lower()}"
        if base[columna].dropna().empty:
            st.info("No hay datos para esta selección.")
            return
        fig = _histograma(base, columna, titulo)
        pie = "Cada barra cuenta los municipios de un rango del valor."
    else:
        datos_caja = preparar_caja(base, columna, "ccaa" if nivel == "ccaa" else "provincia")
        if datos_caja.empty:
            st.info("No hay datos para esta selección.")
            return
        eje = "Comunidad autónoma" if nivel == "ccaa" else "Provincia"
        titulo = f"{eje}es por {VARIABLES[columna][0].lower()}"
        fig = caja(datos_caja, x="territorio", y="valor", titulo=titulo,
                   eje_x=eje, eje_valor=etiqueta)
        pie = ("Cada caja muestra la mediana y el 50 % central de los municipios; "
               "los puntos alejados son municipios atípicos.")
    st.plotly_chart(fig, width="stretch", key="clima_distribucion")
    st.caption(pie)


def _mapa(sel: pd.DataFrame, columna: str) -> None:
    """Mapa de los municipios de la selección coloreados por la variable."""
    st.subheader("Mapa")
    etiqueta = etiqueta_completa(columna)
    puntos = sel.dropna(subset=[columna, "lat", "lon"])
    if puntos.empty:
        st.info("Ningún municipio de la selección tiene dato de esta variable.")
        return
    mapa_df = pd.DataFrame({
        "municipio": puntos["municipio"].astype(str).to_numpy(),
        "provincia": puntos["provincia"].astype(str).to_numpy(),
        "lat": puntos["lat"].to_numpy(),
        "lon": puntos["lon"].to_numpy(),
        etiqueta: puntos[columna].astype(float).round(1).to_numpy(),
    })
    fig = mapa_puntos(mapa_df, color=etiqueta, hover=["municipio", "provincia"])
    st.plotly_chart(fig, width="stretch", key="clima_mapa")
    sin_dato = len(sel) - len(puntos)
    st.caption(f"{len(puntos)} municipios dibujados"
               + (f"; {sin_dato} sin dato no se dibujan." if sin_dato else "."))


def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave=CLAVE)
    municipios = datos.municipios()

    columna = st.selectbox(
        "Variable", options=list(VARIABLES), format_func=etiqueta_completa,
        key="clima_variable",
    )
    _, _, agregacion, por_que = VARIABLES[columna]
    st.caption(f"Por qué importa: {por_que}")

    sel = territorio.filtrar(municipios)
    _kpis(sel, columna)

    territorio.drill_barras(
        municipios, valor=columna, agregacion=agregacion,
        titulo=f"Mediana de {VARIABLES[columna][0].lower()} por territorio",
        clave=f"{CLAVE}_{columna}", etiqueta_valor=etiqueta_completa(columna),
        formato=formato_d3(columna),
    )

    columna_distribucion, columna_mapa = st.columns(2)
    with columna_distribucion:
        _distribucion(municipios, columna)
    with columna_mapa:
        _mapa(sel, columna)

    st.caption(LIMITACIONES)
