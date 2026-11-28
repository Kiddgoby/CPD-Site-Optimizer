"""Dashboard de datos del CPD-Site-Optimizer.

Lee solo del Data Warehouse (capa gold, DuckDB). No modifica datos.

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

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src.dashboard.datos import (  # noqa: E402
    WarehouseNoDisponible,
    cargar_cpd,
    cargar_municipios,
    cargar_tabla,
    listar_tablas,
)
from src.dashboard.graficos import (  # noqa: E402
    cajas_por_ccaa,
    correlaciones,
    etiqueta_cpd,
    media_por_ccaa,
    mejores_municipios,
    puntos_mapa_calor,
    reparto_estados,
)

# Nombres en español para las variables más usadas. El resto se muestra con su nombre de columna.
ETIQUETAS = {
    "dist_nudo_ree_km": "Distancia al nudo de REE (km)",
    "mw_libres_max_50km": "MW libres en 50 km",
    "poblacion": "Población",
    "renta_neta_persona": "Renta neta por persona (€)",
    "tasa_paro_aprox_pct": "Tasa de paro aproximada (%)",
    "dist_universidades_km": "Distancia a universidades (km)",
    "dist_autopista_km": "Distancia a autopista (km)",
    "dist_aeropuerto_km": "Distancia a aeropuerto (km)",
    "n_industrial_10km": "Suelo industrial en 10 km (nº)",
    "altitud_m": "Altitud (m)",
    "pct_inundable_t500": "Zona inundable a 500 años (%)",
    "n_sismos_50km": "Sismos en 50 km (nº)",
    "valor_tasado_eur_m2": "Valor tasado (€/m²)",
    "indice_aridez": "Índice de aridez",
}

# Columnas que no tiene sentido representar como variable.
COLUMNAS_NO_VARIABLE = {"ine", "lat", "lon"}

# Tipos de gráfico que ofrece la pestaña Gráficos.
TIPOS_GRAFICO = [
    "Dispersión",
    "Barras por comunidad",
    "Cajas por comunidad",
    "Histograma",
    "Ranking de municipios",
    "Mapa de calor de correlaciones",
    "Donut de estados de CPD",
]

# Columnas que se muestran por defecto en la tabla de municipios filtrados.
COLUMNAS_TABLA = [
    "municipio", "provincia", "ccaa", "poblacion", "tiene_cpd_operativo",
    "n_cpd_operativos", "mw_cpd_operativos", *ETIQUETAS.keys(),
]


def formatea(valor: float, decimales: int = 0) -> str:
    """Número con separador de miles con punto, como en España."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def dibuja_distribucion(serie: pd.Series, etiqueta: str) -> None:
    """Histograma para números y recuento de valores para texto y booleanos."""
    serie = serie.dropna()
    if serie.empty:
        st.info("No hay valores que mostrar.", title="Sin datos")
    elif pd.api.types.is_bool_dtype(serie) or not pd.api.types.is_numeric_dtype(serie):
        recuento = serie.astype(str).value_counts().head(20)
        st.bar_chart(
            recuento.rename("registros"),
            horizontal=True,
            alt=f"Valores más frecuentes de {etiqueta}.",
        )
    elif serie.nunique() < 2:
        st.info("La columna tiene un único valor.", title="Sin distribución")
    else:
        cortes = pd.cut(serie, bins=20).value_counts().sort_index()
        histograma = pd.DataFrame(
            {
                "rango": [f"{intervalo.left:,.1f}".replace(",", ".") for intervalo in cortes.index],
                "registros": cortes.values,
            }
        )
        st.bar_chart(
            histograma,
            x="rango",
            y="registros",
            alt=f"Histograma de {etiqueta}.",
        )


st.set_page_config(page_title="CPD-Site-Optimizer", layout="wide")

st.title("CPD-Site-Optimizer")
st.caption(
    "Datos por municipio para estudiar dónde instalar un centro de datos. "
    "Lectura del Data Warehouse (capa gold)."
)

try:
    municipios = cargar_municipios()
    cpd = cargar_cpd()
except WarehouseNoDisponible as error:
    st.error(str(error), title="Falta el Data Warehouse")
    st.stop()

with st.sidebar:
    st.header("Filtros")
    todas_ccaa = sorted(municipios["ccaa"].dropna().unique())
    ccaa_elegidas = st.multiselect("Comunidad autónoma", todas_ccaa, default=todas_ccaa)
    solo_con_cpd = st.toggle("Solo municipios con CPD operativo")

filtrado = municipios[municipios["ccaa"].isin(ccaa_elegidas)]
if solo_con_cpd:
    filtrado = filtrado[filtrado["tiene_cpd_operativo"]]
cpd_filtrado = cpd[cpd["ine"].isin(filtrado["ine"])]

if filtrado.empty:
    st.warning("Ningún municipio cumple los filtros.", title="Sin resultados")
    st.stop()

with st.container(horizontal=True):
    st.metric("Municipios", formatea(len(filtrado)), border=True)
    st.metric("Con CPD operativo", formatea(int(filtrado["tiene_cpd_operativo"].sum())), border=True)
    st.metric("MW operativos", formatea(filtrado["mw_cpd_operativos"].sum()), border=True)
    st.metric("Población total", formatea(filtrado["poblacion"].sum()), border=True)

tab_mapa, tab_variables, tab_graficos, tab_tabla, tab_explorar = st.tabs(
    ["Mapa", "Variables", "Gráficos", "Tabla", "Explorar datos"]
)

with tab_mapa:
    col_mapa, col_barras = st.columns([3, 2])
    with col_mapa:
        with st.container(border=True):
            st.subheader("Centros de datos")
            st.map(
                cpd_filtrado,
                latitude="lat",
                longitude="lon",
                alt="Mapa de España con la ubicación de los centros de datos de los filtros.",
            )
    with col_barras:
        with st.container(border=True):
            st.subheader("Municipios con CPD por comunidad")
            por_ccaa = (
                filtrado.groupby("ccaa")["tiene_cpd_operativo"].sum().sort_values(ascending=False)
            )
            st.bar_chart(
                por_ccaa.rename("municipios_con_cpd"),
                horizontal=True,
                alt="Barras con el número de municipios con CPD operativo por comunidad.",
            )
    with st.container(border=True):
        st.subheader("Centros de datos por estado")
        por_estado = cpd_filtrado["estado"].value_counts().rename_axis("estado").reset_index(name="centros")
        st.dataframe(por_estado, hide_index=True, alt="Número de centros de datos por estado.")

with tab_variables:
    # Todas las columnas numéricas de la vista de municipios, no solo unas pocas.
    variables = [
        columna for columna in municipios.select_dtypes("number").columns
        if columna not in COLUMNAS_NO_VARIABLE
    ]
    defecto = variables.index("dist_nudo_ree_km") if "dist_nudo_ree_km" in variables else 0
    variable = st.selectbox(
        "Variable",
        options=variables,
        index=defecto,
        format_func=lambda columna: ETIQUETAS.get(columna, columna),
    )
    col_hist, col_medianas = st.columns(2)
    with col_hist:
        with st.container(border=True):
            st.subheader("Distribución")
            dibuja_distribucion(filtrado[variable], ETIQUETAS.get(variable, variable))
    with col_medianas:
        with st.container(border=True):
            st.subheader("Mediana con y sin CPD")
            medianas = (
                filtrado.groupby("tiene_cpd_operativo")[variable]
                .median()
                .rename(index={True: "Con CPD operativo", False: "Sin CPD operativo"})
                .rename("mediana")
                .reset_index()
                .rename(columns={"tiene_cpd_operativo": "grupo"})
            )
            st.dataframe(medianas, hide_index=True, alt=f"Mediana de {variable} por grupo.")
            st.caption(
                "La etiqueta marca dónde hay CPD hoy, no dónde es viable. "
                "Las correlaciones individuales son débiles (ver docs/03_analisis_exploratorio.md)."
            )

with tab_tabla:
    columnas = st.multiselect(
        "Columnas",
        options=COLUMNAS_TABLA,
        default=["municipio", "ccaa", "tiene_cpd_operativo", "poblacion", "dist_nudo_ree_km"],
        format_func=lambda columna: ETIQUETAS.get(columna, columna),
    )
    if columnas:
        tabla = filtrado[columnas].sort_values(by=columnas[0])
        st.dataframe(tabla, hide_index=True, alt="Tabla de municipios filtrados con las columnas elegidas.")
        st.download_button(
            "Descargar CSV",
            data=tabla.to_csv(index=False).encode("utf-8"),
            file_name="municipios_filtrados.csv",
            mime="text/csv",
        )
    else:
        st.info("Elige al menos una columna.", title="Sin columnas")

with tab_graficos:
    st.caption(
        "Usa los filtros de la barra lateral, salvo el donut de estados, que cuenta todos los centros."
    )
    variables_graficos = [
        columna for columna in municipios.select_dtypes("number").columns
        if columna not in COLUMNAS_NO_VARIABLE
    ]

    def selector_variable(etiqueta: str, clave: str, defecto: str) -> str:
        """Selector de variable numérica con un valor por defecto que existe."""
        posicion = variables_graficos.index(defecto) if defecto in variables_graficos else 0
        return st.selectbox(
            etiqueta,
            options=variables_graficos,
            index=posicion,
            format_func=lambda columna: ETIQUETAS.get(columna, columna),
            key=clave,
        )

    tipo = st.selectbox("Tipo de gráfico", options=TIPOS_GRAFICO)
    with st.container(border=True):
        st.subheader(tipo)

        if tipo == "Dispersión":
            eje_x = selector_variable("Eje X", "disp_x", "poblacion")
            eje_y = selector_variable("Eje Y", "disp_y", "dist_nudo_ree_km")
            if eje_x == eje_y:
                st.info("Elige dos variables distintas.", title="Variables repetidas")
            else:
                puntos = (
                    filtrado[[eje_x, eje_y, "tiene_cpd_operativo"]]
                    .dropna()
                    .assign(grupo=lambda datos: etiqueta_cpd(datos["tiene_cpd_operativo"]))
                )
                st.scatter_chart(
                    puntos,
                    x=eje_x,
                    y=eje_y,
                    color="grupo",
                    x_label=ETIQUETAS.get(eje_x, eje_x),
                    y_label=ETIQUETAS.get(eje_y, eje_y),
                    alt=(
                        f"Dispersión de {ETIQUETAS.get(eje_y, eje_y)} frente a "
                        f"{ETIQUETAS.get(eje_x, eje_x)}, coloreada por CPD operativo."
                    ),
                )

        elif tipo == "Barras por comunidad":
            variable = selector_variable("Variable", "barras_var", "renta_neta_persona")
            st.bar_chart(
                media_por_ccaa(filtrado, variable),
                x="ccaa",
                y=variable,
                horizontal=True,
                alt=f"Media de {ETIQUETAS.get(variable, variable)} por comunidad.",
            )

        elif tipo == "Cajas por comunidad":
            variable = selector_variable("Variable", "cajas_var", "renta_neta_persona")
            categorias, cajas = cajas_por_ccaa(filtrado, variable)
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "grid": {"left": 70, "right": 20, "top": 20, "bottom": 90},
                    "xAxis": {"type": "category", "data": categorias, "axisLabel": {"rotate": 45}},
                    "yAxis": {"type": "value", "name": ETIQUETAS.get(variable, variable)},
                    "series": [{"type": "boxplot", "data": cajas}],
                },
                height=480,
                alt=f"Cajas con la distribución de {ETIQUETAS.get(variable, variable)} por comunidad.",
            )

        elif tipo == "Histograma":
            variable = selector_variable("Variable", "hist_var", "poblacion")
            dibuja_distribucion(filtrado[variable], ETIQUETAS.get(variable, variable))

        elif tipo == "Ranking de municipios":
            variable = selector_variable("Variable", "ranking_var", "poblacion")
            st.bar_chart(
                mejores_municipios(filtrado, variable),
                horizontal=True,
                alt=f"Los 15 municipios con mayor {ETIQUETAS.get(variable, variable)}.",
            )

        elif tipo == "Mapa de calor de correlaciones":
            columnas_calor = st.multiselect(
                "Variables",
                options=variables_graficos,
                default=variables_graficos[:6],
                format_func=lambda columna: ETIQUETAS.get(columna, columna),
                key="calor_vars",
            )
            if len(columnas_calor) < 2:
                st.info("Elige al menos dos variables.", title="Faltan variables")
            else:
                nombres, puntos = puntos_mapa_calor(correlaciones(filtrado, columnas_calor))
                nombres = [ETIQUETAS.get(nombre, nombre) for nombre in nombres]
                st.echarts_chart(
                    {
                        "tooltip": {"position": "top"},
                        "grid": {"top": 10, "left": 220, "right": 30, "bottom": 170},
                        "xAxis": {"type": "category", "data": nombres, "axisLabel": {"rotate": 45}},
                        "yAxis": {"type": "category", "data": nombres},
                        "visualMap": {
                            "min": -1,
                            "max": 1,
                            "calculable": True,
                            "orient": "horizontal",
                            "left": "center",
                            "bottom": 0,
                        },
                        "series": [{"type": "heatmap", "data": puntos, "label": {"show": True}}],
                    },
                    height=640,
                    alt="Mapa de calor de correlaciones de Spearman entre las variables elegidas.",
                )

        elif tipo == "Donut de estados de CPD":
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "legend": {"bottom": 0},
                    "series": [
                        {
                            "type": "pie",
                            "radius": ["45%", "70%"],
                            "data": reparto_estados(cpd),
                        }
                    ],
                },
                height=460,
                alt="Donut con el número de centros de datos por estado.",
            )

with tab_explorar:
    st.caption(
        "Cualquier tabla del Data Warehouse, completa. Esta pestaña no usa los filtros de la barra lateral."
    )
    nombre_tabla = st.selectbox("Tabla", options=listar_tablas())
    datos_tabla = cargar_tabla(nombre_tabla)
    st.caption(f"{formatea(len(datos_tabla))} filas · {len(datos_tabla.columns)} columnas")

    todas_las_columnas = datos_tabla.columns.tolist()
    columnas_elegidas = st.multiselect(
        "Columnas a mostrar",
        options=todas_las_columnas,
        default=todas_las_columnas[:10],
    )
    if columnas_elegidas:
        st.dataframe(
            datos_tabla[columnas_elegidas],
            hide_index=True,
            alt=f"Tabla {nombre_tabla} con las columnas elegidas.",
        )
        st.download_button(
            "Descargar CSV",
            data=datos_tabla[columnas_elegidas].to_csv(index=False).encode("utf-8"),
            file_name=f"{nombre_tabla}.csv",
            mime="text/csv",
        )
    else:
        st.info("Elige al menos una columna.", title="Sin columnas")

    columna = st.selectbox("Columna a visualizar", options=todas_las_columnas)
    with st.container(border=True):
        st.subheader(f"Distribución de {columna}")
        dibuja_distribucion(datos_tabla[columna], columna)
