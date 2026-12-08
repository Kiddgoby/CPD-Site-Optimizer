"""Helpers de gráficos Plotly con un estilo común para todo el dashboard.

Todas las funciones devuelven un go.Figure listo para st.plotly_chart(fig,
theme="streamlit"). No llaman a Streamlit, así que son fáciles de probar.
Convención: x/y son nombres de columna; las unidades van en `eje_valor`.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Paleta fija para el estado de los centros de datos (estado_grupo).
ORDEN_ESTADO = ["operativo", "en_construccion", "planificado"]
PALETA_ESTADO = {
    "operativo": "#2E7D32",
    "en_construccion": "#F9A825",
    "planificado": "#1565C0",
}
ETIQUETA_ESTADO = {
    "operativo": "Operativo",
    "en_construccion": "En construcción",
    "planificado": "Planificado",
}

# Paleta fija para el veredicto de la fórmula de viabilidad (src/models/viabilidad.py).
ORDEN_VEREDICTO = ["viable", "viable con condiciones", "no viable"]
PALETA_VEREDICTO = {"viable": "#2E7D32", "viable con condiciones": "#E0A100", "no viable": "#C62828"}

# Centro y zoom por defecto del mapa (España peninsular y Baleares).
CENTRO_ESPANA = {"lat": 40.2, "lon": -3.7}
ZOOM_ESPANA = 4.8


def formatear_numero(valor: float, formato: str = ".0f") -> str:
    """Formatea un número con separador de miles y decimal en español (1.234,5)."""
    if valor is None or pd.isna(valor):
        return "—"
    texto = format(float(valor), "," + formato.lstrip(","))
    return texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _ajustar(fig: go.Figure, titulo: str, eje_x: str = "", eje_valor: str = "",
             leyenda: bool = False) -> go.Figure:
    """Aplica el estilo común: títulos cortos, márgenes, separadores españoles."""
    fig.update_layout(
        title={"text": titulo, "x": 0, "font": {"size": 15}},
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        separators=",.",
        showlegend=leyenda,
        legend={"title_text": "", "orientation": "h", "y": -0.2},
        height=max(fig.layout.height or 0, 360),
    )
    fig.update_xaxes(title_text=eje_x)
    fig.update_yaxes(title_text=eje_valor)
    return fig


def _colores(color: str | None) -> dict:
    """Paleta a usar según la columna de color (estado_grupo tiene paleta fija)."""
    if color == "estado_grupo":
        return {"color_discrete_map": PALETA_ESTADO}
    if color == "veredicto":
        return {"color_discrete_map": PALETA_VEREDICTO, "category_orders": {"veredicto": ORDEN_VEREDICTO}}
    return {}


def barras(df: pd.DataFrame, x: str, y: str, *, color: str | None = None,
           orientacion: str = "v", titulo: str = "", eje_x: str = "",
           eje_valor: str = "", formato: str | None = None,
           ordenar_total: bool = False) -> go.Figure:
    """Barras apiladas por `color` si se indica (`ordenar_total`: de mayor a menor).

    `x` es la categoría y `y` el valor, también con orientacion='h' (la función
    intercambia ejes internamente). eje_x y eje_valor son las etiquetas de cada eje.
    `formato` es un formato d3 (p. ej. ',.0f') para las etiquetas sobre las barras;
    solo se muestran si no hay apilado por color.
    """
    datos = df.copy()
    if color == "estado_grupo":
        datos[color] = pd.Categorical(datos[color], categories=ORDEN_ESTADO, ordered=True)
        datos = datos.sort_values(color)
    if orientacion == "h":
        fig = px.bar(datos, x=y, y=x, color=color, orientation="h",
                     barmode="stack", **_colores(color))
    else:
        fig = px.bar(datos, x=x, y=y, color=color, barmode="stack", **_colores(color))
    if color is None:
        fig.update_traces(marker_color="#3D6FB6")
        if formato:
            eje = "x" if orientacion == "h" else "y"
            fig.update_traces(texttemplate="%{" + eje + ":" + formato + "}",
                              textposition="outside", cliponaxis=False)
    fig.update_layout(bargap=0.25)
    if ordenar_total:
        # De mayor a menor por el total de la barra (también cuando va apilada)
        eje = fig.update_yaxes if orientacion == "h" else fig.update_xaxes
        eje(categoryorder="total descending")
    if orientacion == "h":
        fig.update_yaxes(autorange="reversed")
        _ajustar(fig, titulo, eje_x=eje_x, eje_valor=eje_valor, leyenda=color is not None)
        fig.update_xaxes(title_text=eje_valor)
        fig.update_yaxes(title_text=eje_x)
    else:
        fig.update_xaxes(tickangle=-30)
        _ajustar(fig, titulo, eje_x=eje_x, eje_valor=eje_valor, leyenda=color is not None)
    return fig


def lineas(df: pd.DataFrame, x: str, y: str, *, color: str | None = None,
           titulo: str = "", eje_x: str = "", eje_valor: str = "") -> go.Figure:
    """Líneas temporales o continuas, una por valor de color."""
    fig = px.line(df, x=x, y=y, color=color, markers=True)
    return _ajustar(fig, titulo, eje_x, eje_valor, leyenda=color is not None)


def caja(df: pd.DataFrame, x: str, y: str, *, titulo: str = "",
         eje_x: str = "", eje_valor: str = "") -> go.Figure:
    """Diagrama de cajas de y por categoría x."""
    fig = px.box(df, x=x, y=y, points=False)
    fig.update_traces(marker_color="#3D6FB6")
    return _ajustar(fig, titulo, eje_x, eje_valor)


def dispersion(df: pd.DataFrame, x: str, y: str, *, color: str | None = None,
               hover: list[str] | None = None, titulo: str = "",
               eje_x: str = "", eje_valor: str = "") -> go.Figure:
    """Diagrama de puntos x frente a y."""
    fig = px.scatter(df, x=x, y=y, color=color, hover_data=hover or [],
                     opacity=0.7, **_colores(color))
    return _ajustar(fig, titulo, eje_x, eje_valor, leyenda=color is not None)


def vista_mapa(df: pd.DataFrame, lat: str = "lat", lon: str = "lon") -> tuple[dict, float]:
    """Centro y zoom que encuadran los puntos; España si no hay ninguno."""
    puntos = df[[lat, lon]].dropna()
    if puntos.empty:
        return dict(CENTRO_ESPANA), ZOOM_ESPANA
    centro = {"lat": float(puntos[lat].mean()), "lon": float(puntos[lon].mean())}
    extension = max(puntos[lat].max() - puntos[lat].min(),
                    puntos[lon].max() - puntos[lon].min())
    if extension < 0.3:
        zoom = 9.0
    elif extension < 1.5:
        zoom = 7.0
    elif extension < 5:
        zoom = 5.5
    else:
        zoom = ZOOM_ESPANA
    return centro, zoom


def mapa_puntos(df: pd.DataFrame, lat: str = "lat", lon: str = "lon", *,
                color: str | None = None, tamano: str | None = None,
                hover: list[str] | None = None) -> go.Figure:
    """Mapa de puntos (MapLibre) centrado en los datos; España si no hay ninguno."""
    datos = df.dropna(subset=[lat, lon])
    centro, zoom = vista_mapa(datos, lat, lon)
    fig = px.scatter_map(datos, lat=lat, lon=lon, color=color, size=tamano,
                         hover_name=hover[0] if hover else None,
                         hover_data=hover[1:] if hover else None,
                         zoom=zoom, center=centro, height=460,
                         **_colores(color))
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0},
                      showlegend=color is not None,
                      legend={"title_text": "", "orientation": "h", "y": -0.05})
    return fig
