"""Pestaña «Ranking»: los mejores municipios según la tabla de resultados común.

Solo lee data/gold/resultados_municipio.parquet (src/resultados/contrato.py).
Si mañana el índice lo calcula otro modelo, esta pestaña no cambia.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import barras, formatear_numero
from src.resultados.contrato import CRITERIOS

NOMBRES_FUENTE = {"clasificador_viabilidad": "clasificador de viabilidad (docs/07_modelo_viabilidad.md)"}


def tabla_ranking(sel: pd.DataFrame, n: int) -> pd.DataFrame:
    """Los n primeros de la selección con columnas legibles (lógica pura, se prueba sin Streamlit)."""
    top = sel.sort_values("puesto").head(n)
    out = top[["puesto", "municipio", "provincia", "indice", *[f"nota_{c}" for c in CRITERIOS]]].copy()
    out["fortaleza"] = top["fortaleza"].map(CRITERIOS)
    out["debilidad"] = top["debilidad"].map(CRITERIOS)
    return out.rename(columns={
        "puesto": "Puesto en España", "municipio": "Municipio", "provincia": "Provincia",
        "indice": "Índice", "fortaleza": "Mejor criterio", "debilidad": "Peor criterio",
        **{f"nota_{c}": nombre for c, nombre in CRITERIOS.items()},
    })


def medias_criterio(sel: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Nota media por criterio de la selección y de España, en formato largo."""
    filas = []
    for zona, df in (("Selección", sel), ("España", todos)):
        filas += [{"criterio": n, "zona": zona, "nota": df[f"nota_{c}"].mean()} for c, n in CRITERIOS.items()]
    return pd.DataFrame(filas)


def render() -> None:
    res = datos.resultados()
    territorio.migas("migas_ranking")
    sel = territorio.filtrar(res)
    if sel.empty:
        st.info("No hay municipios en la selección.")
        return

    fuentes = ", ".join(NOMBRES_FUENTE.get(f, f) for f in sel["fuente"].unique())
    st.caption(f"Índice calculado por el {fuentes}. Las notas por criterio son percentiles (0-100) "
               "de los datos públicos de cada municipio: ver docs/17_tabla_resultados.md.")

    mejor = sel.sort_values("puesto").iloc[0]
    columnas = st.columns(3)
    columnas[0].metric("Municipios en la selección", formatear_numero(len(sel), ",.0f"))
    columnas[1].metric("Mejor municipio", mejor["municipio"], help=f"Puesto {int(mejor['puesto'])} de España")
    columnas[2].metric("Índice medio", formatear_numero(sel["indice"].mean(), ".1f"))

    n = st.slider("Municipios a mostrar", 5, 50, 15, key="ranking_n")
    st.dataframe(
        tabla_ranking(sel, n), hide_index=True, width="stretch",
        column_config={
            "Índice": st.column_config.ProgressColumn("Índice", min_value=0, max_value=100, format="%.1f"),
            **{nombre: st.column_config.NumberColumn(nombre, format="%.0f") for nombre in CRITERIOS.values()},
        },
    )

    st.subheader("Notas por criterio: selección frente a España")
    fig = barras(medias_criterio(sel, res), x="criterio", y="nota", color="zona", orientacion="h",
                 eje_valor="Nota media (0-100)")
    fig.update_layout(barmode="group")  # una barra al lado de otra, no apiladas
    fig.update_xaxes(range=[0, 100])    # escala completa: 50 es la media de España, no el máximo
    st.plotly_chart(fig, width="stretch", key="ranking_criterios")
