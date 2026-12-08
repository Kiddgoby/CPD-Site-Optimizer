# Variables de la fórmula de viabilidad

Generado con `python -m src.models.viabilidad --documentar` a partir de `VARIABLES` en
`src/models/viabilidad.py`. Cada dato descargado tiene un papel en la decisión.

| Papel | Variables | Qué significa |
|---|---|---|
| nota | 103 | puntúa en su bloque |
| eliminatoria | 2 | puntúa y puede descartar el proyecto |
| modelo | 1 | la usa el modelo CatBoost |
| contexto | 26 | se enseña, no puntúa |
| comprobacion | 12 | sirve para comprobar la fórmula |

## Por fuente descargada

| Fuente | Variables | Papeles |
|---|---|---|
| aqueduct | 7 | 3 nota, 3 contexto, 1 eliminatoria |
| banda_ancha | 8 | 7 nota, 1 contexto |
| cables | 4 | 3 nota, 1 contexto |
| cpd_observatorio | 11 | 11 comprobacion |
| eurostat | 0 | simulador: Precio de la electricidad y el gas para empresas: coste de operación |
| hidrografia | 3 | 3 nota |
| incendios | 5 | 5 nota |
| ine | 12 | 10 contexto, 2 nota; simulador: Padrón por año: previsión de población por municipio |
| ine_extra | 20 | 18 nota, 2 contexto |
| ine_ipc | 0 | simulador: IPC del agua: coste del agua y previsión F4 |
| ine_movilidad | 3 | 2 nota, 1 modelo |
| inundaciones | 2 | 2 nota |
| manual | 2 | 1 nota, 1 contexto |
| mibgas | 0 | simulador: Precio del gas: previsión F5, contexto del precio eléctrico |
| nasa_power | 16 | 14 nota, 2 contexto; simulador: Clima mensual: previsiones de temperatura, lluvia, calor y humedad |
| openmeteo | 8 | 7 nota, 1 contexto |
| osm | 16 | 16 nota |
| peeringdb | 2 | 1 nota, 1 comprobacion |
| ree | 1 | 1 nota; simulador: Precio horario de la electricidad: coste de operación y previsión (prevision_series) |
| ree_capacidad | 8 | 6 nota, 1 eliminatoria, 1 contexto |
| ree_co2 | 1 | 1 nota; simulador: Factor de emisión por comunidad: emisiones del CPD y previsión F3 |
| riesgo_sismico | 4 | 3 nota, 1 contexto |
| sepe | 3 | 2 nota, 1 contexto |
| sismicidad | 4 | 4 nota |
| topografia | 2 | 1 nota, 1 contexto |
| vivienda | 2 | 1 nota, 1 contexto |

## Energía (peso 2)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `mw_libres_max_50km` | eliminatoria | más es mejor | ree_capacidad | MW libres en el mejor nudo a ≤ 50 km |
| `mw_libres_max_25km` | nota | más es mejor | ree_capacidad | MW libres en el mejor nudo a ≤ 25 km |
| `mw_libres_nudo_cercano` | nota | más es mejor | ree_capacidad | MW libres en el nudo más cercano |
| `dist_nudo_ree_km` | nota | menos es mejor | ree_capacidad | Distancia al nudo de la red de transporte |
| `dist_nudo_50mw_km` | nota | menos es mejor | ree_capacidad | Distancia a un nudo con 50 MW libres |
| `dist_nudo_100mw_km` | nota | menos es mejor | ree_capacidad | Distancia a un nudo con 100 MW libres |
| `nudo_cercano_en_concurso` | nota | menos es mejor | ree_capacidad | El nudo cercano está en concurso de acceso |
| `dist_subestacion_km` | nota | menos es mejor | osm | Distancia a la subestación más cercana |
| `n_subestaciones_25km` | nota | más es mejor | osm | Subestaciones a ≤ 25 km |
| `dist_central_km` | nota | menos es mejor | osm | Distancia a la central más cercana |
| `n_centrales_50km` | nota | más es mejor | osm | Centrales a ≤ 50 km |
| `n_centrales_renovables_50km` | nota | más es mejor | osm | Centrales renovables a ≤ 50 km |
| `pct_generacion_sin_emisiones` | nota | más es mejor | ree | % de generación sin emisiones de la comunidad |
| `co2_kg_mwh` | nota | menos es mejor | ree_co2 | kg de CO2 por MWh de la comunidad |

## Refrigeración y clima (peso 1.5)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `dias_tmedia_menor_18_anual` | nota | más es mejor | nasa_power | Días al año aptos para enfriar con aire (30 años) |
| `dias_tmedia_menor_18` | nota | más es mejor | openmeteo | Días aptos para enfriar con aire (último año) |
| `temp_media_30a_c` | nota | menos es mejor | nasa_power | Temperatura media de 30 años |
| `temp_media_anual_c` | nota | menos es mejor | openmeteo | Temperatura media del último año |
| `temp_max_anual_c` | nota | menos es mejor | openmeteo | Máxima del último año |
| `tmax_record_c` | nota | menos es mejor | nasa_power | Máxima récord |
| `dias_tmax_mayor_30_anual` | nota | menos es mejor | nasa_power | Días al año de más de 30 °C |
| `dias_tmax_mayor_30` | nota | menos es mejor | openmeteo | Días de más de 30 °C (último año) |
| `dias_tmax_mayor_35_anual` | nota | menos es mejor | nasa_power | Días al año de calor extremo (> 35 °C) |
| `noches_tropicales_anual` | nota | menos es mejor | nasa_power | Noches tropicales al año |
| `tendencia_temp_c_decada` | nota | menos es mejor | nasa_power | Calentamiento por década |
| `humedad_media_30a_pct` | nota | menos es mejor | nasa_power | Humedad relativa media (30 años) |
| `humedad_media_pct` | nota | menos es mejor | openmeteo | Humedad relativa media (último año) |
| `viento_medio_30a_ms` | nota | más es mejor | nasa_power | Viento medio (30 años): ayuda a disipar calor |
| `viento_medio_kmh` | nota | más es mejor | openmeteo | Viento medio (último año) |

## Agua (peso 1.5)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `bws_score` | eliminatoria | menos es mejor | aqueduct | Estrés hídrico de referencia (0-5) |
| `bws_raw` | nota | menos es mejor | aqueduct | Estrés hídrico: extracción ÷ recurso |
| `drr_score` | nota | menos es mejor | aqueduct | Riesgo de sequía (0-5) |
| `riesgo_hidrico_score` | nota | menos es mejor | aqueduct | Riesgo hídrico global (0-5) |
| `pct_meses_sequia_spi12` | nota | menos es mejor | nasa_power | % de meses en sequía (SPI-12) |
| `max_meses_seguidos_sequia` | nota | menos es mejor | nasa_power | Sequía más larga (meses seguidos) |
| `spi12_minimo` | nota | más es mejor | nasa_power | Peor sequía registrada (SPI-12 mínimo) |
| `indice_aridez` | nota | más es mejor | nasa_power | Índice de aridez (lluvia ÷ evaporación): más es más húmedo |
| `precipitacion_media_anual_mm` | nota | más es mejor | nasa_power | Lluvia media anual (30 años) |
| `precipitacion_anual_mm` | nota | más es mejor | openmeteo | Lluvia del último año |
| `dist_embalse_km` | nota | menos es mejor | hidrografia | Distancia al embalse más cercano |
| `n_embalses_30km` | nota | más es mejor | hidrografia | Embalses a ≤ 30 km |
| `dist_rio_principal_km` | nota | menos es mejor | hidrografia | Distancia a un río principal |

## Conectividad (peso 1.5)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `dist_ix_km` | nota | menos es mejor | peeringdb | Distancia al punto neutro de Internet |
| `pct_ftth` | nota | más es mejor | banda_ancha | % de hogares con fibra |
| `pct_1gbps` | nota | más es mejor | banda_ancha | % con 1 Gbps |
| `pct_100mbps` | nota | más es mejor | banda_ancha | % con 100 Mbps |
| `pct_5g` | nota | más es mejor | banda_ancha | % de cobertura 5G |
| `pct_5g_3_5ghz` | nota | más es mejor | banda_ancha | % de 5G en 3,5 GHz |
| `pct_4g` | nota | más es mejor | banda_ancha | % de cobertura 4G |
| `pct_inalambrico_fijo` | nota | más es mejor | banda_ancha | % con acceso inalámbrico fijo |
| `dist_amarre_cable_km` | nota | menos es mejor | cables | Distancia al amarre de cable submarino |
| `amarres_cable_100km` | nota | más es mejor | cables | Amarres de cable a ≤ 100 km |
| `cables_intl_amarre_cercano` | nota | más es mejor | cables | Cables internacionales del amarre cercano |

## Riesgo natural (peso 1)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `pct_inundable_t100` | nota | menos es mejor | inundaciones | % inundable cada 100 años en 4 × 4 km alrededor del núcleo |
| `pct_inundable_t500` | nota | menos es mejor | inundaciones | % de suelo inundable cada 500 años |
| `pga475_g` | nota | menos es mejor | riesgo_sismico | Aceleración sísmica de cálculo (475 años) |
| `ab_ncse02_g` | nota | menos es mejor | riesgo_sismico | Aceleración básica de la norma sísmica NCSE-02 |
| `ncse02_listado` | nota | menos es mejor | riesgo_sismico | Municipio en el listado de la NCSE-02 |
| `n_sismos_50km` | nota | menos es mejor | sismicidad | Terremotos a ≤ 50 km |
| `n_sismos_m4_50km` | nota | menos es mejor | sismicidad | Terremotos de magnitud ≥ 4 a ≤ 50 km |
| `mag_max_50km` | nota | menos es mejor | sismicidad | Magnitud máxima a ≤ 50 km |
| `dist_sismo_m4_km` | nota | más es mejor | sismicidad | Distancia al terremoto de magnitud ≥ 4 más cercano |
| `ha_quemadas_10km_anual` | nota | menos es mejor | incendios | Hectáreas quemadas al año a ≤ 10 km |
| `n_incendios_10km` | nota | menos es mejor | incendios | Incendios a ≤ 10 km |
| `ha_quemadas` | nota | menos es mejor | incendios | Hectáreas quemadas en el municipio |
| `ha_quemadas_10km` | nota | menos es mejor | incendios | Hectáreas quemadas a ≤ 10 km (total) |
| `n_incendios` | nota | menos es mejor | incendios | Incendios en el municipio |
| `dist_bomberos_km` | nota | menos es mejor | osm | Distancia al parque de bomberos |
| `n_bomberos_30km` | nota | más es mejor | osm | Parques de bomberos a ≤ 30 km |

## Suelo, coste y logística (peso 1)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `valor_tasado_eur_m2` | nota | menos es mejor | vivienda | Valor tasado (€/m², proxy del precio del suelo) |
| `pendiente_media_pct` | nota | menos es mejor | topografia | Pendiente media del terreno |
| `dist_industrial_km` | nota | menos es mejor | osm | Distancia a suelo industrial |
| `n_industrial_10km` | nota | más es mejor | osm | Zonas industriales a ≤ 10 km |
| `dist_espacio_protegido_km` | nota | más es mejor | osm | Distancia a un espacio protegido |
| `n_espacios_protegidos_10km` | nota | menos es mejor | osm | Espacios protegidos a ≤ 10 km |
| `dist_autopista_km` | nota | menos es mejor | osm | Distancia a autopista |
| `dist_aeropuerto_km` | nota | menos es mejor | osm | Distancia a aeropuerto |
| `dist_puerto_km` | nota | menos es mejor | osm | Distancia a puerto |
| `puntuacion_regulatoria` | nota | más es mejor | manual | Facilidad regulatoria de la comunidad (1-5) |

## Población, formación y empleo (peso 1)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `poblacion` | nota | más es mejor | ine | Población: más gente disponible para trabajar |
| `crecimiento_poblacion_pct` | nota | más es mejor | ine | Crecimiento de la población desde 2015 |
| `pct_estudios_superiores` | nota | más es mejor | ine_extra | % con estudios superiores |
| `pct_secundaria_2a_etapa` | nota | más es mejor | ine_extra | % con bachillerato o FP |
| `pct_primaria_o_inferior` | nota | menos es mejor | ine_extra | % con primaria o menos |
| `dist_universidades_km` | nota | menos es mejor | osm | Distancia a la universidad más cercana |
| `n_universidades_30km` | nota | más es mejor | osm | Universidades a ≤ 30 km |
| `parados_medios_12m` | nota | más es mejor | sepe | Parados (12 meses): personas disponibles para contratar |
| `tasa_paro_aprox_pct` | nota | más es mejor | sepe | Tasa de paro aproximada: mano de obra disponible |
| `indice_envejecimiento` | nota | menos es mejor | ine_extra | Índice de envejecimiento |
| `pct_65_mas` | nota | menos es mejor | ine_extra | % de 65 años o más |
| `pct_80_mas` | nota | menos es mejor | ine_extra | % de 80 años o más |
| `pct_menores_15` | nota | más es mejor | ine_extra | % de menores de 15 años |
| `var_pct_65_mas_pp` | nota | menos es mejor | ine_extra | Envejecimiento en los últimos años (puntos) |
| `pct_nacidos_otro_municipio_espana` | nota | más es mejor | ine_movilidad | % nacidos en otro municipio: capacidad de atraer gente |
| `pct_nacidos_extranjero` | nota | más es mejor | ine_movilidad | % nacidos en el extranjero: atracción de talento |

## Economía local (peso 0.5)

| Variable | Papel | Sentido | Fuente | Qué es |
|---|---|---|---|---|
| `renta_neta_persona` | nota | más es mejor | ine_extra | Renta neta por persona |
| `renta_neta_hogar` | nota | más es mejor | ine_extra | Renta neta por hogar |
| `renta_mediana_uc` | nota | más es mejor | ine_extra | Renta mediana por unidad de consumo |
| `empresas_total` | nota | más es mejor | ine_extra | Empresas en el municipio |
| `empresas_tic` | nota | más es mejor | ine_extra | Empresas TIC: clientes y proveedores |
| `empresas_industria` | nota | más es mejor | ine_extra | Empresas industriales |
| `pct_empresas_tic` | nota | más es mejor | ine_extra | % de empresas TIC |
| `pct_empresas_industria` | nota | más es mejor | ine_extra | % de empresas industriales |
| `var_empresas_5a_pct` | nota | más es mejor | ine_extra | Variación de empresas en 5 años |
| `empresas_por_1000_hab` | nota | más es mejor | ine_extra | Empresas por 1.000 habitantes |

## Patrón de los CPD existentes (CatBoost) (peso 1)

Puntuación fuera de muestra del CatBoost con movilidad (107 variables de `features_modelo` y
la movilidad del INE): cada provincia se puntúa con un modelo que no la ha visto.


## Papel: modelo (la usa el modelo CatBoost)

| Variable | Fuente | Por qué |
|---|---|---|
| `pct_ocupados_trabajan_mismo_municipio` | ine_movilidad | % que trabaja en su municipio: el sentido no es claro, lo usa el modelo |

## Papel: contexto (se enseña, no puntúa)

| Variable | Fuente | Por qué |
|---|---|---|
| `tmin_record_c` | nasa_power | Mínima récord: el frío no es un problema para un CPD |
| `bws_cat` | aqueduct | Categoría de estrés hídrico (repite bws_score) |
| `drr_cat` | aqueduct | Categoría de sequía (repite drr_score) |
| `riesgo_hidrico_cat` | aqueduct | Categoría de riesgo hídrico (repite el score) |
| `pct_ftth_anio_anterior` | banda_ancha | Fibra del año anterior (repite pct_ftth) |
| `k_ncse02` | riesgo_sismico | Coeficiente de la NCSE-02 (solo 2.631 municipios) |
| `altitud_m` | topografia | Altitud: su efecto ya está en el clima |
| `regulacion_provisional` | manual | La puntuación regulatoria es provisional |
| `pct_secundaria_1a_etapa` | ine_extra | % con ESO: complementa a los otros niveles |
| `poblacion_2015` | ine | Población de 2015 (ya está en el crecimiento) |
| `ine` | ine | Identificación del municipio |
| `municipio` | ine | Identificación del municipio |
| `provincia` | ine | Identificación del municipio |
| `ccaa` | ine | Identificación del municipio |
| `cod_provincia` | ine | Identificación del municipio |
| `cod_ccaa` | ine | Identificación del municipio |
| `lat` | ine | Identificación del municipio |
| `lon` | ine | Identificación del municipio |
| `anio_poblacion` | ine | Año del dato de población |
| `anio_renta` | ine_extra | Año del dato de renta |
| `anio_clima` | openmeteo | Año del dato de clima |
| `periodo_paro` | sepe | Periodo del dato de paro |
| `valor_tasado_origen` | vivienda | Nivel del dato de valor tasado (municipio o provincia) |
| `nudo_ree_cercano` | ree_capacidad | Nombre del nudo cercano |
| `amarre_cable_cercano` | cables | Nombre del amarre cercano |
| `dist_punto_clima_km` | nasa_power | Distancia al punto de la rejilla de clima |

## Papel: comprobacion (sirve para comprobar la fórmula)

| Variable | Fuente | Por qué |
|---|---|---|
| `tiene_cpd_operativo` | cpd_observatorio | Hay un CPD operativo (lo que se comprueba) |
| `n_cpd_operativos` | cpd_observatorio | CPD operativos en el municipio |
| `mw_cpd_operativos` | cpd_observatorio | MW de CPD operativos |
| `n_cpd_operativos_50km` | cpd_observatorio | CPD operativos a ≤ 50 km |
| `mw_cpd_operativos_50km` | cpd_observatorio | MW de CPD a ≤ 50 km |
| `dist_cpd_operativo_km` | cpd_observatorio | Distancia al CPD operativo más cercano |
| `n_cpd_cartera` | cpd_observatorio | CPD en cartera (segunda comprobación) |
| `mw_cpd_cartera` | cpd_observatorio | MW en cartera |
| `n_cpd_cartera_50km` | cpd_observatorio | CPD en cartera a ≤ 50 km |
| `mw_cpd_cartera_50km` | cpd_observatorio | MW en cartera a ≤ 50 km |
| `n_hiperescala_50km` | cpd_observatorio | CPD de hiperescala a ≤ 50 km |
| `n_fac_peeringdb_50km` | peeringdb | Centros de colocation a ≤ 50 km: son CPD, delatan la etiqueta |
