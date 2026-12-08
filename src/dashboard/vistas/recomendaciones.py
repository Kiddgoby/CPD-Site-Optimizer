"""Vista de recomendación basada en el mismo resultado que la web."""
import json

import pandas as pd
import streamlit as st

from src.warehouse.export_resultados import SALIDA


@st.cache_data(show_spinner=False)
def cargar(ruta, modificacion):
    return json.loads(ruta.read_text(encoding="utf-8"))


def render() -> None:
    if not SALIDA.is_file():
        st.info("Publica el ranking con `python -m src.warehouse.export_resultados`.")
        return
    datos = cargar(SALIDA, SALIDA.stat().st_mtime_ns)
    filas = datos["municipios"]
    comunidades = sorted({fila["ccaa"] for fila in filas})
    ccaa = st.selectbox("Comunidad de búsqueda", [None, *comunidades],
                        format_func=lambda valor: valor or "Toda España")
    filas = [fila for fila in filas if ccaa is None or fila["ccaa"] == ccaa]
    st.caption(f"Origen del ranking: {datos['origen']}. Puestos del ranking nacional.")
    st.dataframe(pd.DataFrame(filas, columns=["puesto", "ine", "municipio", "provincia", "indice"]).head(20),
                 hide_index=True)
    por_ine = {fila["ine"]: fila for fila in filas}
    ine = st.selectbox("Municipio para consultar", list(por_ine),
                       format_func=lambda codigo: f"{por_ine[codigo]['municipio']} · {codigo}")
    fila = por_ine[ine]
    if fila["lat"] is not None and fila["lon"] is not None:
        st.map(pd.DataFrame([fila], columns=["lat", "lon"]), zoom=8)
    valores = []
    for clave, (titulo, campos) in datos["criterios"].items():
        for campo, etiqueta, unidad in campos:
            valores.append({"Criterio": titulo, "Indicador": etiqueta,
                            "Valor": fila["razones"][clave][campo], "Unidad": unidad})
    st.dataframe(pd.DataFrame(valores), hide_index=True)
