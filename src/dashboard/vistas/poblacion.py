"""Pestaña «Población y economía»: habitantes, crecimiento, renta, paro, vivienda y universidades.

Usa la capa gold: municipios (variables por municipio) y la serie de población 2015-2025.
Las funciones de la sección "lógica pura" no llaman a Streamlit y se prueban en
tests/test_vistas_clima_poblacion.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import dispersion, formatear_numero, lineas, mapa_puntos

CLAVE = "pob"

# columna -> (etiqueta, unidad, agregación del drill, por qué importa para un CPD)
VARIABLES = {
    "poblacion": (
        "Habitantes", "", "sum",
        "Una zona grande tiene más clientes potenciales y más mano de obra para operar el centro.",
    ),
    "crecimiento_poblacion_pct": (
        "Crecimiento de población 2015-2025", "%", "median",
        "Una población creciente sugiere demanda futura; una que cae, riesgo de estancamiento.",
    ),
    "renta_neta_persona": (
        "Renta neta por persona", "€", "median",
        "Mayor renta suele ir ligada a empleo cualificado y a una demanda digital sólida.",
    ),
    "tasa_paro_aprox_pct": (
        "Paro aproximado", "%", "median",
        "Un paro bajo indica un mercado laboral estable y con talento disponible.",
    ),
    "valor_tasado_eur_m2": (
        "Valor tasado de la vivienda", "€/m²", "median",
        "El precio del suelo y de los inmuebles pesa en la inversión inicial del centro.",
    ),
    "n_universidades_30km": (
        "Universidades a menos de 30 km", "nº", "median",
        "Las universidades cercanas son una fuente de ingenieros y técnicos especializados.",
    ),
}

# Variables que se muestran sin decimales.
_ENTEROS = {"poblacion", "valor_tasado_eur_m2", "renta_neta_persona", "n_universidades_30km"}

# Nº de municipios que se dibujan en la serie al bajar hasta el nivel municipal.
MUNICIPIOS_SERIE = 8
# Nº de CCAA que se dibujan en la serie a nivel España.
CCAA_SERIE = 5

LIMITACIONES = (
    "Limitaciones: la renta es de 2024 (INE, Atlas de distribución de renta de los hogares) "
    "y falta en el 1 % de los municipios (la renta mediana por unidad de consumo, que no "
    "se usa aquí, falta en el 17,5 %). El paro aproximado es parados medios entre población "
    "total, no la tasa oficial de la EPA."
)


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def etiqueta_completa(columna: str) -> str:
    """Nombre de la variable con su unidad, p. ej. 'Renta neta por persona (2024) (€)'."""
    etiqueta, unidad, _, _ = VARIABLES[columna]
    return f"{etiqueta} ({unidad})" if unidad else etiqueta


def formato_d3(columna: str) -> str:
    """Formato d3 con separador de miles para las barras del drill."""
    return ",.0f" if columna in _ENTEROS else ",.1f"


def preparar_serie(serie: pd.DataFrame, ccaa: str | None, provincia: str | None) -> pd.DataFrame:
    """Serie de población por año para la selección, lista para graficar.

    Nivel España: las CCAA_SERIE comunidades más pobladas en el último año.
    Nivel CCAA: una línea por provincia.
    Nivel provincia: los MUNICIPIOS_SERIE municipios más poblados en el último año.
    Devuelve columnas anio, etiqueta y poblacion (una fila por etiqueta y año).
    """
    nivel = territorio.nivel_drill(ccaa, provincia)
    base = territorio.filtrar_df(serie, ccaa, provincia).copy()
    base["poblacion"] = base["poblacion"].astype(float)
    if nivel == "ccaa":
        base["etiqueta"] = base["ccaa"]
    elif nivel == "provincia":
        base["etiqueta"] = base["provincia"]
    else:
        base["etiqueta"] = base["municipio"]

    if nivel != "provincia":
        limite = CCAA_SERIE if nivel == "ccaa" else MUNICIPIOS_SERIE
        ultimo = base.loc[base["anio"] == base["anio"].max()]
        mas_pobladas = ultimo.groupby("etiqueta")["poblacion"].sum().nlargest(limite).index
        base = base[base["etiqueta"].isin(mas_pobladas)]

    salida = base.groupby(["anio", "etiqueta"], as_index=False)["poblacion"].sum()
    return salida.sort_values(["etiqueta", "anio"]).reset_index(drop=True)


def preparar_dispersion(sel: pd.DataFrame) -> pd.DataFrame:
    """Municipios con renta y paro informados, con su población para el tamaño del punto."""
    base = sel.dropna(subset=["renta_neta_persona", "tasa_paro_aprox_pct"]).copy()
    base["renta_neta_persona"] = base["renta_neta_persona"].astype(float)
    base["tasa_paro_aprox_pct"] = base["tasa_paro_aprox_pct"].astype(float)
    base["poblacion"] = base["poblacion"].astype(float).fillna(0.0)
    return base.reset_index(drop=True)


def tamanos_puntos(poblacion: pd.Series) -> np.ndarray:
    """Diámetro de cada punto (4 a 30 px) proporcional a la raíz de la población."""
    maximo = poblacion.max() if len(poblacion) and poblacion.max() > 0 else 1.0
    return 4 + 26 * np.sqrt(poblacion.clip(lower=0) / maximo).to_numpy()


# ---------------------------------------------------------------------------
# Componentes de la vista
# ---------------------------------------------------------------------------

def _texto(valor: float, columna: str) -> str:
    """Valor con formato español y su unidad."""
    _, unidad, _, _ = VARIABLES[columna]
    texto = formatear_numero(valor, ".0f" if columna in _ENTEROS else ".1f")
    return f"{texto} {unidad}" if unidad else texto


def _kpis(sel: pd.DataFrame, columna: str, agregacion: str) -> None:
    """Tres métricas de la selección: municipios, total o mediana, y rango."""
    valores = sel[columna].dropna().astype(float)
    columnas = st.columns(3)
    columnas[0].metric(
        "Municipios", formatear_numero(len(sel), ".0f"),
        help=f"{len(valores)} con dato de esta variable.",
    )
    if valores.empty:
        columnas[1].metric("Dato de la selección", "Sin dato")
        columnas[2].metric("Mínimo – máximo", "Sin dato")
        return
    if agregacion == "sum":
        columnas[1].metric("Total de la selección", _texto(valores.sum(), columna))
    else:
        columnas[1].metric("Mediana de la selección", _texto(valores.median(), columna))
    columnas[2].metric(
        "Mínimo – máximo",
        f"{_texto(valores.min(), columna)} – {_texto(valores.max(), columna)}",
    )


def _serie(serie: pd.DataFrame) -> None:
    """Líneas de población 2015-2025 según el nivel de la selección."""
    st.subheader("Evolución de la población")
    ccaa, provincia = territorio.seleccion()
    nivel = territorio.nivel_drill(ccaa, provincia)
    datos_serie = preparar_serie(serie, ccaa, provincia)
    if datos_serie.empty:
        st.info("No hay datos de población para esta selección.")
        return

    if nivel == "ccaa":
        titulo = f"Las {CCAA_SERIE} comunidades más pobladas"
        eje_color = "Comunidad autónoma"
        pie = f"Una línea por comunidad, las {CCAA_SERIE} más pobladas en 2025."
    elif nivel == "provincia":
        titulo = f"Provincias de {ccaa}"
        eje_color = "Provincia"
        pie = "Una línea por provincia de la comunidad."
    else:
        titulo = f"Municipios más poblados de {provincia}"
        eje_color = "Municipio"
        pie = f"Los {MUNICIPIOS_SERIE} municipios más poblados de la provincia en 2025."

    fig = lineas(datos_serie, x="anio", y="poblacion", color="etiqueta",
                 titulo=titulo, eje_x="Año", eje_valor="Habitantes")
    fig.update_layout(legend_title_text=eje_color)
    st.plotly_chart(fig, width="stretch", key="pob_serie")
    st.caption(f"{pie} Serie de población anual del INE, 2015-2025.")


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
    st.plotly_chart(fig, width="stretch", key="pob_mapa")
    sin_dato = len(sel) - len(puntos)
    st.caption(f"{len(puntos)} municipios dibujados"
               + (f"; {sin_dato} sin dato no se dibujan." if sin_dato else "."))


def _dispersion(sel: pd.DataFrame) -> None:
    """Renta frente a paro por municipio: talento y estabilidad a la vez."""
    st.subheader("Renta y paro")
    base = preparar_dispersion(sel)
    if base.empty:
        st.info("Ningún municipio de la selección tiene renta y paro informados.")
        return
    fig = dispersion(
        base, x="renta_neta_persona", y="tasa_paro_aprox_pct",
        hover=["municipio", "provincia", "poblacion"],
        titulo="Renta neta por persona frente a paro aproximado",
        eje_x="Renta neta por persona (€, 2024)",
        eje_valor="Paro aproximado (%)",
    )
    fig.update_traces(marker={"size": tamanos_puntos(base["poblacion"]).tolist()})
    st.plotly_chart(fig, width="stretch", key="pob_dispersion")
    st.caption(
        "Se busca la esquina de renta alta y paro bajo: zonas con talento cualificado y "
        "mercado laboral estable. El tamaño del punto es la población del municipio."
    )


def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave=CLAVE)
    municipios = datos.municipios()

    columna = st.selectbox(
        "Variable", options=list(VARIABLES), format_func=etiqueta_completa,
        key="pob_variable",
    )
    _, _, agregacion, por_que = VARIABLES[columna]
    st.caption(f"Por qué importa: {por_que}")

    sel = territorio.filtrar(municipios)
    _kpis(sel, columna, agregacion)

    territorio.drill_barras(
        municipios, valor=columna, agregacion=agregacion,
        titulo=f"{VARIABLES[columna][0]} por territorio",
        clave=f"{CLAVE}_{columna}", etiqueta_valor=etiqueta_completa(columna),
        formato=formato_d3(columna),
    )

    columna_serie, columna_mapa = st.columns(2)
    with columna_serie:
        _serie(datos.poblacion_serie())
    with columna_mapa:
        _mapa(sel, columna)

    _dispersion(sel)
    st.caption(LIMITACIONES)
