"""Consulta y compara proyectos sobre el contrato de recomendación."""
import pandas as pd
import streamlit as st

from src.models.escenarios import CAPEX_MW, WUE, Proyecto, cargar_resultados, evaluar
from src.warehouse.export_resultados import SALIDA

MAGNITUDES = {
    "potencia_mw": "Potencia máxima (MW)", "margen_mw": "Margen eléctrico histórico (MW)",
    "energia_mwh": "Energía anual (MWh)", "agua_m3": "Agua anual (m³)", "wue": "WUE supuesto (L/kWh IT)",
    "coste_eur": "Electricidad anual (€)", "co2_t": "Emisiones anuales (t CO₂)",
    "capex_millones": "Construcción y suelo estimados (M€)", "presupuesto_millones": "Presupuesto (M€)",
}


def _formulario(datos):
    comunidades = sorted({fila["ccaa"] for fila in datos["municipios"]})
    prioridades = {"equilibrado": "Equilibrado"} | {c: v[0] for c, v in datos["criterios"].items()}
    with st.form("proyecto_cpd"):
        a, b, c = st.columns(3)
        mw = a.number_input("Potencia IT (MW)", 0.1, 2000.0, 20.0)
        pue = b.number_input("PUE", 1.05, 3.0, 1.3, step=0.05)
        carga = c.number_input("Carga media (%)", 10, 100, 75)
        refrigeracion = a.selectbox("Refrigeración", list(WUE),
                                    format_func={"aire": "Aire exterior", "agua": "Evaporativa", "adiabatica": "Adiabática",
                                                 "liquida": "Líquida", "inmersion": "Inmersión líquida"}.get)
        prioridad = b.selectbox("Prioridad", list(prioridades), format_func=prioridades.get)
        ambito = c.selectbox("Comunidad de búsqueda", ["", *comunidades],
                             format_func=lambda valor: valor or "Toda España")
        tipo = a.selectbox("Tipo de CPD", list(CAPEX_MW), index=1)
        presupuesto = b.number_input("Presupuesto (M€)", 0.0, 1_000_000.0, 350.0)
        renovable = c.number_input("Generación sin emisiones mínima (%)", 0, 100, 0)
        with st.expander("Opciones avanzadas (docs/23_entradas_simulador.md)"):
            d, e, f = st.columns(3)
            tier = d.selectbox("Nivel Tier", [1, 2, 3, 4], index=2, format_func=lambda n: f"Tier {'I' * n if n < 4 else 'IV'}")
            racks = e.number_input("Racks (0 = sin indicar)", 0, 1_000_000, 0)
            kw_rack = f.number_input("kW por rack", 0.0, 200.0, 7.5)
            servidores = d.number_input("Servidores (0 = sin indicar)", 0, 10_000_000, 0)
            w_servidor = e.number_input("W por servidor", 0.0, 20_000.0, 300.0)
            latencia = f.number_input("Latencia máxima al IX (ms, 0 = sin límite)", 0.0, 1000.0, 0.0)
            solar = d.number_input("Fotovoltaica propia (kWp)", 0.0, 5_000_000.0, 0.0)
            eolica = e.number_input("Eólica propia (MW)", 0.0, 5_000.0, 0.0)
            st.caption("Características del CPD (0 = sin indicar)")
            g, h, i = st.columns(3)
            superficie = g.number_input("Superficie construida (m²)", 0.0, 40_000_000.0, 0.0)
            salas = h.number_input("Salas técnicas", 0, 1000, 0)
            pb = i.number_input("Almacenamiento (PB)", 0.0, 1_000_000.0, 0.0)
            tflops = g.number_input("Capacidad de proceso (TFLOPS)", 0.0, 1e12, 0.0)
            medio = h.number_input("Tráfico medio (Gbps)", 0.0, 100_000.0, 0.0)
            pico = i.number_input("Tráfico pico (Gbps)", 0.0, 100_000.0, 0.0)
            operadores = g.number_input("Operadores de red", 0, 30, 0)
            vida = h.number_input("Vida útil (años)", 0, 30, 0)
            personas = i.number_input("Personal (personas)", 0, 100_000, 0)
        if st.form_submit_button("Calcular escenario") or "proyecto_cpd_datos" not in st.session_state:
            try:
                st.session_state["proyecto_cpd_datos"] = Proyecto(
                    mw, pue, carga, refrigeracion, prioridad, ambito, renovable, tipo, presupuesto,
                    tier, racks, kw_rack, servidores, w_servidor, solar, eolica, latencia,
                    superficie, salas, pb, tflops, medio, pico, operadores, vida, personas)
            except ValueError as error:
                st.error(str(error))
                st.session_state.setdefault("proyecto_cpd_datos", Proyecto())
    return st.session_state["proyecto_cpd_datos"]


@st.cache_data(show_spinner=False, max_entries=8)
def _escenario(ruta, modificacion, proyecto):
    datos, puntuaciones = cargar_resultados(ruta, modificacion)
    return evaluar(datos, proyecto, puntuaciones)


def render() -> None:
    if not SALIDA.is_file():
        st.info("Publica el ranking con `python -m src.warehouse.export_resultados`.")
        return
    try:
        version = SALIDA.stat().st_mtime_ns
        datos, _ = cargar_resultados(SALIDA, version)
    except (OSError, ValueError):
        st.error("No se pudieron leer los resultados publicados.")
        return
    proyecto = _formulario(datos)
    escenario = _escenario(SALIDA, version, proyecto)
    originales = {fila["ine"]: fila for fila in datos["municipios"]}
    filas = escenario["municipios"]
    if not filas:
        st.info("No hay datos municipales para este ámbito.")
        return
    st.caption(f"{escenario['elegibles']} municipios pasan el filtro territorial. Referencia: {datos['origen']}.")
    columnas = ["puesto", "ine", "municipio", "provincia", "indice", "estado"]
    st.dataframe(pd.DataFrame([originales[f["ine"]] | f for f in filas[:20]], columns=columnas), hide_index=True)
    por_ine = {f["ine"]: f for f in filas}
    seleccion = st.multiselect("Comparar hasta dos municipios", list(por_ine), default=[filas[0]["ine"]],
                               max_selections=2, key=f"comparacion_{proyecto.ambito}",
                               format_func=lambda ine: f"{originales[ine]['municipio']} · {ine}")
    if not seleccion:
        return
    detalle = {}
    for ine in seleccion:
        fila, base = por_ine[ine], originales[ine]
        etiqueta = f"{base['municipio']} · {ine}"
        calculo = fila["simulacion"]
        detalle[etiqueta] = {rotulo: calculo[campo] for campo, rotulo in MAGNITUDES.items()}
        st.markdown(f"**{etiqueta}** · {fila['estado']} · Cobertura {fila['cobertura']:.1%}")
        st.caption(f"Índice de referencia: {base['indice']} · Puesto nacional: {base['puesto']}")
        tier, lat, propia = calculo["tier"], calculo["latencia"], calculo["autoconsumo"]
        st.caption(" · ".join(filter(None, [
            f"Tier {tier['nivel']} ({tier['disponibilidad_pct']} %, inversión ×{tier['capex']})",
            f"Potencia IT {calculo['potencia_it']['mw']:g} MW según {calculo['potencia_it']['origen']}",
            propia["max"] and f"Generación propia {propia['min']:,.0f}-{propia['max']:,.0f} MWh/año",
            lat and f"Latencia al IX {lat['min']:.1f}-{lat['max']:.1f} ms",
        ])))
        if (total := calculo["coste_operativo"]["total"]) is not None:
            st.markdown(f"Coste operativo anual: **entre {total['min'] / 1e6:,.1f} y {total['max'] / 1e6:,.1f} M€**"
                        .replace(",", "X").replace(".", ",").replace("X", "."))
            st.dataframe(pd.DataFrame([
                {"Partida": partida.capitalize(), "Mínimo (€/año)": rango and round(rango["min"]),
                 "Máximo (€/año)": rango and round(rango["max"])}
                for partida, rango in calculo["coste_operativo"]["partidas"].items()
            ]), hide_index=True)
            st.caption(f"El máximo incluye un margen de seguridad del {calculo['coste_operativo']['margen']:.0%}. "
                       "Es una horquilla orientativa, no un presupuesto cerrado.")
        if (r := calculo.get("retorno")) is not None:
            st.markdown(f"Retorno de la inversión (inversión {r['inversion'] / 1e6:,.0f} M€)")
            st.dataframe(pd.DataFrame([
                {"Escenario": nombre.capitalize(), "Flujo anual (M€)": round(e["flujo_anual"] / 1e6, 1),
                 "VAN (M€)": round(e["van"] / 1e6, 1), "TIR (%)": e["tir"],
                 "Recuperación (años)": None if e["recuperacion_anios"] is None else round(e["recuperacion_anios"], 1)}
                for nombre, e in (("pesimista", r["pesimista"]), ("optimista", r["optimista"]))
            ]), hide_index=True)
            st.caption("Pesimista: renta y ocupación bajas, coste máximo, vida útil corta y descuento alto. "
                       "Optimista: lo contrario. Ver docs/21_retorno_inversion.md.")
        if (imp := calculo.get("impacto_local")) is not None:
            elec, agua = imp["electricidad"], imp["agua"]
            st.markdown("Impacto en el municipio (consumo del CPD frente al local)")
            st.dataframe(pd.DataFrame([
                {"Recurso": "Electricidad del municipio", "% del consumo": elec["pct_municipio"], "Nivel": elec["nivel"]},
                {"Recurso": "Electricidad de la comunidad", "% del consumo": elec["pct_ccaa"], "Nivel": None},
                {"Recurso": "Agua doméstica del municipio", "% del consumo": agua["pct_municipio"], "Nivel": agua["nivel"]},
            ]).round(1), hide_index=True)
            st.caption(f"Demanda REE {elec['anio']} repartida por población; agua: {agua['litros_hab_dia']} "
                       f"L/hab·día ({agua['fuente_litros']}). Ver docs/22_impacto_local.md.")
        regional = calculo.get("regulacion_ccaa") or {}
        if via := regional.get("via_rapida"):
            st.caption(f"Vía rápida autonómica: [{via['instrumento']}]({via['fuente']})")
        if sequia := regional.get("sequia"):
            st.caption(f"Agua: [{sequia['medida']}]({sequia['fuente']})")
        for aviso in calculo.get("avisos_regulatorios", []):
            st.warning(aviso)
        for nombre, factor in (("Precio", calculo["precio"]), ("Emisiones", calculo["factor"])):
            origen = "Sin dato" if factor is None else " · ".join(filter(None, [factor["origen"], factor["periodo"]]))
            st.caption(f"{nombre}: {origen}")
        st.dataframe(pd.DataFrame([
            {"Criterio": titulo, "Puntuación": fila["puntuaciones"][clave],
             "Peso previsto (%)": round(100 * escenario["pesos"][clave], 2),
             "Contribución": fila["contribuciones"][clave]}
            for clave, (titulo, _) in datos["criterios"].items()
        ]), hide_index=True)
        indicadores = [
            {"Criterio": titulo, "Indicador": etiqueta, "Valor": str(base["razones"][clave][campo])
             if base["razones"][clave][campo] is not None else "Sin dato", "Unidad": unidad}
            for clave, (titulo, campos) in datos["criterios"].items()
            for campo, etiqueta, unidad in campos
        ]
        with st.expander(f"Indicadores de {base['municipio']}"):
            st.dataframe(pd.DataFrame(indicadores), hide_index=True)
    with st.container():
        st.dataframe(pd.DataFrame(detalle))
        puntos = pd.DataFrame([originales[ine] for ine in seleccion], columns=["lat", "lon"]).dropna()
        if not puntos.empty:
            st.map(puntos, zoom=6)
    if demanda := datos["previsiones"].get("demanda_electrica"):
        with st.expander("Demanda eléctrica prevista en España (GWh/mes)"):
            st.line_chart(pd.DataFrame(demanda["serie"]), x="mes", y="demanda_prevista_gwh")
