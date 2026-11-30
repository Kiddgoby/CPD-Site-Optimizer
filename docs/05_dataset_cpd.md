# 05 · Dataset de CPD de España (`cpd_caracteristicas`)

Una fila por CPD con sus características y las variables de su municipio y su comunidad autónoma. Lo genera `python -m src.warehouse.cpd_caracteristicas` (lee solo silver) en `data/gold/cpd_caracteristicas.parquet` y `.csv` (separador `;`, coma decimal).

- CPD: **278** · variables: **170**
- Por estado: operativo 195, planificado 57, en_construccion 26
- Por tipo: colocation 169, hiperescala 54, publico 21, on_premise 17, desconocido 15, edge 1, publico / on premise 1
- Con potencia IT publicada: 101 (36%); suma 8,387 MW

> Las variables de competencia (CPD cercanos) tienen fuga respecto a la etiqueta del clasificador: el dataset es descriptivo, no de entrenamiento.

| Variable | Origen | Tipo | % con valor | Descripción |
|---|---|---|---:|---|
| `id_cpd` | cpd_espana | str | 100 | Identificador: fuente:id_fuente |
| `fuente` | cpd_espana | str | 100 | Origen del registro (observatorio, peeringdb, osm) |
| `id_fuente` | cpd_espana | string | 100 |  |
| `operador` | cpd_espana | str | 98 | Empresa operadora |
| `nombre` | cpd_espana | str | 99 | Nombre del CPD |
| `tipo` | cpd_espana | str | 95 | Tipo (colocation, hiperescala, on_premise...) |
| `estado` | cpd_espana | str | 100 | Estado declarado por la fuente |
| `potencia_it_mw` | cpd_espana | float64 | 36 | Potencia IT en MW (si la fuente la publica) |
| `direccion` | cpd_espana | str | 95 |  |
| `lat` | cpd_espana | float64 | 100 | Latitud del CPD |
| `lon` | cpd_espana | float64 | 100 | Longitud del CPD |
| `precision_geo` | cpd_espana | str | 94 | Precisión de las coordenadas (exact_address, locality...) |
| `url` | cpd_espana | str | 95 |  |
| `redes_peeringdb` | cpd_espana | float64 | 21 | Redes presentes según PeeringDB |
| `ixp_peeringdb` | cpd_espana | float64 | 21 | IXP conectados según PeeringDB |
| `ine` | cpd_espana | string | 100 | Código INE del municipio |
| `estado_grupo` | cpd_espana | str | 100 | operativo / en_construccion / planificado |
| `municipio` | municipio_geografia | str | 100 | Municipio |
| `provincia` | municipio_geografia | str | 100 | Provincia |
| `cod_ccaa` | municipio_geografia | string | 100 |  |
| `ccaa` | municipio_geografia | str | 100 | Comunidad autónoma |
| `dist_cpd_mas_cercano_km` | calculada (coordenadas de los CPD) | float64 | 100 | Distancia al otro CPD más cercano (km) |
| `n_cpd_10km` | calculada (coordenadas de los CPD) | Int64 | 100 | Otros CPD a menos de 10 km |
| `n_cpd_50km` | calculada (coordenadas de los CPD) | Int64 | 100 | Otros CPD a menos de 50 km |
| `mw_cpd_operativos_50km` | calculada (coordenadas de los CPD) | float64 | 100 | MW IT de otros CPD operativos a menos de 50 km |
| `poblacion_municipio` | municipio_poblacion_serie | Int64 | 100 | Población del municipio (último año del padrón) |
| `anio_cobertura` | municipio_banda_ancha | int64 | 100 |  |
| `pct_ftth` | municipio_banda_ancha | float64 | 100 |  |
| `pct_100mbps` | municipio_banda_ancha | float64 | 100 |  |
| `pct_1gbps` | municipio_banda_ancha | float64 | 100 |  |
| `pct_4g` | municipio_banda_ancha | float64 | 100 |  |
| `pct_5g_3_5ghz` | municipio_banda_ancha | float64 | 100 |  |
| `pct_5g` | municipio_banda_ancha | float64 | 100 |  |
| `pct_inalambrico_fijo` | municipio_banda_ancha | float64 | 100 |  |
| `pct_ftth_anio_anterior` | municipio_banda_ancha | float64 | 100 |  |
| `nudo_ree_cercano` | municipio_capacidad_red | str | 100 |  |
| `dist_nudo_ree_km` | municipio_capacidad_red | float64 | 100 |  |
| `mw_libres_nudo_cercano` | municipio_capacidad_red | float64 | 100 |  |
| `nudo_cercano_en_concurso` | municipio_capacidad_red | bool | 100 |  |
| `mw_libres_max_25km` | municipio_capacidad_red | float64 | 100 |  |
| `mw_libres_max_50km` | municipio_capacidad_red | float64 | 100 |  |
| `dist_nudo_50mw_km` | municipio_capacidad_red | float64 | 100 |  |
| `dist_nudo_100mw_km` | municipio_capacidad_red | float64 | 97 |  |
| `anio_clima` | municipio_clima | int64 | 100 |  |
| `dist_punto_clima_km` | municipio_clima | float64 | 100 |  |
| `temp_media_anual_c` | municipio_clima | float64 | 100 |  |
| `temp_max_anual_c` | municipio_clima | float64 | 100 |  |
| `dias_tmax_mayor_30` | municipio_clima | int64 | 100 |  |
| `dias_tmedia_menor_18` | municipio_clima | int64 | 100 |  |
| `humedad_media_pct` | municipio_clima | float64 | 100 |  |
| `viento_medio_kmh` | municipio_clima | float64 | 100 |  |
| `precipitacion_anual_mm` | municipio_clima | float64 | 100 |  |
| `periodo_clima` | municipio_clima_historico | str | 100 |  |
| `temp_media_30a_c` | municipio_clima_historico | float64 | 100 |  |
| `tmax_record_c` | municipio_clima_historico | float64 | 100 |  |
| `tmin_record_c` | municipio_clima_historico | float64 | 100 |  |
| `dias_tmax_mayor_30_anual` | municipio_clima_historico | float64 | 100 |  |
| `dias_tmax_mayor_35_anual` | municipio_clima_historico | float64 | 100 |  |
| `noches_tropicales_anual` | municipio_clima_historico | float64 | 100 |  |
| `dias_tmedia_menor_18_anual` | municipio_clima_historico | float64 | 100 |  |
| `tendencia_temp_c_decada` | municipio_clima_historico | float64 | 100 |  |
| `precipitacion_media_anual_mm` | municipio_clima_historico | float64 | 100 |  |
| `viento_medio_ms` | municipio_clima_historico | float64 | 100 |  |
| `pct_meses_sequia_spi12` | municipio_clima_historico | float64 | 100 |  |
| `max_meses_seguidos_sequia` | municipio_clima_historico | Int64 | 100 |  |
| `spi12_minimo` | municipio_clima_historico | float64 | 100 |  |
| `n_cpd_operativos` | municipio_competencia_cpd | int64 | 100 |  |
| `mw_cpd_operativos` | municipio_competencia_cpd | float64 | 100 |  |
| `n_cpd_operativos_50km` | municipio_competencia_cpd | int64 | 100 |  |
| `dist_cpd_operativo_km` | municipio_competencia_cpd | float64 | 100 |  |
| `n_cpd_cartera` | municipio_competencia_cpd | int64 | 100 |  |
| `mw_cpd_cartera` | municipio_competencia_cpd | float64 | 100 |  |
| `n_cpd_cartera_50km` | municipio_competencia_cpd | int64 | 100 |  |
| `mw_cpd_cartera_50km` | municipio_competencia_cpd | float64 | 100 |  |
| `n_hiperescala_50km` | municipio_competencia_cpd | int64 | 100 |  |
| `tiene_cpd_operativo` | municipio_competencia_cpd | int64 | 100 |  |
| `anio_censo` | municipio_educacion | float64 | 100 |  |
| `poblacion_15_mas` | municipio_educacion | Int64 | 100 |  |
| `pct_estudios_superiores` | municipio_educacion | Float64 | 100 |  |
| `pct_secundaria_2a_etapa` | municipio_educacion | Float64 | 100 |  |
| `pct_secundaria_1a_etapa` | municipio_educacion | Float64 | 100 |  |
| `pct_primaria_o_inferior` | municipio_educacion | Float64 | 100 |  |
| `anio_dirce` | municipio_empresas | float64 | 100 |  |
| `empresas_total` | municipio_empresas | Int64 | 100 |  |
| `empresas_industria` | municipio_empresas | Int64 | 100 |  |
| `empresas_tic` | municipio_empresas | Int64 | 100 |  |
| `pct_empresas_industria` | municipio_empresas | float64 | 100 |  |
| `pct_empresas_tic` | municipio_empresas | float64 | 100 |  |
| `var_empresas_5a_pct` | municipio_empresas | Float64 | 100 |  |
| `empresas_por_1000_hab` | municipio_empresas | float64 | 100 |  |
| `altitud_m` | municipio_entorno | float64 | 100 |  |
| `pendiente_media_pct` | municipio_entorno | float64 | 100 |  |
| `dist_embalse_km` | municipio_entorno | float64 | 100 |  |
| `n_embalses_30km` | municipio_entorno | int64 | 100 |  |
| `dist_rio_principal_km` | municipio_entorno | float64 | 100 |  |
| `dist_industrial_km` | municipio_entorno | float64 | 100 |  |
| `n_industrial_10km` | municipio_entorno | int64 | 100 |  |
| `dist_autopista_km` | municipio_entorno | float64 | 100 |  |
| `dist_puerto_km` | municipio_entorno | float64 | 100 |  |
| `dist_aeropuerto_km` | municipio_entorno | float64 | 100 |  |
| `anio_padron_edad` | municipio_envejecimiento | float64 | 100 |  |
| `poblacion_padron` | municipio_envejecimiento | Int64 | 100 |  |
| `pct_menores_15` | municipio_envejecimiento | Float64 | 100 |  |
| `pct_65_mas` | municipio_envejecimiento | Float64 | 100 |  |
| `pct_80_mas` | municipio_envejecimiento | Float64 | 100 |  |
| `indice_envejecimiento` | municipio_envejecimiento | Float64 | 100 |  |
| `pct_65_mas_inicio` | municipio_envejecimiento | Float64 | 100 |  |
| `anio_inicio_serie` | municipio_envejecimiento | float64 | 100 |  |
| `var_pct_65_mas_pp` | municipio_envejecimiento | Float64 | 100 |  |
| `pfaf_id` | municipio_estres_hidrico | Int64 | 100 |  |
| `bws_raw` | municipio_estres_hidrico | float64 | 100 |  |
| `bws_score` | municipio_estres_hidrico | float64 | 100 |  |
| `bws_cat` | municipio_estres_hidrico | Int64 | 100 |  |
| `bws_label` | municipio_estres_hidrico | str | 100 |  |
| `drr_score` | municipio_estres_hidrico | float64 | 97 |  |
| `drr_cat` | municipio_estres_hidrico | Int64 | 97 |  |
| `riesgo_hidrico_score` | municipio_estres_hidrico | float64 | 97 |  |
| `riesgo_hidrico_cat` | municipio_estres_hidrico | Int64 | 97 |  |
| `aqueduct_asignacion` | municipio_estres_hidrico | str | 100 |  |
| `periodo_incendios` | municipio_incendios | str | 100 |  |
| `n_incendios` | municipio_incendios | int64 | 100 |  |
| `ha_quemadas` | municipio_incendios | float64 | 100 |  |
| `n_incendios_10km` | municipio_incendios | int64 | 100 |  |
| `ha_quemadas_10km` | municipio_incendios | float64 | 100 |  |
| `ha_quemadas_10km_anual` | municipio_incendios | float64 | 100 |  |
| `dist_subestacion_km` | municipio_infra_extra | float64 | 100 |  |
| `n_subestaciones_25km` | municipio_infra_extra | Int64 | 100 |  |
| `dist_central_km` | municipio_infra_extra | float64 | 100 |  |
| `n_centrales_50km` | municipio_infra_extra | Int64 | 100 |  |
| `n_centrales_renovables_50km` | municipio_infra_extra | Int64 | 100 |  |
| `dist_espacio_protegido_km` | municipio_infra_extra | float64 | 100 |  |
| `n_espacios_protegidos_10km` | municipio_infra_extra | Int64 | 100 |  |
| `dist_ix_km` | municipio_infra_extra | float64 | 100 |  |
| `n_fac_peeringdb_50km` | municipio_infra_extra | Int64 | 100 |  |
| `ab_ncse02_g` | municipio_peligrosidad_sismica | float64 | 100 |  |
| `k_ncse02` | municipio_peligrosidad_sismica | float64 | 42 |  |
| `ncse02_asignacion` | municipio_peligrosidad_sismica | str | 100 |  |
| `ncse02_listado` | municipio_peligrosidad_sismica | bool | 100 |  |
| `pga475_g` | municipio_peligrosidad_sismica | float64 | 100 |  |
| `pga475_asignacion` | municipio_peligrosidad_sismica | str | 100 |  |
| `n_sismos_50km` | municipio_sismicidad | int64 | 100 |  |
| `n_sismos_m4_50km` | municipio_sismicidad | int64 | 100 |  |
| `mag_max_50km` | municipio_sismicidad | float64 | 99 |  |
| `dist_sismo_m4_km` | municipio_sismicidad | float64 | 100 |  |
| `anio_poblacion` | municipio_socioeconomico | float64 | 100 |  |
| `poblacion` | municipio_socioeconomico | float64 | 100 |  |
| `poblacion_2015` | municipio_socioeconomico | float64 | 100 |  |
| `crecimiento_poblacion_pct` | municipio_socioeconomico | float64 | 100 |  |
| `renta_mediana_uc` | municipio_socioeconomico | float64 | 100 |  |
| `renta_neta_hogar` | municipio_socioeconomico | float64 | 100 |  |
| `renta_neta_persona` | municipio_socioeconomico | float64 | 100 |  |
| `anio_renta` | municipio_socioeconomico | float64 | 100 |  |
| `parados_medios_12m` | municipio_socioeconomico | float64 | 100 |  |
| `periodo_paro` | municipio_socioeconomico | str | 100 |  |
| `tasa_paro_aprox_pct` | municipio_socioeconomico | float64 | 100 |  |
| `amarre_cable_cercano` | municipio_variables_extra | str | 100 |  |
| `dist_amarre_cable_km` | municipio_variables_extra | float64 | 100 |  |
| `cables_intl_amarre_cercano` | municipio_variables_extra | int64 | 100 |  |
| `amarres_cable_100km` | municipio_variables_extra | int64 | 100 |  |
| `pct_inundable_t100` | municipio_variables_extra | float64 | 100 |  |
| `pct_inundable_t500` | municipio_variables_extra | float64 | 100 |  |
| `dist_universidades_km` | municipio_variables_extra | float64 | 100 |  |
| `n_universidades_30km` | municipio_variables_extra | int64 | 100 |  |
| `dist_bomberos_km` | municipio_variables_extra | float64 | 100 |  |
| `n_bomberos_30km` | municipio_variables_extra | int64 | 100 |  |
| `valor_tasado_eur_m2` | municipio_variables_extra | float64 | 100 |  |
| `valor_tasado_origen` | municipio_variables_extra | str | 100 |  |
| `indice_aridez` | municipio_variables_extra | float64 | 100 |  |
| `co2_kg_mwh_ccaa` | ree_co2_ccaa | float64 | 100 | kg de CO2 por MWh generado en la CCAA (último año) |
| `pct_generacion_sin_emisiones_ccaa` | ree_co2_ccaa | float64 | 100 | % de la generación de la CCAA sin emisiones (último año) |

Las variables municipales están descritas en el docstring de cada ETL (`src/etl/<tabla>.py`) y en [01_origen_datos.md](01_origen_datos.md).
