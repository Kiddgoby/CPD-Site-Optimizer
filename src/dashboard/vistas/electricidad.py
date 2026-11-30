"""Pestaña «Electricidad»: capacidad de red, mix por comunidad y precios.

Solo lee la capa gold a través de src/dashboard/datos.py. Las funciones de la
sección "lógica pura" no llaman a Streamlit y se prueban en
tests/test_vista_electricidad.py.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.graficos import barras, formatear_numero, lineas, mapa_puntos

MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun",
                "jul", "ago", "sep", "oct", "nov", "dic"]
NOMBRE_TIPO_PRECIO = {"pvpc": "PVPC", "spot": "Mercado mayorista (spot)"}
NUDOS_TOP = 15


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def _ultimo_anio(energia: pd.DataFrame) -> int:
    """Año más reciente de la serie energética."""
    return int(energia["anio"].max())


def _pct_renovable(energia: pd.DataFrame, anio: int, ccaa: Optional[str] = None) -> float:
    """% de generación renovable en un año. ccaa=None suma todas las comunidades.

    Devuelve NaN si no hay datos de generación para ese año/territorio.
    """
    filas = energia[(energia["grupo"] == "renovable") & (energia["anio"] == anio)]
    if ccaa is not None:
        filas = filas[filas["ccaa"] == ccaa]
    total = filas["valor_mwh"].sum()
    if filas.empty or total == 0:
        return float("nan")
    renovable = filas.loc[filas["indicador"] == "renovable", "valor_mwh"].sum()
    return 100.0 * renovable / total


def _pct_renovable_por_ccaa(energia: pd.DataFrame, anio: int) -> pd.DataFrame:
    """Una fila por comunidad con su % renovable en el año indicado (sin NaN)."""
    filas = energia[(energia["grupo"] == "renovable") & (energia["anio"] == anio)]
    total = filas.groupby("ccaa")["valor_mwh"].sum()
    renovable = filas[filas["indicador"] == "renovable"].groupby("ccaa")["valor_mwh"].sum()
    pct = (100.0 * renovable / total).rename("pct_renovable").dropna().reset_index()
    return pct.sort_values("pct_renovable", ascending=False).reset_index(drop=True)


def _generacion_por_tecnologia(energia: pd.DataFrame, ccaa: str) -> pd.DataFrame:
    """Generación anual (GWh) de una comunidad, una fila por año y tecnología."""
    filas = energia[(energia["grupo"] == "generacion") & (energia["ccaa"] == ccaa)]
    agrupado = filas.groupby(["anio", "indicador"], as_index=False)["valor_gwh"].sum()
    agrupado["anio"] = agrupado["anio"].astype(str)
    return agrupado.sort_values(["anio", "indicador"]).reset_index(drop=True)


def _demanda_anual(energia: pd.DataFrame, ccaa: str) -> pd.DataFrame:
    """Demanda anual (GWh) de una comunidad."""
    filas = energia[(energia["grupo"] == "demanda") & (energia["ccaa"] == ccaa)]
    agrupado = filas.groupby("anio", as_index=False)["valor_gwh"].sum()
    agrupado["anio"] = agrupado["anio"].astype(str)
    return agrupado.sort_values("anio").reset_index(drop=True)


def _inicio_mes(hoy: date) -> pd.Timestamp:
    """Primer día del mes de la fecha indicada."""
    return pd.Timestamp(hoy.year, hoy.month, 1)


def _ultimo_mes_completo(precio: pd.DataFrame, hoy: Optional[date] = None) -> Optional[pd.Timestamp]:
    """Último mes cerrado (anterior al mes actual) con todas sus horas en el PVPC."""
    inicio = _inicio_mes(hoy or date.today())
    pvpc = precio[precio["tipo"] == "pvpc"].copy()
    pvpc["mes"] = pd.to_datetime(pvpc["mes"])
    horas_completas = pvpc["mes"].dt.days_in_month * 24
    completos = pvpc[(pvpc["mes"] < inicio) & (pvpc["n_horas"] >= horas_completas - 1)]
    if completos.empty:
        return None
    return completos["mes"].max()


def _es_parcial(mes: pd.Timestamp, hoy: Optional[date] = None) -> bool:
    """True si el mes es el actual, es decir, todavía no está cerrado."""
    return pd.Timestamp(mes) >= _inicio_mes(hoy or date.today())


def _etiqueta_mes(mes: pd.Timestamp) -> str:
    """Mes en castellano abreviado, p. ej. 'oct 2026'."""
    mes = pd.Timestamp(mes)
    return f"{MESES_CORTOS[mes.month - 1]} {mes.year}"


def _precio_pvpc(precio: pd.DataFrame, mes: pd.Timestamp) -> float:
    """Precio medio PVPC (€/MWh) de un mes concreto, NaN si no existe."""
    fila = precio[(precio["tipo"] == "pvpc") & (pd.to_datetime(precio["mes"]) == mes)]
    if fila.empty:
        return float("nan")
    return float(fila["precio_medio"].iloc[0])


def _formato_pct(valor: float) -> str:
    """Porcentaje con una decimal en formato español, o 'Sin dato'."""
    if valor is None or pd.isna(valor):
        return "Sin dato"
    return f"{formatear_numero(valor, '.1f')} %"


# ---------------------------------------------------------------------------
# Bloques de la vista
# ---------------------------------------------------------------------------

def _kpis(nudos_sel: pd.DataFrame, pct: float, etiqueta_pct: str,
          precio_pvpc: float, etiqueta_precio: str) -> None:
    """Cuatro métricas: capacidad, nudos con capacidad, renovable y precio."""
    mw_total = nudos_sel["mw_libres"].sum() if nudos_sel["mw_libres"].notna().any() else None
    con_capacidad = int((nudos_sel["mw_libres"] > 0).sum())
    sin_dato = int(nudos_sel["mw_libres"].isna().sum())

    columnas = st.columns(4)
    columnas[0].metric(
        "MW libres en la selección",
        formatear_numero(mw_total, ",.0f") if mw_total is not None else "Sin dato",
        help=f"Suma de la capacidad libre de acceso de {len(nudos_sel)} nudos.",
    )
    columnas[1].metric(
        "Nudos con capacidad libre",
        formatear_numero(con_capacidad, ".0f"),
        help=f"Nudos con más de 0 MW libres. {sin_dato} nudos no tienen dato publicado por REE.",
    )
    columnas[2].metric(
        f"Renovable en {etiqueta_pct}",
        _formato_pct(pct),
        help="Generación renovable sobre generación total, último año disponible.",
    )
    columnas[3].metric(
        f"Precio PVPC, {etiqueta_precio}" if etiqueta_precio else "Precio PVPC",
        f"{formatear_numero(precio_pvpc, '.1f')} €/MWh" if pd.notna(precio_pvpc) else "Sin dato",
        help="Precio medio mensual del PVPC en el último mes completo.",
    )


def _capacidad_red(nudos: pd.DataFrame) -> None:
    """Drill-down de MW libres, mapa de nudos de la selección y top 15."""
    st.subheader("Capacidad de la red")
    st.caption("MW de capacidad libre de acceso en los nudos de la red de transporte. "
               "Haz clic en una barra para bajar de nivel.")
    nudos_sel = territorio.drill_barras(
        nudos, valor="mw_libres", agregacion="sum",
        titulo="MW libres por territorio",
        clave="elec_capacidad", etiqueta_valor="MW libres",
    )
    sin_provincia = int(nudos_sel["provincia"].isna().sum())
    if sin_provincia:
        st.caption(f"{sin_provincia} nudos de la selección no tienen coordenadas: cuentan "
                   "en el nivel de comunidad, pero no pueden bajar a provincia ni a municipio.")

    columna_mapa, columna_top = st.columns([3, 2])
    with columna_mapa:
        con_coordenadas = nudos_sel.dropna(subset=["lat", "lon"])
        if con_coordenadas.empty:
            st.info("Ningún nudo de la selección tiene coordenadas.")
        else:
            datos_mapa = con_coordenadas.assign(
                tension=con_coordenadas["tension_kv"].astype(int).astype(str) + " kV",
                mw_txt=con_coordenadas["mw_libres"].map(
                    lambda v: f"{formatear_numero(v, '.1f')} MW libres"
                    if pd.notna(v) else "MW libres sin dato"),
                tamano=con_coordenadas["mw_libres"].fillna(0) + 5,
            )
            fig = mapa_puntos(datos_mapa, color="tension", tamano="tamano",
                              hover=["nudo", "mw_txt"])
            st.plotly_chart(fig, width="stretch", key="elec_mapa_nudos")
            st.caption("Tamaño = MW libres (con un mínimo visible). Color = tensión.")
    with columna_top:
        top = (nudos_sel.dropna(subset=["mw_libres"])
               .sort_values("mw_libres", ascending=False).head(NUDOS_TOP))
        if top.empty:
            st.info("Sin nudos con dato de capacidad en la selección.")
        else:
            fig = barras(top, x="nudo", y="mw_libres", orientacion="h",
                         titulo=f"Los {NUDOS_TOP} nudos con más MW libres",
                         eje_x="Nudo", eje_valor="MW libres", formato=",.0f")
            st.plotly_chart(fig, width="stretch", key="elec_top_nudos")


def _barras_ccaa_clicables(pct: pd.DataFrame, anio: int) -> None:
    """Barras de % renovable por comunidad; un clic selecciona la comunidad."""
    fig = barras(pct, x="ccaa", y="pct_renovable",
                 titulo=f"Renovable sobre la generación, {anio}",
                 eje_x="Comunidad autónoma", eje_valor="% renovable", formato=",.1f")
    evento = st.plotly_chart(fig, width="stretch", key="elec_mix_ccaa",
                             on_select="rerun", selection_mode="points")
    puntos = evento.selection.points if evento is not None else []
    if puntos and puntos[0].get("x") is not None:
        st.session_state[territorio.CLAVE_CCAA] = str(puntos[0]["x"])
        st.session_state[territorio.CLAVE_PROVINCIA] = None
        st.rerun()
    st.caption("Haz clic en una comunidad para ver su mix de generación y demanda.")


def _mix_por_comunidad(energia: pd.DataFrame, anio: int) -> None:
    """Sin CCAA: ranking renovable. Con CCAA: generación apilada y demanda."""
    st.subheader("Mix de generación y demanda por comunidad")
    ccaa, provincia = territorio.seleccion()

    if ccaa is None:
        st.caption("REE publica el mix por comunidad autónoma. Selecciona una para verlo.")
        pct = _pct_renovable_por_ccaa(energia, anio)
        if pct.empty:
            st.info("No hay datos de generación renovable para el último año.")
        else:
            _barras_ccaa_clicables(pct, anio)
        return

    if provincia is not None:
        st.caption(f"REE solo publica este dato por comunidad autónoma: se muestra el de {ccaa}.")
    generacion = _generacion_por_tecnologia(energia, ccaa)
    demanda = _demanda_anual(energia, ccaa)
    if generacion.empty:
        st.info(f"No hay datos de generación para {ccaa}.")
        return

    columna_gen, columna_dem = st.columns([3, 2])
    with columna_gen:
        fig = barras(generacion, x="anio", y="valor_gwh", color="indicador",
                     titulo=f"Generación por tecnología, {ccaa}",
                     eje_x="Año", eje_valor="GWh")
        st.plotly_chart(fig, width="stretch", key="elec_generacion_ccaa")
    with columna_dem:
        fig = lineas(demanda, x="anio", y="valor_gwh",
                     titulo=f"Demanda anual, {ccaa}", eje_x="Año", eje_valor="GWh")
        st.plotly_chart(fig, width="stretch", key="elec_demanda_ccaa")


def _precios_y_demanda(precio: pd.DataFrame, perfil: pd.DataFrame,
                       demanda: pd.DataFrame) -> None:
    """Precios mensuales, perfil horario y demanda nacional mensual."""
    st.subheader("Precio de la electricidad y demanda nacional")
    st.caption("En la península el precio es el mismo para todos los municipios "
               "(mercado único). Baleares y Canarias son sistemas eléctricos aislados "
               "y no forman parte de ese mercado.")

    precio_v = precio.assign(tipo=precio["tipo"].map(NOMBRE_TIPO_PRECIO).fillna(precio["tipo"]),
                             mes=pd.to_datetime(precio["mes"]))
    columna_mes, columna_hora = st.columns(2)
    with columna_mes:
        fig = lineas(precio_v, x="mes", y="precio_medio", color="tipo",
                     titulo="Precio medio mensual", eje_x="Mes", eje_valor="€/MWh")
        st.plotly_chart(fig, width="stretch", key="elec_precio_mensual")
    with columna_hora:
        anios = sorted(perfil["anio"].unique().tolist())
        hoy = date.today()
        anio_defecto = ([a for a in anios if a < hoy.year] or anios)[-1]
        anio = st.segmented_control("Año del perfil", options=anios,
                                    default=anio_defecto, format_func=str,
                                    key="elec_anio_perfil")
        anio = anio if anio is not None else anio_defecto
        perfil_anio = perfil[perfil["anio"] == anio].assign(
            tipo=lambda d: d["tipo"].map(NOMBRE_TIPO_PRECIO).fillna(d["tipo"]))
        fig = lineas(perfil_anio, x="hora_local", y="precio_medio", color="tipo",
                     titulo=f"Perfil horario medio, {anio}",
                     eje_x="Hora del día", eje_valor="€/MWh")
        st.plotly_chart(fig, width="stretch", key="elec_perfil_horario")

    st.subheader("Demanda nacional mensual")
    fig = lineas(demanda, x="mes", y="demanda_gwh",
                 titulo="Demanda eléctrica nacional por mes",
                 eje_x="Mes", eje_valor="GWh")
    st.plotly_chart(fig, width="stretch", key="elec_demanda_nacional")
    ultimo = pd.Timestamp(demanda["mes"].max())
    if _es_parcial(ultimo):
        st.caption(f"El último mes ({_etiqueta_mes(ultimo)}) es parcial: no está cerrado "
                   "y su total no es comparable con los meses completos.")


def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave="elec")

    energia = datos.ccaa_energia()
    nudos = datos.nudos()
    precio = datos.precio_mensual()
    perfil = datos.precio_perfil_horario()
    demanda = datos.demanda_mensual()

    ccaa, _ = territorio.seleccion()
    anio = _ultimo_anio(energia)
    pct = _pct_renovable(energia, anio, ccaa)
    etiqueta_pct = f"{anio} · {ccaa}" if ccaa else f"{anio} · España"

    mes_completo = _ultimo_mes_completo(precio)
    precio_pvpc = _precio_pvpc(precio, mes_completo) if mes_completo is not None else float("nan")
    etiqueta_precio = _etiqueta_mes(mes_completo) if mes_completo is not None else ""

    _kpis(territorio.filtrar(nudos), pct, etiqueta_pct, precio_pvpc, etiqueta_precio)
    _capacidad_red(nudos)
    _mix_por_comunidad(energia, anio)
    _precios_y_demanda(precio, perfil, demanda)
