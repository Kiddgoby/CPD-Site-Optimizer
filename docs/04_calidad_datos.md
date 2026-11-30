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
| cpd_espana | 278 | fuente+id_fuente | 0 (0,00 %) | 13,18 % | redes_peeringdb (78,78 %) | potencia_it_mw (16,83 %) |
| municipio_capacidad_red | 8.135 | ine | 0 (0,00 %) | 0,12 % | dist_nudo_100mw_km (1,11 %) | mw_libres_nudo_cercano (15,77 %) |
| municipio_clima | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | precipitacion_anual_mm (11,84 %) |
| municipio_competencia_cpd | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | mw_cpd_operativos_50km (20,49 %) |
| municipio_entorno | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | n_industrial_10km (11,00 %) |
| municipio_geografia | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | lat (1,28 %) |
| municipio_infra_extra | 8.135 | ine | 0 (0,00 %) | 0,00 % | ine (0,00 %) | n_fac_peeringdb_50km (21,38 %) |
| municipio_poblacion_serie | 89.485 | ine+anio | 0 (0,00 %) | 0,03 % | poblacion (0,09 %) | poblacion (14,32 %) |
| municipio_sismicidad | 8.135 | ine | 0 (0,00 %) | 1,06 % | mag_max_50km (6,37 %) | n_sismos_50km (11,49 %) |
| municipio_socioeconomico | 8.135 | ine | 0 (0,00 %) | 1,63 % | renta_mediana_uc (17,48 %) | parados_medios_12m (14,83 %) |
| municipio_variables_extra | 8.135 | ine | 0 (0,00 %) | 0,00 % | valor_tasado_eur_m2 (0,01 %) | pct_inundable_t100 (21,11 %) |
| ree_ccaa_anual | 978 | ccaa+anio+grupo+indicador | 0 (0,00 %) | 0,00 % | cod_ccaa (0,00 %) | valor_mwh (11,04 %) |
| ree_demanda_mensual | 155 | mes | 0 (0,00 %) | 0,00 % | mes (0,00 %) | demanda_mwh (1,94 %) |
| ree_nudos_capacidad | 937 | nudo | 0 (0,00 %) | 15,53 % | motivo_no_otorgable (66,28 %) | tension_kv (39,59 %) |
| ree_precio_hora | 50.136 | datetime_utc+tipo | 0 (0,00 %) | 0,00 % | datetime_utc (0,00 %) | precio_eur_mwh (1,19 %) |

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

Notas sobre contenido no usado:

- `cpd_observatorio`: `directorio.json` no lo lee ninguna ETL: cpd_espana usa solo `fichas/`.
- `ine`: sin uso: `alquiler/`, `adrh/`, `adrh_tablas.json`, `pobmun_*.xlsx`, `diccionario_municipios.xlsx`.
- `openmeteo`: solo se usa el año más reciente (`2025`), que es el único que hay.
- `osm_pbf`: la ingesta lo convierte en osm/*.json; no se lee directamente.

## 4. Hallazgos

- cpd_espana.redes_peeringdb: 78,78 % de vacíos.
- cpd_espana.ixp_peeringdb: 78,78 % de vacíos.
- cpd_espana.potencia_it_mw: 16,83 % de atípicos por IQR (mediana 20,00, máximo 1.000,00).
- municipio_capacidad_red.mw_libres_nudo_cercano: 15,77 % de atípicos por IQR (mediana 0,00, máximo 1.466,00).
- municipio_clima.precipitacion_anual_mm: 11,84 % de atípicos por IQR (mediana 657,90, máximo 2.207,40).
- municipio_competencia_cpd.mw_cpd_operativos_50km: 20,49 % de atípicos por IQR (mediana 0,00, máximo 427,20).
- municipio_entorno.n_industrial_10km: 11,00 % de atípicos por IQR (mediana 6,00, máximo 740,00).
- municipio_infra_extra.n_fac_peeringdb_50km: 21,38 % de atípicos por IQR (mediana 0,00, máximo 28,00).
- municipio_poblacion_serie.poblacion: 14,32 % de atípicos por IQR (mediana 529,00, máximo 3.506.730,00).
- municipio_poblacion_serie: 0 años faltantes en 0 de 8135 municipios (rango de cada municipio).
- Drift población 2015 vs 2025 (8.117 municipios con ambos años): mediana 548 -> 521; pierden población el 59.75 %; variación mediana -3.71 %.
- municipio_sismicidad.n_sismos_50km: 11,49 % de atípicos por IQR (mediana 11,00, máximo 2.431,00).
- municipio_socioeconomico.parados_medios_12m: 14,83 % de atípicos por IQR (mediana 19,40, máximo 133.333,00).
- municipio_variables_extra.pct_inundable_t100: 21,11 % de atípicos por IQR (mediana 0,00, máximo 99,19).
- ree_ccaa_anual.valor_mwh: 11,04 % de atípicos por IQR (mediana 937.579,17, máximo 45.250.577,31).
- ree_ccaa_anual: 1 años faltantes en 1 de 199 series ccaa x grupo x indicador.
- ree_demanda_mensual: 0 meses faltantes entre el primero y el último.
- ree_nudos_capacidad.motivo_no_otorgable: 66,28 % de vacíos.
- ree_nudos_capacidad.margen_estatico_demanda_mw: 28,82 % de vacíos.
- ree_nudos_capacidad.tension_kv: 39,59 % de atípicos por IQR (mediana 220,00, máximo 400,00).
- ree_precio_hora: 0 horas faltantes en 0 de 2 series (por tipo).
- ree_precio_hora: 4 de 2091 días-serie (UTC) (0,19 %) tienen menos o más de 24 horas (entre 1 y 24 horas).
- Drift ree_precio_hora (precio_eur_mwh, pvpc): media 2024 = 127,79, media 2025 = 136,44 (solo años con >= 8.000 horas).
- Drift ree_precio_hora (precio_eur_mwh, spot): media 2024 = 63,05, media 2025 = 65,28 (solo años con >= 8.000 horas).

## 5. Decisiones de limpieza (2026-11-28)

- **Nombres de CCAA**: los nudos de REE traían «Comunidad Valenciana» e «Islas Baleares»; `src/etl/ree_nudos.py` los normaliza a los de la geografía. Era el único error real.
- **Atípicos**: se conservan. Son valores reales de distribuciones muy sesgadas (Madrid, campus de hiperescala, nudos de 400 kV), no errores de captura. Para el modelo se usará transformación logarítmica en las variables de conteo, población y MW.
- **Vacíos estructurales** (potencia de los CPD, datos de PeeringDB, margen de REE, renta mediana): no se imputan en silver porque la fuente no publica el dato. Si el modelo los necesita, se imputan solo con el conjunto de entrenamiento.
- **Duplicados**: 0 por clave en todas las tablas. El precio spot llega en cuartos de hora desde oct-2025: se agrega a media horaria. El precio se guarda en UTC para que los cambios de hora no creen duplicados; los 4 días-serie con menos de 24 horas UTC son el primer y el último día de la serie.
- **Municipios sin padrón** (3) y territorios sin población: se conservan con nulos para no perder ningún código INE.
