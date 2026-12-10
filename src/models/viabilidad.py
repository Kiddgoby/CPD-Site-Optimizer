"""
Fórmula de viabilidad de un CPD en cada municipio, con casi todos los datos descargados.

Cada dato que el proyecto descargó tiene un papel en la decisión (tabla VARIABLES):

- **nota**: entra en la nota de su bloque. Cada variable se pasa a percentil
  orientado (0-100, más es siempre mejor) y la nota del bloque es la media de sus
  variables. Un dato que falta se imputa con 50 (ni premia ni castiga) y se cuenta.
- **eliminatoria**: además de puntuar, puede hacer el proyecto «no viable»
  (capacidad de la red, estrés hídrico con refrigeración por agua).
- **modelo**: solo la usa el modelo de ML (CatBoost de Yixin, 107 variables), que
  entra en la nota como un bloque más con su puntuación fuera de muestra.
- **coste**: la usa el simulador para el coste de operación y el retorno (VAN).
- **contexto**: se enseña pero no puntúa (el motivo está en la tabla).
- **comprobacion**: CPD que ya existen o están en cartera. No puntúan porque son
  justo lo que se usa para comprobar que la fórmula funciona; puntuar con ellos
  sería hacer trampa.

Veredicto (función `veredicto`), igual para todos los municipios:
1. Si falla una condición eliminatoria → **no viable**.
2. Si el VAN es negativo incluso en el escenario optimista del simulador → **no viable**.
3. Si la nota global es al menos 60 (mejor que el 60 % de municipios) y ningún
   bloque está por debajo de 25 → **viable**.
4. En otro caso → **viable con condiciones**, diciendo cuáles.
El VAN pesimista no decide (sale negativo casi siempre): se da como aviso.

    python -m src.models.viabilidad            # escribe data/gold/viabilidad_municipios.parquet
                                               # y data/gold/resultados_municipio.parquet (contrato de la web)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import ROOT_DIR, WAREHOUSE_DIR

log = logging.getLogger("viabilidad")
SALIDA = WAREHOUSE_DIR / "viabilidad_municipios.parquet"
VALIDACION = ROOT_DIR / "docs" / "viabilidad" / "validacion.json"
FUENTE = "formula_viabilidad"

# Bloques de la nota (los seis primeros son los del contrato de la web; los otros
# tres son los bloques del enunciado que antes no puntuaban).
BLOQUES: dict[str, str] = {
    "energia": "Energía",
    "clima": "Refrigeración y clima",
    "agua": "Agua",
    "conectividad": "Conectividad",
    "riesgo": "Riesgo natural",
    "coste": "Suelo, coste y logística",
    "talento": "Población, formación y empleo",
    "economia": "Economía local",
    "modelo": "Patrón de los CPD existentes (CatBoost)",
}
PESOS: dict[str, float] = {"energia": 2, "agua": 1.5, "clima": 1.5, "conectividad": 1.5, "riesgo": 1, "coste": 1,
                           "talento": 1, "economia": 0.5, "modelo": 1}
# La energía pesa el doble: sin red no hay CPD. Agua, clima y conectividad, 1,5:
# son lo que más cambia el coste de operación. Economía local, 0,5: influye poco.

# variable -> (papel, bloque o None, sentido (+1 más es mejor / -1 menos es mejor / 0), fuente, descripción)
VARIABLES: dict[str, tuple[str, str | None, int, str, str]] = {
    # ---------------------------------------------------------------- energía
    "mw_libres_max_50km": ("eliminatoria", "energia", +1, "ree_capacidad", "MW libres en el mejor nudo a ≤ 50 km"),
    "mw_libres_max_25km": ("nota", "energia", +1, "ree_capacidad", "MW libres en el mejor nudo a ≤ 25 km"),
    "mw_libres_nudo_cercano": ("nota", "energia", +1, "ree_capacidad", "MW libres en el nudo más cercano"),
    "dist_nudo_ree_km": ("nota", "energia", -1, "ree_capacidad", "Distancia al nudo de la red de transporte"),
    "dist_nudo_50mw_km": ("nota", "energia", -1, "ree_capacidad", "Distancia a un nudo con 50 MW libres"),
    "dist_nudo_100mw_km": ("nota", "energia", -1, "ree_capacidad", "Distancia a un nudo con 100 MW libres"),
    "nudo_cercano_en_concurso": ("nota", "energia", -1, "ree_capacidad", "El nudo cercano está en concurso de acceso"),
    "dist_subestacion_km": ("nota", "energia", -1, "osm", "Distancia a la subestación más cercana"),
    "n_subestaciones_25km": ("nota", "energia", +1, "osm", "Subestaciones a ≤ 25 km"),
    "dist_central_km": ("nota", "energia", -1, "osm", "Distancia a la central más cercana"),
    "n_centrales_50km": ("nota", "energia", +1, "osm", "Centrales a ≤ 50 km"),
    "n_centrales_renovables_50km": ("nota", "energia", +1, "osm", "Centrales renovables a ≤ 50 km"),
    "pct_generacion_sin_emisiones": ("nota", "energia", +1, "ree", "% de generación sin emisiones de la comunidad"),
    "co2_kg_mwh": ("nota", "energia", -1, "ree_co2", "kg de CO2 por MWh de la comunidad"),
    # ---------------------------------------------------------------- clima
    "dias_tmedia_menor_18_anual": ("nota", "clima", +1, "nasa_power", "Días al año aptos para enfriar con aire (30 años)"),
    "dias_tmedia_menor_18": ("nota", "clima", +1, "openmeteo", "Días aptos para enfriar con aire (último año)"),
    "temp_media_30a_c": ("nota", "clima", -1, "nasa_power", "Temperatura media de 30 años"),
    "temp_media_anual_c": ("nota", "clima", -1, "openmeteo", "Temperatura media del último año"),
    "temp_max_anual_c": ("nota", "clima", -1, "openmeteo", "Máxima del último año"),
    "tmax_record_c": ("nota", "clima", -1, "nasa_power", "Máxima récord"),
    "dias_tmax_mayor_30_anual": ("nota", "clima", -1, "nasa_power", "Días al año de más de 30 °C"),
    "dias_tmax_mayor_30": ("nota", "clima", -1, "openmeteo", "Días de más de 30 °C (último año)"),
    "dias_tmax_mayor_35_anual": ("nota", "clima", -1, "nasa_power", "Días al año de calor extremo (> 35 °C)"),
    "noches_tropicales_anual": ("nota", "clima", -1, "nasa_power", "Noches tropicales al año"),
    "tendencia_temp_c_decada": ("nota", "clima", -1, "nasa_power", "Calentamiento por década"),
    "humedad_media_30a_pct": ("nota", "clima", -1, "nasa_power", "Humedad relativa media (30 años)"),
    "humedad_media_pct": ("nota", "clima", -1, "openmeteo", "Humedad relativa media (último año)"),
    "viento_medio_30a_ms": ("nota", "clima", +1, "nasa_power", "Viento medio (30 años): ayuda a disipar calor"),
    "viento_medio_kmh": ("nota", "clima", +1, "openmeteo", "Viento medio (último año)"),
    "tmin_record_c": ("contexto", None, 0, "nasa_power", "Mínima récord: el frío no es un problema para un CPD"),
    # ---------------------------------------------------------------- agua
    "bws_score": ("eliminatoria", "agua", -1, "aqueduct", "Estrés hídrico de referencia (0-5)"),
    "bws_raw": ("nota", "agua", -1, "aqueduct", "Estrés hídrico: extracción ÷ recurso"),
    "drr_score": ("nota", "agua", -1, "aqueduct", "Riesgo de sequía (0-5)"),
    "riesgo_hidrico_score": ("nota", "agua", -1, "aqueduct", "Riesgo hídrico global (0-5)"),
    "pct_meses_sequia_spi12": ("nota", "agua", -1, "nasa_power", "% de meses en sequía (SPI-12)"),
    "max_meses_seguidos_sequia": ("nota", "agua", -1, "nasa_power", "Sequía más larga (meses seguidos)"),
    "spi12_minimo": ("nota", "agua", +1, "nasa_power", "Peor sequía registrada (SPI-12 mínimo)"),
    "indice_aridez": ("nota", "agua", +1, "nasa_power", "Índice de aridez (lluvia ÷ evaporación): más es más húmedo"),
    "precipitacion_media_anual_mm": ("nota", "agua", +1, "nasa_power", "Lluvia media anual (30 años)"),
    "precipitacion_anual_mm": ("nota", "agua", +1, "openmeteo", "Lluvia del último año"),
    "dist_embalse_km": ("nota", "agua", -1, "hidrografia", "Distancia al embalse más cercano"),
    "n_embalses_30km": ("nota", "agua", +1, "hidrografia", "Embalses a ≤ 30 km"),
    "dist_rio_principal_km": ("nota", "agua", -1, "hidrografia", "Distancia a un río principal"),
    "bws_cat": ("contexto", None, 0, "aqueduct", "Categoría de estrés hídrico (repite bws_score)"),
    "drr_cat": ("contexto", None, 0, "aqueduct", "Categoría de sequía (repite drr_score)"),
    "riesgo_hidrico_cat": ("contexto", None, 0, "aqueduct", "Categoría de riesgo hídrico (repite el score)"),
    # ---------------------------------------------------------------- conectividad
    "dist_ix_km": ("nota", "conectividad", -1, "peeringdb", "Distancia al punto neutro de Internet"),
    "pct_ftth": ("nota", "conectividad", +1, "banda_ancha", "% de hogares con fibra"),
    "pct_1gbps": ("nota", "conectividad", +1, "banda_ancha", "% con 1 Gbps"),
    "pct_100mbps": ("nota", "conectividad", +1, "banda_ancha", "% con 100 Mbps"),
    "pct_5g": ("nota", "conectividad", +1, "banda_ancha", "% de cobertura 5G"),
    "pct_5g_3_5ghz": ("nota", "conectividad", +1, "banda_ancha", "% de 5G en 3,5 GHz"),
    "pct_4g": ("nota", "conectividad", +1, "banda_ancha", "% de cobertura 4G"),
    "pct_inalambrico_fijo": ("nota", "conectividad", +1, "banda_ancha", "% con acceso inalámbrico fijo"),
    "dist_amarre_cable_km": ("nota", "conectividad", -1, "cables", "Distancia al amarre de cable submarino"),
    "amarres_cable_100km": ("nota", "conectividad", +1, "cables", "Amarres de cable a ≤ 100 km"),
    "cables_intl_amarre_cercano": ("nota", "conectividad", +1, "cables", "Cables internacionales del amarre cercano"),
    "pct_ftth_anio_anterior": ("contexto", None, 0, "banda_ancha", "Fibra del año anterior (repite pct_ftth)"),
    # ---------------------------------------------------------------- riesgo natural
    "pct_inundable_t100": ("nota", "riesgo", -1, "inundaciones",
                           "% inundable cada 100 años en 4 × 4 km alrededor del núcleo"),
    "pct_inundable_t500": ("nota", "riesgo", -1, "inundaciones", "% de suelo inundable cada 500 años"),
    "pga475_g": ("nota", "riesgo", -1, "riesgo_sismico", "Aceleración sísmica de cálculo (475 años)"),
    "ab_ncse02_g": ("nota", "riesgo", -1, "riesgo_sismico", "Aceleración básica de la norma sísmica NCSE-02"),
    "ncse02_listado": ("nota", "riesgo", -1, "riesgo_sismico", "Municipio en el listado de la NCSE-02"),
    "n_sismos_50km": ("nota", "riesgo", -1, "sismicidad", "Terremotos a ≤ 50 km"),
    "n_sismos_m4_50km": ("nota", "riesgo", -1, "sismicidad", "Terremotos de magnitud ≥ 4 a ≤ 50 km"),
    "mag_max_50km": ("nota", "riesgo", -1, "sismicidad", "Magnitud máxima a ≤ 50 km"),
    "dist_sismo_m4_km": ("nota", "riesgo", +1, "sismicidad", "Distancia al terremoto de magnitud ≥ 4 más cercano"),
    "ha_quemadas_10km_anual": ("nota", "riesgo", -1, "incendios", "Hectáreas quemadas al año a ≤ 10 km"),
    "n_incendios_10km": ("nota", "riesgo", -1, "incendios", "Incendios a ≤ 10 km"),
    "ha_quemadas": ("nota", "riesgo", -1, "incendios", "Hectáreas quemadas en el municipio"),
    "ha_quemadas_10km": ("nota", "riesgo", -1, "incendios", "Hectáreas quemadas a ≤ 10 km (total)"),
    "n_incendios": ("nota", "riesgo", -1, "incendios", "Incendios en el municipio"),
    "dist_bomberos_km": ("nota", "riesgo", -1, "osm", "Distancia al parque de bomberos"),
    "n_bomberos_30km": ("nota", "riesgo", +1, "osm", "Parques de bomberos a ≤ 30 km"),
    "k_ncse02": ("contexto", None, 0, "riesgo_sismico", "Coeficiente de la NCSE-02 (solo 2.631 municipios)"),
    # ---------------------------------------------------------------- suelo, coste y logística
    "valor_tasado_eur_m2": ("nota", "coste", -1, "vivienda", "Valor tasado (€/m², proxy del precio del suelo)"),
    "pendiente_media_pct": ("nota", "coste", -1, "topografia", "Pendiente media del terreno"),
    "altitud_m": ("contexto", None, 0, "topografia", "Altitud: su efecto ya está en el clima"),
    "dist_industrial_km": ("nota", "coste", -1, "osm", "Distancia a suelo industrial"),
    "n_industrial_10km": ("nota", "coste", +1, "osm", "Zonas industriales a ≤ 10 km"),
    "dist_espacio_protegido_km": ("nota", "coste", +1, "osm", "Distancia a un espacio protegido"),
    "n_espacios_protegidos_10km": ("nota", "coste", -1, "osm", "Espacios protegidos a ≤ 10 km"),
    "dist_autopista_km": ("nota", "coste", -1, "osm", "Distancia a autopista"),
    "dist_aeropuerto_km": ("nota", "coste", -1, "osm", "Distancia a aeropuerto"),
    "dist_puerto_km": ("nota", "coste", -1, "osm", "Distancia a puerto"),
    "puntuacion_regulatoria": ("nota", "coste", +1, "manual", "Facilidad regulatoria de la comunidad (1-5)"),
    "regulacion_provisional": ("contexto", None, 0, "manual", "La puntuación regulatoria es provisional"),
    # ---------------------------------------------------------------- talento (demografía, formación y empleo)
    "poblacion": ("nota", "talento", +1, "ine", "Población: más gente disponible para trabajar"),
    "crecimiento_poblacion_pct": ("nota", "talento", +1, "ine", "Crecimiento de la población desde 2015"),
    "pct_estudios_superiores": ("nota", "talento", +1, "ine_extra", "% con estudios superiores"),
    "pct_secundaria_2a_etapa": ("nota", "talento", +1, "ine_extra", "% con bachillerato o FP"),
    "pct_primaria_o_inferior": ("nota", "talento", -1, "ine_extra", "% con primaria o menos"),
    "pct_secundaria_1a_etapa": ("contexto", None, 0, "ine_extra", "% con ESO: complementa a los otros niveles"),
    "dist_universidades_km": ("nota", "talento", -1, "osm", "Distancia a la universidad más cercana"),
    "n_universidades_30km": ("nota", "talento", +1, "osm", "Universidades a ≤ 30 km"),
    "parados_medios_12m": ("nota", "talento", +1, "sepe", "Parados (12 meses): personas disponibles para contratar"),
    "tasa_paro_aprox_pct": ("nota", "talento", +1, "sepe", "Tasa de paro aproximada: mano de obra disponible"),
    "indice_envejecimiento": ("nota", "talento", -1, "ine_extra", "Índice de envejecimiento"),
    "pct_65_mas": ("nota", "talento", -1, "ine_extra", "% de 65 años o más"),
    "pct_80_mas": ("nota", "talento", -1, "ine_extra", "% de 80 años o más"),
    "pct_menores_15": ("nota", "talento", +1, "ine_extra", "% de menores de 15 años"),
    "var_pct_65_mas_pp": ("nota", "talento", -1, "ine_extra", "Envejecimiento en los últimos años (puntos)"),
    "pct_nacidos_otro_municipio_espana": ("nota", "talento", +1, "ine_movilidad",
                                          "% nacidos en otro municipio: capacidad de atraer gente"),
    "pct_nacidos_extranjero": ("nota", "talento", +1, "ine_movilidad", "% nacidos en el extranjero: atracción de talento"),
    "pct_ocupados_trabajan_mismo_municipio": ("modelo", None, 0, "ine_movilidad",
                                              "% que trabaja en su municipio: el sentido no es claro, lo usa el modelo"),
    "poblacion_2015": ("contexto", None, 0, "ine", "Población de 2015 (ya está en el crecimiento)"),
    # ---------------------------------------------------------------- economía local
    "renta_neta_persona": ("nota", "economia", +1, "ine_extra", "Renta neta por persona"),
    "renta_neta_hogar": ("nota", "economia", +1, "ine_extra", "Renta neta por hogar"),
    "renta_mediana_uc": ("nota", "economia", +1, "ine_extra", "Renta mediana por unidad de consumo"),
    "empresas_total": ("nota", "economia", +1, "ine_extra", "Empresas en el municipio"),
    "empresas_tic": ("nota", "economia", +1, "ine_extra", "Empresas TIC: clientes y proveedores"),
    "empresas_industria": ("nota", "economia", +1, "ine_extra", "Empresas industriales"),
    "pct_empresas_tic": ("nota", "economia", +1, "ine_extra", "% de empresas TIC"),
    "pct_empresas_industria": ("nota", "economia", +1, "ine_extra", "% de empresas industriales"),
    "var_empresas_5a_pct": ("nota", "economia", +1, "ine_extra", "Variación de empresas en 5 años"),
    "empresas_por_1000_hab": ("nota", "economia", +1, "ine_extra", "Empresas por 1.000 habitantes"),
    # ---------------------------------------------------------------- CPD existentes: comprobación
    "tiene_cpd_operativo": ("comprobacion", None, 0, "cpd_observatorio", "Hay un CPD operativo (lo que se comprueba)"),
    "n_cpd_operativos": ("comprobacion", None, 0, "cpd_observatorio", "CPD operativos en el municipio"),
    "mw_cpd_operativos": ("comprobacion", None, 0, "cpd_observatorio", "MW de CPD operativos"),
    "n_cpd_operativos_50km": ("comprobacion", None, 0, "cpd_observatorio", "CPD operativos a ≤ 50 km"),
    "mw_cpd_operativos_50km": ("comprobacion", None, 0, "cpd_observatorio", "MW de CPD a ≤ 50 km"),
    "dist_cpd_operativo_km": ("comprobacion", None, 0, "cpd_observatorio", "Distancia al CPD operativo más cercano"),
    "n_cpd_cartera": ("comprobacion", None, 0, "cpd_observatorio", "CPD en cartera (segunda comprobación)"),
    "mw_cpd_cartera": ("comprobacion", None, 0, "cpd_observatorio", "MW en cartera"),
    "n_cpd_cartera_50km": ("comprobacion", None, 0, "cpd_observatorio", "CPD en cartera a ≤ 50 km"),
    "mw_cpd_cartera_50km": ("comprobacion", None, 0, "cpd_observatorio", "MW en cartera a ≤ 50 km"),
    "n_hiperescala_50km": ("comprobacion", None, 0, "cpd_observatorio", "CPD de hiperescala a ≤ 50 km"),
    "n_fac_peeringdb_50km": ("comprobacion", None, 0, "peeringdb", "Centros de colocation a ≤ 50 km: son CPD, delatan la etiqueta"),
    # ---------------------------------------------------------------- identificación y metadatos
    **{c: ("contexto", None, 0, "ine", "Identificación del municipio") for c in
       ("ine", "municipio", "provincia", "ccaa", "cod_provincia", "cod_ccaa", "lat", "lon")},
    "anio_poblacion": ("contexto", None, 0, "ine", "Año del dato de población"),
    "anio_renta": ("contexto", None, 0, "ine_extra", "Año del dato de renta"),
    "anio_clima": ("contexto", None, 0, "openmeteo", "Año del dato de clima"),
    "periodo_paro": ("contexto", None, 0, "sepe", "Periodo del dato de paro"),
    "valor_tasado_origen": ("contexto", None, 0, "vivienda", "Nivel del dato de valor tasado (municipio o provincia)"),
    "nudo_ree_cercano": ("contexto", None, 0, "ree_capacidad", "Nombre del nudo cercano"),
    "amarre_cable_cercano": ("contexto", None, 0, "cables", "Nombre del amarre cercano"),
    "dist_punto_clima_km": ("contexto", None, 0, "nasa_power", "Distancia al punto de la rejilla de clima"),
}

# Fuentes descargadas que no son columnas de la tabla municipal: entran por el simulador.
FUENTES_COSTE = {
    "ree": "Precio horario de la electricidad: coste de operación y previsión (prevision_series)",
    "mibgas": "Precio del gas: previsión F5, contexto del precio eléctrico",
    "eurostat": "Precio de la electricidad y el gas para empresas: coste de operación",
    "ine_ipc": "IPC del agua: coste del agua y previsión F4",
    "ree_co2": "Factor de emisión por comunidad: emisiones del CPD y previsión F3",
    "nasa_power": "Clima mensual: previsiones de temperatura, lluvia, calor y humedad",
    "ine": "Padrón por año: previsión de población por municipio",
}

# Condiciones eliminatorias (para un proyecto concreto)
ESTRES_HIDRICO_MAX = 4.0        # Aqueduct: 4-5 = «extremadamente alto»
INUNDABLE_MAX_PCT = 50.0        # la mitad de los 4 × 4 km alrededor del núcleo inundable cada 100 años: condición
NOTA_VIABLE = 60.0              # nota global (percentil) para «viable»; ver la validación
NOTA_FLOJA = 25.0               # un bloque por debajo de esto es una condición a resolver


ORDEN_VEREDICTO = {"viable": 0, "viable con condiciones": 1, "no viable": 2}


def ordenar(tabla: pd.DataFrame, por_veredicto: bool = True) -> pd.DataFrame:
    """Orden del ranking: veredicto, nota global, nota bruta y, solo si todo empata, el código INE.

    La nota global es un percentil redondeado a un decimal, así que en lo alto de la lista
    varios municipios empatan en 100,0. La nota bruta (la media ponderada antes de pasarla a
    percentil) sí los separa; el INE solo decide si también coincide.
    """
    claves, sentido = ["nota_global", "nota_bruta", "ine"], [False, False, True]
    if por_veredicto and "veredicto_referencia" in tabla:
        tabla = tabla.assign(_v=tabla["veredicto_referencia"].map(ORDEN_VEREDICTO).fillna(3))
        claves, sentido = ["_v", *claves], [True, *sentido]
    return tabla.sort_values(claves, ascending=sentido, kind="mergesort").drop(columns="_v", errors="ignore")


def percentil(serie: pd.Series, sentido: int) -> pd.Series:
    """0-100, más es mejor; empates con rango medio; sin dato -> NaN."""
    serie = serie.astype(float)
    return 100 * serie.rank(pct=True, method="average", ascending=sentido > 0)


def variables_nota(variables: dict | None = None) -> dict[str, list[tuple[str, int]]]:
    """Variables que puntúan, por bloque. `variables` (una copia de VARIABLES) sirve para
    probar hipótesis en el análisis de sensibilidad sin cambiar la fórmula."""
    out: dict[str, list[tuple[str, int]]] = {b: [] for b in BLOQUES if b != "modelo"}
    for var, (papel, bloque, sentido, *_ ) in (VARIABLES if variables is None else variables).items():
        if papel in ("nota", "eliminatoria"):
            out.setdefault(bloque, []).append((var, sentido))
    return out


def cargar_tabla(gold: Path = WAREHOUSE_DIR) -> pd.DataFrame:
    """Une features, dash_municipios y la movilidad en una fila por municipio."""
    tabla = pd.read_parquet(gold / "features.parquet")
    tabla["ine"] = tabla["ine"].astype(str)
    for fichero in ("dash_municipios.parquet", "features_movilidad.parquet"):
        ruta = gold / fichero
        if not ruta.is_file():
            log.warning("Falta %s: sus variables quedan sin dato", fichero)
            continue
        extra = pd.read_parquet(ruta)
        extra["ine"] = extra["ine"].astype(str)
        nuevas = [c for c in extra.columns if c not in tabla.columns]
        tabla = tabla.merge(extra[["ine", *nuevas]], on="ine", how="left", validate="one_to_one")
    for c in tabla.columns:
        if tabla[c].dtype == bool:
            tabla[c] = tabla[c].astype(float)
    return tabla


def puntuacion_modelo(tabla: pd.DataFrame, gold: Path = WAREHOUSE_DIR) -> pd.Series | None:
    """Puntuación del CatBoost de Yixin fuera de muestra (cada provincia con un modelo que no la ha visto).

    Fuera de muestra para que la validación con los CPD existentes no sea circular.
    """
    try:
        from src.models import catboost_yixin as cb
        from src.models import split
    except Exception as e:  # noqa: BLE001 - sin CatBoost la fórmula sigue sin este bloque
        log.warning("Sin CatBoost (%s): el bloque «modelo» queda fuera", e)
        return None
    df = split.cargar_modelo().reset_index(drop=True)
    df["ine"] = df["ine"].astype(str)
    mov = gold / "features_movilidad.parquet"
    if mov.is_file():
        df = cb.unir_movilidad(df, mov)
    x = df.drop(columns=[*split.FUGA, *split.NO_PREDICTORAS, split.ETIQUETA], errors="ignore")
    x = x.select_dtypes(include=["number", "bool"])
    y = df[split.ETIQUETA].astype(int)
    # Los 5 grupos de provincias fijos de split.py (docs/modelo/particion_municipios.csv): así la
    # puntuación es la misma en cualquier ordenador, sea cual sea la versión de scikit-learn.
    pliegue = split.pliegues(df)
    oof = np.full(len(df), np.nan)
    for k in np.unique(pliegue):
        ent, ev = pliegue != k, pliegue == k
        modelo = cb._ajustar(x[ent], y[ent], {"depth": 4, "auto_class_weights": None})
        oof[ev] = cb._puntuacion(modelo, x[ev])
    return pd.Series(oof, index=df["ine"]).reindex(tabla["ine"]).to_numpy()


def calcular(tabla: pd.DataFrame, modelo: np.ndarray | None = None, pesos: dict | None = None,
             variables: dict | None = None) -> pd.DataFrame:
    """Notas por bloque (0-100), nota global (percentil 0-100), fortaleza, debilidad y datos que faltan.

    `pesos` y `variables` solo se pasan en el análisis de sensibilidad (comprobar_viabilidad):
    por defecto se usan PESOS y VARIABLES, que no se modifican.
    """
    pesos = dict(PESOS if pesos is None else pesos)
    out = pd.DataFrame({"ine": tabla["ine"].astype(str).to_numpy()})
    faltan = np.zeros(len(tabla), dtype=int)
    usadas = 0
    por_bloque = variables_nota(variables)
    for bloque, variables in por_bloque.items():
        cols = []
        for var, sentido in variables:
            if var not in tabla:
                log.warning("Falta la variable %s (%s)", var, bloque)
                continue
            p = percentil(tabla[var], sentido).to_numpy()
            faltan += np.isnan(p)
            cols.append(np.where(np.isnan(p), 50.0, p))
            usadas += 1
        out[f"nota_{bloque}"] = np.mean(cols, axis=0) if cols else np.nan
    if modelo is not None and np.isfinite(modelo).any():
        out["nota_modelo"] = percentil(pd.Series(modelo), +1).fillna(50).to_numpy()
        usadas += 1
    else:
        pesos.pop("modelo", None)
    orden = [*BLOQUES, *[b for b in por_bloque if b not in BLOQUES]]
    bloques = [b for b in orden if f"nota_{b}" in out and b in pesos]
    w = np.array([pesos[b] for b in bloques], float)
    bruta = out[[f"nota_{b}" for b in bloques]].to_numpy() @ w / w.sum()
    out["nota_bruta"] = bruta
    out["nota_global"] = percentil(pd.Series(bruta), +1).round(1).to_numpy()
    notas = out[[f"nota_{b}" for b in bloques if b != "modelo"]]
    out["fortaleza"] = notas.idxmax(axis=1).str.removeprefix("nota_")
    out["debilidad"] = notas.idxmin(axis=1).str.removeprefix("nota_")
    out["datos_faltantes"] = faltan
    out.attrs["variables_usadas"] = usadas
    return out


def eliminatorias(fila: dict, potencia_mw: float, refrigeracion: str = "aire") -> list[str]:
    """Condiciones que hacen el proyecto no viable en ese municipio (lista vacía si pasa todas)."""
    fallos = []
    mw = fila.get("mw_libres_max_50km")
    if mw is None or (isinstance(mw, float) and np.isnan(mw)):
        fallos.append("sin dato de capacidad eléctrica a ≤ 50 km")
    elif mw < potencia_mw:
        fallos.append(f"la red no tiene capacidad: {mw:.0f} MW libres a ≤ 50 km y el CPD necesita {potencia_mw:.0f} MW")
    bws = fila.get("bws_score")
    if refrigeracion == "agua" and bws is not None and not np.isnan(bws) and bws >= ESTRES_HIDRICO_MAX:
        fallos.append(f"refrigeración por agua con estrés hídrico extremo ({bws:.1f} de 5)")
    return fallos


def condiciones_terreno(fila: dict) -> list[str]:
    """Problemas que no descartan el municipio pero obligan a elegir bien la parcela.

    La inundación se mide en 4 × 4 km alrededor del núcleo (src/ingest/inundaciones.py), no en
    todo el término municipal: un municipio grande como Zaragoza tiene suelo fuera de esa zona.
    """
    inund = fila.get("pct_inundable_t100")
    if inund is not None and not np.isnan(inund) and inund >= INUNDABLE_MAX_PCT:
        return [f"el {inund:.0f} % del entorno del núcleo es inundable cada 100 años: "
                "hay que buscar parcela fuera de la zona inundable"]
    return []


def veredicto(nota_global: float, fallos: list[str], van_optimista: float | None = None,
              van_pesimista: float | None = None, notas: dict | None = None,
              otras_condiciones: list[str] | None = None) -> dict:
    """Junta las tres capas en un veredicto con sus motivos y avisos.

    El escenario pesimista del retorno es muy duro (sale negativo en casi todos los
    municipios), así que no decide: se avisa. Decide el optimista: si ni así se
    recupera la inversión, el proyecto no es viable ahí.
    """
    avisos = []
    if van_pesimista is not None and van_pesimista < 0:
        avisos.append(f"en el escenario pesimista el VAN es negativo ({van_pesimista / 1e6:.0f} M€)")
    if van_optimista is None:
        avisos.append("la economía depende del proyecto: se calcula en el simulador")
    if fallos:
        return {"veredicto": "no viable", "motivos": fallos, "avisos": avisos}
    if van_optimista is not None and van_optimista < 0:
        return {"veredicto": "no viable", "avisos": avisos,
                "motivos": [f"el VAN es negativo incluso en el escenario optimista ({van_optimista / 1e6:.0f} M€)"]}
    condiciones = list(otras_condiciones or [])
    if nota_global < NOTA_VIABLE:
        condiciones.append(f"nota global {nota_global:.0f}: mejor que el {nota_global:.0f} % de municipios, "
                           f"por debajo de {NOTA_VIABLE:.0f}")
    for b, v in (notas or {}).items():
        if v is not None and v < NOTA_FLOJA and b != "modelo":
            condiciones.append(f"{BLOQUES.get(b, b).lower()} flojo (nota {v:.0f})")
    if condiciones:
        return {"veredicto": "viable con condiciones", "motivos": condiciones, "avisos": avisos}
    return {"veredicto": "viable", "motivos": [f"nota global {nota_global:.0f} y ningún bloque flojo"],
            "avisos": avisos}


def evaluar_proyecto(fila: dict, simulacion: dict, potencia_mw: float, refrigeracion: str) -> dict:
    """Veredicto para el simulador: fila de resultados.json (con razones e índice) y su simulación."""
    razones = fila.get("razones", {})
    datos = {"mw_libres_max_50km": razones.get("energia", {}).get("mw_libres_max_50km"),
             "bws_score": razones.get("agua", {}).get("bws_score"),
             "pct_inundable_t100": razones.get("riesgo", {}).get("pct_inundable_t100")}
    datos = {k: (np.nan if v is None else float(v)) for k, v in datos.items()}
    ret = simulacion.get("retorno") or {}
    van_opt = (ret.get("optimista") or {}).get("van")
    van_pes = (ret.get("pesimista") or {}).get("van")
    # La nota y los bloques salen de la fórmula (export_resultados añade «formula» a cada municipio);
    # si no está, se usa el índice y las notas del ranking que se haya publicado.
    formula = fila.get("formula") or {}
    nota = formula.get("nota_global", fila.get("indice"))
    notas = formula.get("bloques") or fila.get("puntuaciones")
    v = veredicto(float(nota) if nota is not None else 0.0, eliminatorias(datos, potencia_mw, refrigeracion),
                  van_opt, van_pes, notas, condiciones_terreno(datos))
    v["nota_global"] = nota
    v["nota_bruta"] = formula.get("nota_bruta")
    v["puesto_referencia"] = formula.get("puesto")
    return v


def validar(notas: pd.DataFrame, tabla: pd.DataFrame) -> dict:
    """¿Los municipios con CPD operativo o en cartera salen arriba? (nada de esto se usó para puntuar)."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    t = tabla.set_index("ine").reindex(notas["ine"])
    salida = {}
    grupos = {"cpd_operativo": t["tiene_cpd_operativo"].fillna(0).to_numpy() > 0,
              "cartera_sin_operativo": (t["n_cpd_cartera"].fillna(0).to_numpy() > 0)
              & (t["tiene_cpd_operativo"].fillna(0).to_numpy() == 0)}
    for nombre, y in grupos.items():
        mask = np.ones(len(y), bool) if nombre == "cpd_operativo" else t["tiene_cpd_operativo"].fillna(0).to_numpy() == 0
        r = {"positivos": int(y[mask].sum())}
        for col in ["nota_global", *[c for c in notas if c.startswith("nota_") and c not in ("nota_global", "nota_bruta")]]:
            s = notas[col].to_numpy()[mask]
            r[col] = {"roc_auc": round(float(roc_auc_score(y[mask], s)), 3),
                      "pr_auc": round(float(average_precision_score(y[mask], s)), 4)}
        pob = t["poblacion"].fillna(0).to_numpy()[mask]
        r["referencia_poblacion"] = {"roc_auc": round(float(roc_auc_score(y[mask], pob)), 3),
                                     "pr_auc": round(float(average_precision_score(y[mask], pob)), 4)}
        g = notas["nota_global"].to_numpy()[mask]
        r["mediana_nota_global"] = float(np.median(g[y[mask]]))
        r["pct_con_nota_viable"] = round(100 * float((g[y[mask]] >= NOTA_VIABLE).mean()), 1)
        salida[nombre] = r
    salida["pct_municipios_con_nota_viable"] = round(100 * float((notas["nota_global"] >= NOTA_VIABLE).mean()), 1)
    return salida


def run(gold: Path = WAREHOUSE_DIR, potencia_mw: float = 26.0, refrigeracion: str = "aire",
        con_modelo: bool = True) -> pd.DataFrame:
    """Tabla de viabilidad para un CPD de referencia (20 MW IT × PUE 1,3 = 26 MW, refrigeración por aire).

    El veredicto económico (VAN) depende del proyecto: lo añade el simulador (escenarios.evaluar),
    que llama a `evaluar_proyecto` con su simulación.
    """
    tabla = cargar_tabla(gold)
    modelo = puntuacion_modelo(tabla, gold) if con_modelo else None
    notas = calcular(tabla, modelo)
    base = tabla.set_index("ine")
    filas = []
    for r in notas.itertuples(index=False):
        fila = base.loc[r.ine].to_dict()
        fallos = eliminatorias(fila, potencia_mw, refrigeracion)
        bloques = {b: getattr(r, f"nota_{b}", None) for b in BLOQUES if hasattr(r, f"nota_{b}")}
        v = veredicto(r.nota_global, fallos, notas=bloques, otras_condiciones=condiciones_terreno(fila))
        filas.append({"ine": r.ine, "veredicto_referencia": v["veredicto"], "motivos": " · ".join(v["motivos"]),
                      "avisos": " · ".join(v["avisos"]), "eliminatorias": len(fallos)})
    out = notas.merge(pd.DataFrame(filas), on="ine")
    out = tabla[["ine", "municipio", "provincia", "ccaa", "lat", "lon"]].merge(out, on="ine")
    out["potencia_referencia_mw"] = potencia_mw
    out.to_parquet(gold / SALIDA.name, index=False)
    log.info("viabilidad: %d municipios, %d variables en la nota -> %s", len(out),
             notas.attrs["variables_usadas"], SALIDA.name)
    # tabla del contrato de la web (resultados_municipio.parquet)
    from src.resultados import contrato
    web = out.copy()
    web["fuente"] = FUENTE
    web["indice"] = web["nota_global"]
    web = ordenar(web, por_veredicto=False)
    web["puesto"] = range(1, len(web) + 1)
    criterios = set(contrato.CRITERIOS)
    for col in ("fortaleza", "debilidad"):
        notas_c = web[[f"nota_{c}" for c in contrato.CRITERIOS]]
        web[col] = (notas_c.idxmax(axis=1) if col == "fortaleza" else notas_c.idxmin(axis=1)).str.removeprefix("nota_")
        assert set(web[col]) <= criterios
    contrato.guardar(web, gold / contrato.RUTA.name)
    VALIDACION.parent.mkdir(parents=True, exist_ok=True)
    val = validar(notas, tabla)
    val["variables_en_la_nota"] = notas.attrs["variables_usadas"]
    val["veredictos_referencia"] = out["veredicto_referencia"].value_counts().to_dict()
    VALIDACION.write_text(json.dumps(val, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


PAPELES = {"nota": "puntúa en su bloque", "eliminatoria": "puntúa y puede descartar el proyecto",
           "modelo": "la usa el modelo CatBoost", "contexto": "se enseña, no puntúa",
           "comprobacion": "sirve para comprobar la fórmula"}


def documentar(ruta: Path = ROOT_DIR / "docs" / "viabilidad" / "variables.md") -> Path:
    """Escribe la tabla de todas las variables y fuentes con su papel (se genera desde VARIABLES)."""
    from collections import Counter
    sentido = {1: "más es mejor", -1: "menos es mejor", 0: "—"}
    out = ["# Variables de la fórmula de viabilidad", "",
           "Generado con `python -m src.models.viabilidad --documentar` a partir de `VARIABLES` en",
           "`src/models/viabilidad.py`. Cada dato descargado tiene un papel en la decisión.", ""]
    cuenta = Counter(p for p, *_ in VARIABLES.values())
    out += ["| Papel | Variables | Qué significa |", "|---|---|---|"]
    out += [f"| {p} | {cuenta.get(p, 0)} | {d} |" for p, d in PAPELES.items()]
    out += ["", "## Por fuente descargada", "", "| Fuente | Variables | Papeles |", "|---|---|---|"]
    por_fuente: dict[str, list] = {}
    for var, (papel, *_r, fuente, _d) in VARIABLES.items():
        por_fuente.setdefault(fuente, []).append(papel)
    for fuente in sorted(set(por_fuente) | set(FUENTES_COSTE)):
        papeles = Counter(por_fuente.get(fuente, []))
        texto = ", ".join(f"{n} {p}" for p, n in papeles.most_common())
        if fuente in FUENTES_COSTE:
            texto = (texto + "; " if texto else "") + "simulador: " + FUENTES_COSTE[fuente]
        out.append(f"| {fuente} | {len(por_fuente.get(fuente, []))} | {texto} |")
    for bloque, nombre in BLOQUES.items():
        if bloque == "modelo":
            continue
        out += ["", f"## {nombre} (peso {PESOS[bloque]:g})", "", "| Variable | Papel | Sentido | Fuente | Qué es |",
                "|---|---|---|---|---|"]
        for var, (papel, b, sgn, fuente, desc) in VARIABLES.items():
            if b == bloque:
                out.append(f"| `{var}` | {papel} | {sentido[sgn]} | {fuente} | {desc} |")
    out += ["", f"## {BLOQUES['modelo']} (peso {PESOS['modelo']:g})", "",
            "Puntuación fuera de muestra del CatBoost con movilidad (107 variables de `features_modelo` y",
            "la movilidad del INE): cada provincia se puntúa con un modelo que no la ha visto.", ""]
    for papel in ("modelo", "contexto", "comprobacion"):
        out += ["", f"## Papel: {papel} ({PAPELES[papel]})", "", "| Variable | Fuente | Por qué |", "|---|---|---|"]
        out += [f"| `{v}` | {f} | {d} |" for v, (p, _b, _s, f, d) in VARIABLES.items() if p == papel]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(out) + "\n", encoding="utf-8")
    return ruta


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--potencia", type=float, default=26.0, help="MW totales del CPD de referencia")
    ap.add_argument("--refrigeracion", default="aire", choices=["aire", "agua", "liquida"])
    ap.add_argument("--sin-modelo", action="store_true", help="sin el bloque de CatBoost")
    ap.add_argument("--documentar", action="store_true", help="solo escribe docs/viabilidad/variables.md")
    a = ap.parse_args(argv)
    if a.documentar:
        print(documentar())
        return
    out = run(potencia_mw=a.potencia, refrigeracion=a.refrigeracion, con_modelo=not a.sin_modelo)
    print(out["veredicto_referencia"].value_counts().to_string())
    print(json.dumps(json.loads(VALIDACION.read_text(encoding="utf-8")), ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
