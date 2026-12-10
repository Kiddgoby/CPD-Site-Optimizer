"""Pestaña «Viabilidad»: la fórmula de viabilidad de cada municipio (src/models/viabilidad.py).

Enseña el veredicto (viable, viable con condiciones, no viable) para el CPD de
referencia, la nota global y la de cada bloque, y las comprobaciones con los CPD
reales. Lee data/gold/viabilidad_municipios.parquet y
docs/viabilidad/comprobaciones.json.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import ORDEN_VEREDICTO, PALETA_VEREDICTO, barras, formatear_numero, mapa_puntos
from src.models.viabilidad import BLOQUES, NOTA_FLOJA, NOTA_VIABLE, PESOS


def resumen_veredictos(sel: pd.DataFrame) -> pd.DataFrame:
    """Cuántos municipios hay de cada veredicto y qué porcentaje son (lógica pura)."""
    cuenta = sel["veredicto_referencia"].value_counts().reindex(ORDEN_VEREDICTO, fill_value=0)
    total = max(int(cuenta.sum()), 1)
    return pd.DataFrame({"veredicto": cuenta.index, "municipios": cuenta.to_numpy(),
                         "pct": (100 * cuenta / total).round(1).to_numpy()})


def notas_bloques(fila: pd.Series) -> pd.DataFrame:
    """Nota de cada bloque de un municipio, con su peso, de mejor a peor (lógica pura)."""
    filas = [{"bloque": nombre, "nota": float(fila[f"nota_{clave}"]), "peso": PESOS[clave]}
             for clave, nombre in BLOQUES.items() if f"nota_{clave}" in fila and pd.notna(fila[f"nota_{clave}"])]
    return pd.DataFrame(filas).sort_values("nota", ascending=False, ignore_index=True)


def tabla_mejores(sel: pd.DataFrame, n: int) -> pd.DataFrame:
    """Los n mejores: primero los viables y, dentro de cada veredicto, por nota global
    (los empates del percentil redondeado se deshacen con la nota bruta)."""
    orden = sel.assign(_v=sel["veredicto_referencia"].map({v: i for i, v in enumerate(ORDEN_VEREDICTO)}))
    claves = [c for c in ("_v", "nota_global", "nota_bruta", "ine") if c in orden]
    top = orden.sort_values(claves, ascending=[c in ("_v", "ine") for c in claves], kind="mergesort").head(n).copy()
    # En los viables el motivo es siempre el mismo: solo se enseña lo que falla.
    top["motivos"] = top["motivos"].where(top["veredicto_referencia"] != "viable", "")
    return top[["municipio", "provincia", "nota_global", "veredicto_referencia", "fortaleza", "debilidad", "motivos"]] \
        .assign(fortaleza=lambda d: d["fortaleza"].map(BLOQUES), debilidad=lambda d: d["debilidad"].map(BLOQUES)) \
        .rename(columns={"municipio": "Municipio", "provincia": "Provincia", "nota_global": "Nota global",
                         "veredicto_referencia": "Veredicto", "fortaleza": "Mejor bloque",
                         "debilidad": "Peor bloque", "motivos": "Motivos"})


def _comprobaciones() -> None:
    comp = datos.comprobaciones_viabilidad()
    if not comp:
        st.info("Ejecuta `python -m src.models.comprobar_viabilidad` para ver las comprobaciones.")
        return
    base = comp["base"]
    c = st.columns(4)
    c[0].metric("CPD operativos con nota ≥ 60", f"{formatear_numero(base['pct_operativo_nota60'], '.0f')} %",
                help=f"De todos los municipios, solo el {formatear_numero(base['pct_todos_nota60'], '.0f')} %")
    c[1].metric("MW en cartera con nota ≥ 60", f"{formatear_numero(base['pct_mw_cartera_nota60'], '.0f')} %",
                help="Proyectos nuevos: la prueba que mira al futuro")
    c[2].metric("ROC-AUC con CPD operativos", formatear_numero(base["auc_operativo"], ".2f"))
    c[3].metric("Estabilidad con pesos al azar", formatear_numero(comp["pesos_al_azar"]["spearman_min"], ".2f"),
                help="Correlación mínima con la fórmula original en 200 pruebas cambiando los pesos ±50 %")
    cc = pd.DataFrame(comp["comunidades"])
    if not cc.empty:
        st.markdown("**Por comunidad autónoma** (ordenado por MW de CPD en cartera)")
        cc = cc.round({"mw_cartera": 0, "mw_cartera_nota60": 0})
        st.dataframe(cc.rename(columns={
            "ccaa": "Comunidad", "municipios": "Municipios", "nota_media": "Nota media",
            "nota_p90": "Nota del 10 % mejor", "en_top500": "En el top 500", "pct_viable": "% viable",
            "mw_cartera": "MW en cartera", "mw_cartera_nota60": "MW en cartera con nota ≥ 60"}),
            hide_index=True, width="stretch")
    st.caption("La nota media de una comunidad con muchos pueblos pequeños (Aragón, Castilla y León) es baja aunque "
               "sus mejores sitios estén entre los primeros de España: lo que cuenta para un CPD son los mejores "
               "sitios. Detalle en docs/viabilidad/comprobaciones.md.")


def render() -> None:
    via = datos.viabilidad()
    territorio.migas("migas_viabilidad")
    sel = territorio.filtrar(via)
    if sel.empty:
        st.info("No hay municipios en la selección.")
        return
    potencia = via["potencia_referencia_mw"].iloc[0] if "potencia_referencia_mw" in via else 26
    st.caption(f"Fórmula de viabilidad (docs/25_viabilidad.md) para un CPD de referencia de "
               f"{formatear_numero(potencia, '.0f')} MW con refrigeración por aire. La nota global es un percentil: "
               f"80 = mejor que el 80 % de los municipios. Viable: nota ≥ {NOTA_VIABLE:.0f}, ningún bloque por "
               f"debajo de {NOTA_FLOJA:.0f} y sin condiciones eliminatorias. Para tu propio proyecto, usa el "
               "simulador de la web.")

    resumen = resumen_veredictos(sel)
    c = st.columns(4)
    for col, fila in zip(c, resumen.itertuples()):
        col.metric(f"{fila.veredicto.capitalize()} ({formatear_numero(fila.pct, '.0f')} %)",
                   formatear_numero(fila.municipios, ",.0f"))
    c[3].metric("Nota global media", formatear_numero(sel["nota_global"].mean(), ".1f"))

    mapa = sel.rename(columns={"veredicto_referencia": "veredicto"})
    mapa["veredicto"] = pd.Categorical(mapa["veredicto"], categories=ORDEN_VEREDICTO, ordered=True)
    st.plotly_chart(mapa_puntos(mapa.sort_values("veredicto", ascending=False), color="veredicto",
                                hover=["municipio", "provincia", "nota_global"]),
                    width="stretch", key="viabilidad_mapa")
    territorio.drill_barras(mapa.astype({"veredicto": str}), None, "count",
                            "Municipios por veredicto (haz clic en una barra para bajar de nivel)",
                            "viabilidad_barras", "Municipios", color="veredicto")

    st.subheader("Mejores sitios de la selección")
    n = st.slider("Municipios a mostrar", 5, 50, 15, key="viabilidad_n")
    st.dataframe(tabla_mejores(sel, n), hide_index=True, width="stretch", column_config={
        "Nota global": st.column_config.ProgressColumn("Nota global", min_value=0, max_value=100, format="%.0f")})

    st.subheader("Un municipio por dentro")
    claves = [c for c in ("nota_global", "nota_bruta", "ine") if c in sel]
    opciones = sel.sort_values(claves, ascending=[c == "ine" for c in claves], kind="mergesort")
    etiquetas = (opciones["municipio"] + " (" + opciones["provincia"] + ")").tolist()
    elegido = st.selectbox("Municipio", range(len(opciones)), format_func=lambda i: etiquetas[i],
                           key="viabilidad_municipio")
    fila = opciones.iloc[elegido]
    color = PALETA_VEREDICTO.get(fila["veredicto_referencia"], "#555")
    st.markdown(f"<span style='color:{color};font-weight:700'>{fila['veredicto_referencia'].upper()}</span> · "
                f"nota global **{formatear_numero(fila['nota_global'], '.0f')}**", unsafe_allow_html=True)
    if fila.get("motivos"):
        st.markdown("\n".join(f"- {m}" for m in str(fila["motivos"]).split(" · ")))
    fig = barras(notas_bloques(fila), x="bloque", y="nota", orientacion="h",
                 titulo="Nota de cada bloque (0-100)", eje_valor="Nota", formato=",.0f")
    fig.update_xaxes(range=[0, 105])
    st.plotly_chart(fig, width="stretch", key="viabilidad_bloques")

    st.subheader("¿Funciona la fórmula?")
    _comprobaciones()
