# 04 · Calidad de datos de la capa silver

Auditoría de todas las tablas de `data/silver/` (filas, claves, duplicados, vacíos, atípicos por IQR, nombres, huecos temporales y drift simple). La genera `src/quality/audit_silver.py` (solo lectura sobre `data/`).

Reproducir desde la raíz del proyecto:

```bash
.venv/Scripts/python.exe -m src.quality.audit_silver
```

Detalle por columna en `docs/calidad/calidad_columnas.csv`. Los atípicos usan la regla del IQR (fuera de Q1 - 1,5·IQR y Q3 + 1,5·IQR). Un atípico no es necesariamente un error: en población o precios suelen ser valores reales.

## 1. Cómo se genera

- Lee cada `data/silver/*.parquet` existente; ignora `_csv_antiguo/` y los temporales.
- Clave por tabla: `municipio_*` por `ine`; el resto según el mapa del script.
- Vacío = nulo o cadena vacía. Numéricas: mínimo, mediana y máximo.
- Comprobaciones: `ine` de 5 dígitos y presente en `municipio_geografia`; `ccaa` y `provincia` frente a los nombres de `municipio_geografia`.

## 2. Resumen por tabla silver

| Tabla | Filas | Clave | Dup. clave | % vacíos medio | Columna con más vacíos | Columna con más atípicos |
|---|---:|---|---:|---:|---|---|
| clima_mensual_puntos | 54.000 | lat+lon+mes | 0 (0,00 %) | 0,00 % | lat (0,00 %) | dias_calor_extremo (12,44 %) |
| clima_refrigeracion_puntos | 54.000 | - | - | 0,00 % | mes (0,00 %) | dias_mas_35c (12,44 %) |
| cpd_espana | 278 | fuente+id_fuente | 0 (0,00 %) | 13,18 % | redes_peeringdb (78,78 %) | potencia_it_mw (16,83 %) |
| municipio_banda_ancha | 8.135 | ine | 0 (0,00 %) | 0,03 % | pct_ftth (0,04 %) | pct_4g (19,98 %) |
| municipio_capacidad_red | 8.135 | ine | 0 (0,00 %) | 0,12 % | dist_nudo_100mw_km (1,11 %) | mw_libres_nudo_cercano (15,77 %) |
| municipio_clima | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | precipitacion_anual_mm (11,84 %) |
| municipio_clima_historico | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | noches_tropicales_anual (9,97 %) |
| municipio_competencia_cpd | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | mw_cpd_operativos_50km (20,49 %) |
| municipio_educacion | 8.135 | ine | 0 (0,00 %) | 6,03 % | anio_censo (7,03 %) | poblacion_15_mas (14,21 %) |
| municipio_empresas | 8.135 | ine | 0 (0,00 %) | 5,00 % | var_empresas_5a_pct (14,97 %) | pct_empresas_tic (15,86 %) |
| municipio_entorno | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | n_industrial_10km (10,99 %) |
| municipio_envejecimiento | 8.135 | ine | 0 (0,00 %) | 0,59 % | indice_envejecimiento (5,18 %) | poblacion_padron (14,25 %) |
| municipio_estres_hidrico | 8.135 | ine | 0 (0,00 %) | 0,39 % | drr_score (1,08 %) | drr_score (10,19 %) |
| municipio_geografia | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | lat (1,28 %) |
| municipio_incendios | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | n_incendios (20,36 %) |
| municipio_infra_extra | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | n_fac_peeringdb_50km (21,38 %) |
| municipio_movilidad | 8.132 | ine | 0 (0,00 %) | 2,48 % | pct_ocupados_trabajan_mismo_municipio (9,91 %) | pct_nacidos_extranjero (3,21 %) |
| municipio_peligrosidad_sismica | 8.135 | ine | 0 (0,00 %) | 9,67 % | k_ncse02 (67,66 %) | k_ncse02 (11,25 %) |
| municipio_poblacion_serie | 89.485 | ine+anio | 0 (0,00 %) | 0,03 % | poblacion (0,09 %) | poblacion (14,32 %) |
| municipio_sismicidad | 8.135 | ine | 0 (0,00 %) | 1,06 % | mag_max_50km (6,37 %) | n_sismos_50km (11,49 %) |
| municipio_socioeconomico | 8.135 | ine | 0 (0,00 %) | 1,63 % | renta_mediana_uc (17,48 %) | parados_medios_12m (14,83 %) |
| municipio_variables_extra | 8.135 | ine | 0 (0,00 %) | 0,00 % | valor_tasado_eur_m2 (0,01 %) | pct_inundable_t100 (21,11 %) |
| precio_diario | 6.744 | fecha+tipo | 0 (0,00 %) | 0,00 % | fecha (0,00 %) | precio_min (7,33 %) |
| precios_empresa_eurostat | 1.761 | - | - | 0,00 % | energia (0,00 %) | eur_kwh (5,45 %) |
| ree_ccaa_anual | 988 | ccaa+anio+grupo+indicador | 0 (0,00 %) | 0,00 % | cod_ccaa (0,00 %) | valor_mwh (11,23 %) |
| ree_co2_ccaa | 95 | cod_ccaa+anio | 0 (0,00 %) | 0,00 % | ccaa (0,00 %) | generacion_con_emisiones_mwh (3,16 %) |
| ree_demanda_mensual | 156 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | demanda_mwh (1,92 %) |
| ree_nudos_capacidad | 937 | nudo | 0 (0,00 %) | 15,53 % | motivo_no_otorgable (66,28 %) | tension_kv (39,59 %) |
| ree_precio_hora | 161.857 | datetime_utc+tipo | 0 (0,00 %) | 0,00 % | datetime_utc (0,00 %) | precio_eur_mwh (4,09 %) |
| serie_agua_ipc | 298 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | ipc_agua (0,00 %) |
| serie_co2_electricidad | 144 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | generacion_mwh (2,78 %) |
| serie_gas | 131 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | precio_eur_mwh (9,16 %) |
| serie_precio_electricidad | 155 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | precio_eur_mwh (11,61 %) |

## 3. Estado de bronze

Bronze no se borra ni se modifica. Esta tabla indica qué parte está limpia en silver. Las decisiones de limpieza las toma el coordinador.

| Carpeta bronze | Qué es | Tabla(s) silver que la usan | Estado |
|---|---|---|---|
| `cables` | Cables submarinos y amarres (amarres_es.json) | municipio_variables_extra | limpio en silver |
| `cpd_observatorio` | Directorio y fichas de CPD (Observatorio EDC) | cpd_espana | parcial |
| `hidrografia` | Ríos principales (rios.json) | municipio_entorno | limpio en silver |
| `ine` | INE: padrón municipal, renta (ADRH), alquiler, tablas y diccionario | municipio_poblacion_serie, municipio_socioeconomico | parcial |
| `inundaciones` | Lotes de zonas inundables | municipio_variables_extra | limpio en silver |
| `openmeteo` | Clima por rejilla de puntos (Open-Meteo), por año | municipio_clima, municipio_variables_extra | limpio en silver |
| `osm` | Consultas Overpass: municipios, subestaciones, datacenters, etc. | municipio_geografia, municipio_entorno, municipio_sismicidad, municipio_variables_extra, municipio_infra_extra, cpd_espana, ree_nudos_capacidad | limpio en silver |
| `osm_pbf` | Extractos OpenStreetMap PBF de España y Canarias | indirecto, a través de osm/ | limpio en silver |
| `peeringdb` | PeeringDB: instalaciones (fac) e intercambios (ix) | cpd_espana, municipio_infra_extra | limpio en silver |
| `ree` | Red Eléctrica: precios horarios, demanda nacional y por CCAA | ree_precio_hora (precios_hora), ree_demanda_mensual (demanda_nacional), ree_ccaa_anual (ccaa) | limpio en silver |
| `ree_capacidad` | Capacidad de acceso por nudo (Excel de REE) | ree_nudos_capacidad, municipio_capacidad_red | limpio en silver |
| `sepe` | Paro registrado por municipio (CSV) | municipio_socioeconomico, municipio_geografia | limpio en silver |
| `sismicidad` | Terremotos EMSC (península y Canarias) | municipio_sismicidad | limpio en silver |
| `topografia` | Lotes de altitud y pendiente | municipio_entorno, municipio_variables_extra | limpio en silver |
| `vivienda` | Valor tasado de vivienda por municipio (Excel) | municipio_variables_extra | limpio en silver |
| `nasa_power` | Clima diario de 30 años (NASA POWER) en la rejilla de 150 puntos | municipio_clima_historico | limpio en silver |
| `aqueduct` | Estrés hídrico y riesgo de sequía WRI Aqueduct 4.0 (GeoJSON) | municipio_estres_hidrico | limpio en silver |
| `banda_ancha` | Cobertura de fibra, 1 Gbps, 4G y 5G por municipio (Excel del ministerio) | municipio_banda_ancha | limpio en silver |
| `ine_extra` | INE: padrón por edad 2015-2022, nivel educativo (censo) y empresas (DIRCE) | municipio_envejecimiento, municipio_educacion, municipio_empresas | limpio en silver |
| `ree_co2` | REE: emisiones de CO2 nacionales y mix con/sin emisiones por CCAA | ree_co2_ccaa | limpio en silver |
| `riesgo_sismico` | IGN: NCSE-02 por municipio y mapa de PGA 2015 (GeoJSON) | municipio_peligrosidad_sismica | limpio en silver |
| `incendios` | EFFIS: áreas quemadas en España desde 2016 (CSV con WKT) | municipio_incendios | limpio en silver |
| `mibgas` | Precio diario del gas en España (MIBGAS, Excel por año) | serie_gas | limpio en silver |
| `eurostat` | Precio de la electricidad y el gas para empresas (Eurostat, por semestre) | serie_precio_electricidad (contexto), coste de operación | parcial |
| `ine_ipc` | IPC mensual del agua de red (INE) | serie_agua_ipc | limpio en silver |
| `ine_movilidad` | INE: lugar de nacimiento y de trabajo de la población (censo) | municipio_movilidad | limpio en silver |

Notas sobre contenido no usado:

- `cpd_observatorio`: `directorio.json` no lo lee ninguna ETL: cpd_espana usa solo `fichas/`.
- `ine`: sin uso: `alquiler/`, `adrh/`, `adrh_tablas.json`, `pobmun_*.xlsx`, `diccionario_municipios.xlsx`.
- `openmeteo`: solo se usa el año más reciente (`2025`), que es el único que hay.
- `osm_pbf`: la ingesta lo convierte en osm/*.json; no se lee directamente.
- `nasa_power`: calor extremo, tendencia y sequías (SPI-12).
- `aqueduct`: Canarias sin drr ni riesgo global (-9999 -> nulo).
- `banda_ancha`: solo el último año y FTTH del anterior; 3 municipios sin dato.
- `ine_extra`: nivel educativo sin municipios de menos de 50 hab..
- `ree_co2`: factor por CCAA estimado con factores nacionales por tecnología.
- `riesgo_sismico`: NCSE-02 solo lista ab >= 0,04 g.
- `incendios`: incendios de ~30 ha o más; 2026 excluido (incompleto).
- `mibgas`: media mensual del producto diario.
- `eurostat`: solo España; se usa como referencia de precio para empresas.
- `ine_movilidad`: lo usa CatBoost y la fórmula de viabilidad.

## 4. Hallazgos

- clima_mensual_puntos.dias_calor_extremo: 12,44 % de atípicos por IQR (mediana 0,00, máximo 31,00).
- clima_mensual_puntos: 0 meses faltantes entre el primero y el último.
- clima_refrigeracion_puntos.dias_mas_35c: 12,44 % de atípicos por IQR (mediana 0,00, máximo 31,00).
- clima_refrigeracion_puntos: 0 meses faltantes entre el primero y el último.
- cpd_espana.redes_peeringdb: 78,78 % de vacíos.
- cpd_espana.ixp_peeringdb: 78,78 % de vacíos.
- cpd_espana.potencia_it_mw: 16,83 % de atípicos por IQR (mediana 20,00, máximo 1.000,00).
- municipio_banda_ancha.pct_4g: 19,98 % de atípicos por IQR (mediana 100,00, máximo 100,00).
- municipio_capacidad_red.mw_libres_nudo_cercano: 15,77 % de atípicos por IQR (mediana 0,00, máximo 1.466,00).
- municipio_clima.precipitacion_anual_mm: 11,84 % de atípicos por IQR (mediana 657,90, máximo 2.207,40).
- municipio_competencia_cpd.mw_cpd_operativos_50km: 20,49 % de atípicos por IQR (mediana 0,00, máximo 427,20).
- municipio_educacion.poblacion_15_mas: 14,21 % de atípicos por IQR (mediana 575,00, máximo 3.007.939,00).
- municipio_empresas.pct_empresas_tic: 15,86 % de atípicos por IQR (mediana 0,00, máximo 5,90).
- municipio_entorno.n_industrial_10km: 10,99 % de atípicos por IQR (mediana 6,00, máximo 740,00).
- municipio_envejecimiento.poblacion_padron: 14,25 % de atípicos por IQR (mediana 1.054,00, máximo 6.561.564,00).
- municipio_estres_hidrico.drr_score: 10,19 % de atípicos por IQR (mediana 3,09, máximo 3,61).
- municipio_incendios.n_incendios: 20,36 % de atípicos por IQR (mediana 0,00, máximo 140,00).
- municipio_infra_extra.n_fac_peeringdb_50km: 21,38 % de atípicos por IQR (mediana 0,00, máximo 28,00).
- municipio_peligrosidad_sismica.k_ncse02: 67,66 % de vacíos.
- municipio_peligrosidad_sismica.k_ncse02: 11,25 % de atípicos por IQR (mediana 1,00, máximo 1,40).
- municipio_poblacion_serie.poblacion: 14,32 % de atípicos por IQR (mediana 529,00, máximo 3.506.730,00).
- municipio_poblacion_serie: 0 años faltantes en 0 de 8135 municipios (rango de cada municipio).
- Drift población 2015 vs 2025 (8.117 municipios con ambos años): mediana 548 -> 521; pierden población el 59.75 %; variación mediana -3.71 %.
- municipio_sismicidad.n_sismos_50km: 11,49 % de atípicos por IQR (mediana 11,00, máximo 2.431,00).
- municipio_socioeconomico.parados_medios_12m: 14,83 % de atípicos por IQR (mediana 19,40, máximo 133.333,00).
- municipio_variables_extra.pct_inundable_t100: 21,11 % de atípicos por IQR (mediana 0,00, máximo 99,19).
- ree_ccaa_anual.valor_mwh: 11,23 % de atípicos por IQR (mediana 902.250,47, máximo 45.250.577,31).
- ree_ccaa_anual: 1 años faltantes en 1 de 201 series ccaa x grupo x indicador.
- ree_demanda_mensual: 0 meses faltantes entre el primero y el último.
- ree_nudos_capacidad.motivo_no_otorgable: 66,28 % de vacíos.
- ree_nudos_capacidad.margen_estatico_demanda_mw: 28,82 % de vacíos.
- ree_nudos_capacidad.tension_kv: 39,59 % de atípicos por IQR (mediana 220,00, máximo 400,00).
- ree_precio_hora: 0 horas faltantes en 0 de 2 series (por tipo).
- ree_precio_hora: 4 de 6746 días-serie (UTC) (0,06 %) tienen menos o más de 24 horas (entre 1 y 24 horas).
- Drift ree_precio_hora (precio_eur_mwh, pvpc): media 2022 = 287,27, media 2026 = 156,01 (solo años con >= 8.000 horas).
- Drift ree_precio_hora (precio_eur_mwh, spot): media 2014 = 42,14, media 2026 = 94,58 (solo años con >= 8.000 horas).
- serie_agua_ipc: 0 meses faltantes entre el primero y el último.
- serie_co2_electricidad: 0 meses faltantes entre el primero y el último.
- serie_gas: 0 meses faltantes entre el primero y el último.
- serie_precio_electricidad.precio_eur_mwh: 11,61 % de atípicos por IQR (mediana 54,88, máximo 283,39).
- serie_precio_electricidad: 0 meses faltantes entre el primero y el último.
- clima_mensual_puntos: el último dato es de 2025-12-01 (12 meses).

## 5. Decisiones de limpieza (2026-11-28)

- **Nombres de CCAA**: los nudos de REE traían «Comunidad Valenciana» e «Islas Baleares»; `src/etl/ree_nudos.py` los normaliza a los de la geografía. Era el único error real.
- **Atípicos**: se conservan. Son valores reales de distribuciones muy sesgadas (Madrid, campus de hiperescala, nudos de 400 kV), no errores de captura. Para el modelo se usará transformación logarítmica en las variables de conteo, población y MW.
- **Vacíos estructurales** (potencia de los CPD, datos de PeeringDB, margen de REE, renta mediana): no se imputan en silver porque la fuente no publica el dato. Si el modelo los necesita, se imputan solo con el conjunto de entrenamiento.
- **Duplicados**: 0 por clave en todas las tablas. El precio spot llega en cuartos de hora desde oct-2025: se agrega a media horaria. El precio se guarda en UTC para que los cambios de hora no creen duplicados; los 4 días-serie con menos de 24 horas UTC son el primer y el último día de la serie.
- **Municipios sin padrón** (3) y territorios sin población: se conservan con nulos para no perder ningún código INE.
- **Datos del enunciado (2026-11-30)**: NASA POWER usa -999 como «sin dato» -> nulo. Aqueduct usa -9999 (Canarias, riesgo de sequía y global) -> nulo, sin imputar. La cobertura de banda ancha trae ruido de coma flotante (1,000000004): se recorta a 0-1 y se pasa a %. En la NCSE-02 los municipios no listados tienen ab < 0,04 g: se guarda 0 con `ncse02_listado = False` (no es un vacío). Los 32 municipios sin código en la capa del IGN y los centroides fuera de los polígonos (costa) se asignan por punto en polígono o por el polígono más cercano (columna `*_asignacion`). Incendios: un registro por `id` (el más actualizado) y solo años completos 2016-2025. Las cifras del INE con punto de miles se convierten a número; el secreto estadístico queda como nulo.

## 6. Series de las previsiones

Comprobaciones específicas de las series que usan la comparación de modelos y las previsiones a 10 años: periodos que faltan, duplicados por fecha, valores fuera del rango físico, saltos bruscos (cambio de un periodo al siguiente mayor que 8 veces la MAD) y antigüedad del último dato. Los saltos no son errores por sí solos (la crisis de precios de 2022 es real): se señalan para revisarlos.

| Serie | Desde | Hasta | Periodos | Huecos | Dup. fecha | Fuera de rango | Saltos | Meses desde el último | ¿Suficiente? |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| `serie_precio_electricidad` | 2014-01-01 | 2026-11-01 | 155 | 0 | 0 | 0 | 1 | 1 | sí |
| `serie_co2_electricidad` | 2015-01-01 | 2026-12-01 | 144 | 0 | 0 | 0 | 0 | 0 | sí |
| `serie_gas` | 2016-01-01 | 2026-11-01 | 131 | 0 | 0 | 0 | 1 | 1 | sí |
| `serie_agua_ipc` | 2002-01-01 | 2026-10-01 | 298 | 0 | 0 | 0 | 4 | 2 | sí |
| `clima_mensual_puntos` | 1996-01-01 | 2025-12-01 | 360 | 0 | 0 | 0 | 0 | 12 | sí |
| `precio_diario` | 2014-01-01 | 2026-12-09 | 4726 | 0 | 0 | 0 | 49 | 0 | sí |
