"""Pestaña «Tabla de datos»: los municipios de la selección, con descarga en CSV.

Muestra grupos de columnas para no enseñar las ~85 de golpe.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard import datos, territorio
from src.dashboard.compat import con_alt

# Grupo -> columnas (en orden). Las columnas de identificación siempre van primero.
GRUPOS: dict[str, list[str]] = {
    "Identificación": [
        "municipio", "provincia", "ccaa", "ine", "cod_provincia", "cod_ccaa", "lat", "lon",
    ],
    "Electricidad": [
        "nudo_ree_cercano", "dist_nudo_ree_km", "mw_libres_nudo_cercano",
        "nudo_cercano_en_concurso", "mw_libres_max_25km", "mw_libres_max_50km",
        "dist_nudo_50mw_km", "dist_nudo_100mw_km", "dist_subestacion_km",
        "n_subestaciones_25km", "dist_central_km", "n_centrales_50km",
        "n_centrales_renovables_50km",
    ],
    "Clima": [
        "anio_clima", "dist_punto_clima_km", "temp_media_anual_c", "temp_max_anual_c",
        "dias_tmax_mayor_30", "dias_tmedia_menor_18", "humedad_media_pct",
        "viento_medio_kmh", "precipitacion_anual_mm", "indice_aridez",
    ],
    "Riesgos": [
        "pct_inundable_t100", "pct_inundable_t500", "n_sismos_50km",
        "n_sismos_m4_50km", "mag_max_50km", "dist_sismo_m4_km", "dist_bomberos_km",
        "n_bomberos_30km", "dist_embalse_km", "n_embalses_30km", "dist_rio_principal_km",
        "dist_espacio_protegido_km", "n_espacios_protegidos_10km",
        "altitud_m", "pendiente_media_pct",
    ],
    "Población y economía": [
        "anio_poblacion", "poblacion", "poblacion_2015", "crecimiento_poblacion_pct",
        "anio_renta", "renta_neta_persona", "renta_neta_hogar", "renta_mediana_uc",
        "periodo_paro", "parados_medios_12m", "tasa_paro_aprox_pct",
        "valor_tasado_eur_m2", "valor_tasado_origen",
        "dist_universidades_km", "n_universidades_30km",
    ],
    "Infraestructuras": [
        "dist_autopista_km", "dist_aeropuerto_km", "dist_puerto_km", "dist_ix_km",
        "dist_amarre_cable_km", "amarre_cable_cercano", "cables_intl_amarre_cercano",
        "amarres_cable_100km", "dist_industrial_km", "n_industrial_10km",
        "n_fac_peeringdb_50km",
    ],
    "Competencia CPD": [
        "tiene_cpd_operativo", "n_cpd_operativos", "mw_cpd_operativos",
        "n_cpd_operativos_50km", "mw_cpd_operativos_50km", "dist_cpd_operativo_km",
        "n_cpd_cartera", "mw_cpd_cartera", "n_cpd_cartera_50km", "mw_cpd_cartera_50km",
        "n_hiperescala_50km", "puntuacion_regulatoria", "regulacion_provisional",
    ],
}
GRUPOS_POR_DEFECTO = ["Identificación", "Electricidad"]

# columna -> (etiqueta, formato numérico de st.column_config o None para texto/sí-no)
ESPECIFICACION: dict[str, tuple[str, str | None]] = {
    "municipio": ("Municipio", None),
    "provincia": ("Provincia", None),
    "ccaa": ("Comunidad autónoma", None),
    "ine": ("Código INE", None),
    "cod_provincia": ("Código de provincia", None),
    "cod_ccaa": ("Código de comunidad", None),
    "lat": ("Latitud", "%.4f"),
    "lon": ("Longitud", "%.4f"),
    "nudo_ree_cercano": ("Nudo REE cercano", None),
    "dist_nudo_ree_km": ("Distancia a nudo REE (km)", "%.1f"),
    "mw_libres_nudo_cercano": ("MW libres nudo cercano", "%.0f"),
    "nudo_cercano_en_concurso": ("Nudo en concurso", None),
    "mw_libres_max_25km": ("MW libres máx. 25 km", "%.0f"),
    "mw_libres_max_50km": ("MW libres máx. 50 km", "%.0f"),
    "dist_nudo_50mw_km": ("Distancia a nudo de 50 MW (km)", "%.1f"),
    "dist_nudo_100mw_km": ("Distancia a nudo de 100 MW (km)", "%.1f"),
    "dist_subestacion_km": ("Distancia a subestación (km)", "%.1f"),
    "n_subestaciones_25km": ("Subestaciones a 25 km", "%.0f"),
    "dist_central_km": ("Distancia a central (km)", "%.1f"),
    "n_centrales_50km": ("Centrales a 50 km", "%.0f"),
    "n_centrales_renovables_50km": ("Centrales renovables a 50 km", "%.0f"),
    "anio_clima": ("Año clima", "%.0f"),
    "dist_punto_clima_km": ("Distancia a punto climático (km)", "%.1f"),
    "temp_media_anual_c": ("Temperatura media anual (°C)", "%.1f"),
    "temp_max_anual_c": ("Temperatura máxima anual (°C)", "%.1f"),
    "dias_tmax_mayor_30": ("Días con máx. > 30 °C", "%.0f"),
    "dias_tmedia_menor_18": ("Días con media < 18 °C", "%.0f"),
    "humedad_media_pct": ("Humedad media (%)", "%.1f"),
    "viento_medio_kmh": ("Viento medio (km/h)", "%.1f"),
    "precipitacion_anual_mm": ("Precipitación anual (mm)", "%.0f"),
    "indice_aridez": ("Índice de aridez", "%.2f"),
    "pct_inundable_t100": ("Suelo inundable T100 (%)", "%.2f"),
    "pct_inundable_t500": ("Suelo inundable T500 (%)", "%.2f"),
    "n_sismos_50km": ("Sismos a 50 km", "%.0f"),
    "n_sismos_m4_50km": ("Sismos M4+ a 50 km", "%.0f"),
    "mag_max_50km": ("Magnitud máxima a 50 km", "%.1f"),
    "dist_sismo_m4_km": ("Distancia a sismo M4+ (km)", "%.1f"),
    "dist_bomberos_km": ("Distancia a bomberos (km)", "%.1f"),
    "n_bomberos_30km": ("Parques de bomberos a 30 km", "%.0f"),
    "dist_embalse_km": ("Distancia a embalse (km)", "%.1f"),
    "n_embalses_30km": ("Embalses a 30 km", "%.0f"),
    "dist_rio_principal_km": ("Distancia a río principal (km)", "%.1f"),
    "dist_espacio_protegido_km": ("Distancia a espacio protegido (km)", "%.1f"),
    "n_espacios_protegidos_10km": ("Espacios protegidos a 10 km", "%.0f"),
    "altitud_m": ("Altitud (m)", "%.0f"),
    "pendiente_media_pct": ("Pendiente media (%)", "%.1f"),
    "anio_poblacion": ("Año población", "%.0f"),
    "poblacion": ("Población", "%.0f"),
    "poblacion_2015": ("Población 2015", "%.0f"),
    "crecimiento_poblacion_pct": ("Crecimiento de población (%)", "%.1f"),
    "anio_renta": ("Año renta", "%.0f"),
    "renta_neta_persona": ("Renta neta por persona (€)", "%.0f"),
    "renta_neta_hogar": ("Renta neta por hogar (€)", "%.0f"),
    "renta_mediana_uc": ("Renta mediana por unidad de consumo (€)", "%.0f"),
    "periodo_paro": ("Periodo del paro", None),
    "parados_medios_12m": ("Parados medios (12 meses)", "%.0f"),
    "tasa_paro_aprox_pct": ("Tasa de paro aprox. (%)", "%.1f"),
    "valor_tasado_eur_m2": ("Valor tasado (€/m²)", "%.0f"),
    "valor_tasado_origen": ("Origen del valor tasado", None),
    "dist_universidades_km": ("Distancia a universidades (km)", "%.1f"),
    "n_universidades_30km": ("Universidades a 30 km", "%.0f"),
    "dist_autopista_km": ("Distancia a autopista (km)", "%.1f"),
    "dist_aeropuerto_km": ("Distancia a aeropuerto (km)", "%.1f"),
    "dist_puerto_km": ("Distancia a puerto (km)", "%.1f"),
    "dist_ix_km": ("Distancia a IX (km)", "%.0f"),
    "dist_amarre_cable_km": ("Distancia a amarre de cable (km)", "%.0f"),
    "amarre_cable_cercano": ("Amarre de cable cercano", None),
    "cables_intl_amarre_cercano": ("Cables internacionales en amarre cercano", "%.0f"),
    "amarres_cable_100km": ("Amarres de cable a 100 km", "%.0f"),
    "dist_industrial_km": ("Distancia a suelo industrial (km)", "%.1f"),
    "n_industrial_10km": ("Zonas industriales a 10 km", "%.0f"),
    "n_fac_peeringdb_50km": ("Instalaciones de interconexión a 50 km", "%.0f"),
    "tiene_cpd_operativo": ("Tiene CPD operativo", None),
    "n_cpd_operativos": ("CPD operativos", "%.0f"),
    "mw_cpd_operativos": ("MW de CPD operativos", "%.1f"),
    "n_cpd_operativos_50km": ("CPD operativos a 50 km", "%.0f"),
    "mw_cpd_operativos_50km": ("MW de CPD operativos a 50 km", "%.1f"),
    "dist_cpd_operativo_km": ("Distancia a CPD operativo (km)", "%.1f"),
    "n_cpd_cartera": ("CPD en cartera", "%.0f"),
    "mw_cpd_cartera": ("MW de CPD en cartera", "%.1f"),
    "n_cpd_cartera_50km": ("CPD en cartera a 50 km", "%.0f"),
    "mw_cpd_cartera_50km": ("MW de CPD en cartera a 50 km", "%.1f"),
    "n_hiperescala_50km": ("Hiperescala a 50 km", "%.0f"),
    "puntuacion_regulatoria": ("Puntuación regulatoria", "%.0f"),
    "regulacion_provisional": ("Regulación provisional", None),
}


# ---------------------------------------------------------------------------
# Lógica pura (sin Streamlit)
# ---------------------------------------------------------------------------

def columnas_de_grupos(grupos: list[str]) -> list[str]:
    """Columnas de los grupos elegidos, sin duplicados, en el orden de GRUPOS.

    La identificación va siempre primero aunque no se haya elegido.
    """
    elegidos = ["Identificación"] + [g for g in GRUPOS if g in grupos and g != "Identificación"]
    salida: list[str] = []
    for grupo in elegidos:
        for columna in GRUPOS[grupo]:
            if columna not in salida:
                salida.append(columna)
    return salida


def filtrar_por_nombre(df: pd.DataFrame, texto: str) -> pd.DataFrame:
    """Municipios cuyo nombre contiene el texto (sin distinguir mayúsculas)."""
    texto = (texto or "").strip()
    if not texto:
        return df
    return df[df["municipio"].fillna("").str.contains(texto, case=False, regex=False)]


def csv_descargable(df: pd.DataFrame) -> bytes:
    """CSV para Excel en español: separador ';', decimal ',' y BOM UTF-8."""
    return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


def config_columnas(df: pd.DataFrame, columnas: list[str]) -> dict:
    """column_config de st.dataframe: etiquetas legibles y formato numérico."""
    config: dict = {}
    for columna in columnas:
        if columna not in ESPECIFICACION:
            continue
        etiqueta, formato = ESPECIFICACION[columna]
        if formato is not None:
            config[columna] = st.column_config.NumberColumn(etiqueta, format=formato)
        elif pd.api.types.is_bool_dtype(df[columna]):
            config[columna] = st.column_config.CheckboxColumn(etiqueta)
        else:
            config[columna] = st.column_config.TextColumn(etiqueta)
    return config


# ---------------------------------------------------------------------------
# Vista
# ---------------------------------------------------------------------------

def render() -> None:
    """Dibuja la pestaña completa."""
    territorio.migas(clave="tabla")

    grupos = st.pills(
        "Grupos de columnas",
        options=list(GRUPOS),
        selection_mode="multi",
        default=GRUPOS_POR_DEFECTO,
        key="tabla_grupos",
    )
    busqueda = st.text_input(
        "Buscar municipio", key="tabla_busqueda", placeholder="Escribe parte del nombre",
    )

    seleccion = territorio.filtrar(datos.municipios())
    vista = filtrar_por_nombre(seleccion, busqueda)
    columnas = columnas_de_grupos(grupos or [])

    if not columnas:
        st.info("Selecciona al menos un grupo de columnas.")
        return

    con_alt(st.dataframe,
        vista[columnas],
        hide_index=True,
        width="stretch",
        alt="Tabla de municipios de la selección",
        column_config=config_columnas(vista, columnas),
    )
    st.download_button(
        "Descargar CSV",
        data=csv_descargable(vista[columnas]),
        file_name="municipios_seleccion.csv",
        mime="text/csv",
        key="tabla_descarga",
    )
    st.caption(f"{len(vista):,} municipios y {len(columnas)} columnas mostrados.".replace(",", "."))
