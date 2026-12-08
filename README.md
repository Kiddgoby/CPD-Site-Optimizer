# CPD-Site-Optimizer

Proyecto de plataforma Big Data para evaluar la **viabilidad de instalar un Centro de Procesamiento de Datos (CPD)** en un municipio español, a partir de variables energéticas, climáticas, hídricas, demográficas, económicas y de infraestructuras. La rama `main` integra la preparación de datos y el dashboard exploratorio.

Proyecto 3, Máster FP en Inteligencia Artificial y Big Data (Stucom). Entrega: 15/12/2026.

## Arquitectura

```
Fuentes públicas ──► INGESTA ──► Data Lake ─────────────────────────► Gold ───────────► Modelos ML ──► Simulador + Dashboard
(INE, SEPE, REE,     src/ingest   data/bronze (original)             data/gold         src/models      src/dashboard
 AEMET, OSM,                      data/silver (Parquet)               DuckDB + Parquet                 (Streamlit)
 PeeringDB, EMSC)                 ▲ ETL: src/etl
```

## Puesta en marcha

```powershell
git clone https://github.com/Kiddgoby/CPD-Site-Optimizer.git
cd CPD-Site-Optimizer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

En Linux o macOS, activa el entorno con `source .venv/bin/activate`. En VS Code,
selecciona el intérprete de `.venv` y abre una terminal en la raíz del proyecto.

Si quieres descargar datos de AEMET, [solicita una clave gratuita](https://opendata.aemet.es/centrodedescargas/altaUsuario)
y guárdala en un fichero `.env` en la raíz. Sin clave, la ingesta omite AEMET y
la ETL del clima anual utiliza Open-Meteo.
```
AEMET_API_KEY=tu_clave
```

## Arranque de la plataforma

Con el entorno instalado y los Parquet Gold preparados, ejecuta desde la raíz:

```powershell
python -m src.arrancar
```

Abre la vista de cliente en `http://127.0.0.1:8765` y el Dashboard en
`http://127.0.0.1:8501`. Usa `--comprobar` para probar ambos servicios y
cerrarlos al terminar. Véase [instalación y despliegue](docs/14_instalacion_despliegue.md).

## Migración de datos existentes

Si tienes datos en `data/raw`, `data/processed` o `data/warehouse`, comprueba si
se pueden migrar antes de ejecutar la ingesta o la ETL. Ejecuta primero el
modo de comprobación. Si una carpeta de destino ya existe, el comando indica
el conflicto antes de mover ficheros. Una instalación nueva puede pasar
directamente a la ingesta.

```bash
python -m src.data_migration --dry-run
python -m src.data_migration
```

`data/raw` pasa a `data/bronze`, `data/processed` a `data/silver` y
`data/warehouse` a `data/gold`. La migración no descarga ni elimina los datos;
`data/reference/regulacion_ccaa.csv` permanece en su ubicación.

## 1. Ingesta (capa Bronze)

```bash
python -m src.ingest.run_all                    # todo (~1 h por AEMET y OSM)
python -m src.ingest.run_all --nuevas           # solo los datos del enunciado añadidos el 30/11 (~2-3 min)
python -m src.ingest.run_all --only ree ree_co2 mibgas eurostat_precios ine_ipc   # series de las previsiones
python -m src.ingest.run_all --only ine sepe    # solo algunas fuentes
```
Las fuentes independientes se descargan a la vez (`--paralelo 4` por defecto;
`--paralelo 1` para ir de una en una) y cada fuente nueva reparte sus ficheros
en varios hilos. Las que dependen de OpenStreetMap van en orden en una misma cadena.

`--nuevas` descarga: clima de 30 años (NASA POWER), estrés hídrico (WRI Aqueduct),
cobertura de fibra y 5G, envejecimiento, nivel educativo y empresas (INE),
CO2 por MWh (REE), peligrosidad sísmica NCSE-02 (IGN) e incendios (EFFIS).
Detalle y limitaciones en [docs/01_origen_datos.md](docs/01_origen_datos.md).
Los scripts reusan ficheros válidos y verifican formatos donde aplica. Las
descargas se escriben primero a temporales y luego se reemplazan atómicamente.
`data/bronze/_manifest.jsonl` conserva el historial de descargas y registra
también el inicio, fin, resultado y entradas/salidas de cada ETL. Los watermarks
fuente-específicos se guardan en `data/bronze/_watermarks.json`; los snapshots
estáticos usan checksum y las consultas incrementales guardan su posición.
Los errores 4xx no se reintentan (salvo 429); 429 respeta `Retry-After`, y 5xx,
errores de conexión y timeout usan reintentos limitados con backoff.

La ingesta sísmica pagina EMSC y usa USGS como respaldo. Ambos servicios
documentan offsets desde 1; `sismicidad` consulta hasta una página vacía y
solo finaliza el fichero y watermark si todas las páginas llegan correctamente.
`python -m src.ingest.sismicidad --refresh` fuerza una actualización; usa
`updatedafter` cuando hay un watermark temporal previo.

## 2. ETL (capa Silver)

Ejecuta estos módulos desde la raíz después de completar la ingesta. Genera
primero la geografía y, antes de demografía y empresas, la serie de población.

```bash
python -m src.etl.geografia          # municipio -> provincia -> CCAA
python -m src.etl.ree_nudos          # capacidad de red por municipio
python -m src.etl.cpd_espana         # BBDD de CPD + competencia por municipio
python -m src.etl.variables_extra    # cables, inundaciones, suelo, aridez...
python -m src.etl.socioeconomico     # población, renta y paro
python -m src.etl.sismicidad         # terremotos cercanos
python -m src.etl.entorno            # altitud, pendiente, agua, suelo industrial y accesos
python -m src.etl.poblacion_serie    # población 2015-2025 por municipio
python -m src.etl.clima              # temperatura, calor extremo, humedad, viento (2025)
python -m src.etl.infra_extra        # subestaciones, centrales, espacios protegidos, IX
python -m src.etl.electricidad       # precio horario, demanda mensual y mix por CCAA (REE)
python -m src.etl.clima_historico    # 30 años de clima: récords, calor extremo, tendencia y sequías (SPI-12)
python -m src.etl.estres_hidrico     # estrés hídrico y riesgo de sequía (WRI Aqueduct)
python -m src.etl.banda_ancha        # % de hogares con FTTH, 100 Mbps, 1 Gbps, 4G y 5G
python -m src.etl.demografia_empresas  # envejecimiento, nivel educativo y empresas (INE)
python -m src.etl.co2_electricidad   # kg de CO2 por MWh por CCAA y año (REE)
python -m src.etl.peligrosidad_sismica  # NCSE-02 (ab, K) y PGA 2015 del IGN
python -m src.etl.incendios          # incendios y hectáreas quemadas en el municipio y a < 10 km
python -m src.etl.series_temporales  # clima mensual de los 150 puntos (30 años) y precio diario: para las previsiones
python -m src.etl.series_modelos     # series mensuales de precio, CO2, gas (MIBGAS) y agua (IPC): para las previsiones
python -m src.quality.audit_silver   # informe de calidad: docs/04_calidad_datos.md
```

Las salidas ETL son Parquet (`data/silver/*.parquet`) y conservan los códigos
INE como texto. Bronze nunca se modifica: qué parte está limpia en silver y qué
decisiones de limpieza se tomaron está en [docs/04_calidad_datos.md](docs/04_calidad_datos.md).

## 3. Gold (DuckDB + Parquet)

```bash
python -m src.warehouse.build        # crea data/gold/cpd_warehouse.duckdb y features.parquet
```
Comprueba que no se pierde ningún municipio (8.135), crea la vista
`vw_features_municipio` y exporta sus columnas a `data/gold/features.parquet`.
Detalle en [docs/02_data_warehouse.md](docs/02_data_warehouse.md).

```bash
python -m src.warehouse.cpd_caracteristicas  # dataset de CPD: 278 CPD x 170 variables (Parquet + CSV)
```
Una fila por CPD de España con sus características (operador, tipo, estado,
MW, CPD cercanos) y todas las variables de su municipio y su CCAA. Diccionario de
variables en [docs/06_dataset_cpd.md](docs/06_dataset_cpd.md).

```bash
python -m src.warehouse.export_gold  # tablas data/gold/dash_*.parquet para el dashboard
python -m src.resultados.generar     # tabla de resultados común (pestaña Ranking)
streamlit run src/dashboard/app.py   # dashboard (solo lee gold)
```
Los datos de Silver y Gold se generan en cada instalación. Para abrir el
dashboard con datos, completa las ETL, construye el warehouse y exporta los
Parquet `dash_*.parquet` antes de iniciar Streamlit. Usa los selectores de la
barra lateral o pulsa una barra para navegar de comunidad autónoma a provincia
y municipio. Las pestañas cubren CPD, electricidad, clima y riesgos, población
y economía, infraestructuras y tabla de datos.

Ejecuta `python -m pytest -q` desde la raíz después de generar los datos. Las
pruebas de navegación y de columnas del dashboard necesitan
`data/gold/dash_municipios.parquet`.

La vista de cliente y la pestaña **Recomendaciones** comparten el ranking publicado
por `python -m src.warehouse.export_resultados`. Véase la
[puesta en marcha de la vista de cliente](src/web_cliente/README.md).

## 4. Limpieza para el modelo

```bash
python -m src.models.limpieza        # data/gold/features_modelo.parquet
python -m src.models.split           # comprueba la partición 60/20/20
```
Quita columnas constantes, de texto y redundantes, rellena los vacíos con
significado, recorta extremos, pasa a logaritmo las variables sesgadas y crea
variables nuevas. Detalle en [docs/05_limpieza_modelo.md](docs/05_limpieza_modelo.md).

## 5. Modelo de viabilidad (fase 4)

```bash
python -m src.models.clasificador    # ~8 min: entrena, evalúa y genera el ranking
```
Compara regresión logística, Random Forest y gradient boosting con la
partición 60/20/20 por provincia (elige en validación con PR-AUC, mide en prueba
una sola vez), calcula la importancia de las variables y puntúa los 8.135
municipios con predicciones fuera de muestra. Aplica una regla de saturación
(capacidad eléctrica a 50 km ya ocupada por CPD) y da un `indice_viabilidad`
de 0 a 100. Salidas: `data/gold/ranking_municipios.parquet`,
`data/gold/modelo_viabilidad.joblib` e informe en
[docs/07_modelo_viabilidad.md](docs/07_modelo_viabilidad.md).

## 6. Prueba común para comparar modelos

```bash
python -m src.models.comparar            # evalúa todos los candidatos y saca la tabla
python -m src.models.comparar --listar   # tareas y candidatos disponibles
```
Cada integrante deja sus modelos en `src/models/candidatos/<su_nombre>.py`
(a partir de `_plantilla.py`). Todos pasan por la misma partición 60/20/20 en
orden temporal y las mismas métricas, junto a referencias sin modelo, y el
ganador de cada tarea se elige en validación. Se puede añadir una tarea nueva
desde el propio fichero. Guía en
[docs/09_comparar_modelos.md](docs/09_comparar_modelos.md) y resultados en
[docs/comparacion/informe.md](docs/comparacion/informe.md).

La segunda comprobación (`python -m src.models.robustez`) repite la
validación en varios cortes, sin tocar la prueba. La decisión final, tarea por
tarea y con el porqué, está en
[docs/comparacion/eleccion_modelos.md](docs/comparacion/eleccion_modelos.md).
Las previsiones a 10 años con los métodos elegidos se generan con
`python -m src.models.eleccion` y `python -m src.previsiones.finales`.

## 7. Modelo CatBoost con movilidad

La versión documentada utiliza CatBoost con 107 indicadores y publica una
puntuación por municipio. Con `features_modelo.parquet` y
`features.parquet` en Gold, instala el complemento con
`python -m pip install -r requirements-catboost.txt`. Para generar los
indicadores de nacimiento y empleo local, ejecuta
`python -m src.ingest.ine_movilidad`, `python -m src.etl.movilidad`,
`python -m src.warehouse.export_movilidad` y
`python -m src.models.catboost_yixin --movilidad` en ese orden.
Si `features_movilidad.parquet` ya está generado, basta el último comando.
Las salidas de esta versión llevan el sufijo `_movilidad`. El
[informe del modelo](docs/10_catboost_movilidad.md) recoge los indicadores, las
decisiones de entrenamiento y los escenarios verificados.

## 8. Previsión de demanda eléctrica a diez años

Con `data/gold/dash_demanda_mensual.parquet`, ejecuta
`python -m src.models.demanda_yixin --corte 2026-10`. El corte identifica
el último mes que se acepta como completo. El módulo compara una referencia
estacional con SARIMA y genera 120 previsiones mensuales, métricas y un gráfico.
Consulta [el informe de demanda](docs/12_demanda_yixin.md) para reproducir y
entender la proyección.

## Estructura

| Carpeta | Contenido |
|---|---|
| `config/` | Rutas, años y parámetros comunes |
| `src/ingest/` | Un script por fuente de datos |
| `src/etl/` | Limpieza y transformación (Bronze -> Silver Parquet) |
| `src/warehouse/` | Esquema y carga del Data Warehouse (Silver -> Gold) |
| `src/models/` | Preparación de variables y partición para el entrenamiento en `main` |
| `src/resultados/` | Tabla de resultados común entre modelos y aplicación (contrato, notas por criterio) |
| `src/dashboard/` | Cuadro de mando exploratorio (Streamlit) |
| `docs/` | Documentación del proyecto (informes del entregable) |
| `notebooks/` | Análisis exploratorio |

## Documentación
- [Especificación del prototipo](docs/13_especificacion.md)
- [Instalación, despliegue y mantenimiento](docs/14_instalacion_despliegue.md)
- [Manual de usuario](docs/15_manual_usuario.md)
- [Casos de prueba y guion de demostración](docs/16_pruebas_demo.md)
- [Elección de los modelos: comparación final y por qué](docs/comparacion/eleccion_modelos.md)
- [Informe de origen de datos](docs/01_origen_datos.md)
- [Data Warehouse](docs/02_data_warehouse.md)
- [Análisis exploratorio y correlaciones](docs/03_analisis_exploratorio.md)
- [Calidad de datos y decisiones de limpieza](docs/04_calidad_datos.md)
- [Limpieza de los datos para el modelo](docs/05_limpieza_modelo.md)
- [Dataset de CPD de España: diccionario de variables](docs/06_dataset_cpd.md)
- [Modelo de viabilidad: resultados, importancia y ranking](docs/07_modelo_viabilidad.md)
- [Prueba común para comparar modelos](docs/09_comparar_modelos.md)
- [Fórmula de viabilidad: viable, con condiciones o no viable](docs/25_viabilidad.md)
- [CatBoost con movilidad: entrenamiento y resultados](docs/10_catboost_movilidad.md)
- [Previsión de la demanda eléctrica a diez años](docs/12_demanda_yixin.md)
- [Tabla de resultados común entre modelos y aplicación](docs/17_tabla_resultados.md)
- [Registro de errores y aprendizajes](docs/18_registro_errores.md)
- [Previsiones por comunidad para el simulador](docs/19_previsiones_por_comunidad.md)
- [Coste operativo como horquilla (electricidad, agua, personal y mantenimiento)](docs/20_coste_operativo.md)
- [Retorno de la inversión: escenarios pesimista y optimista](docs/21_retorno_inversion.md)
- [Impacto local: electricidad y agua frente al consumo de la zona](docs/22_impacto_local.md)
- [Entradas avanzadas del simulador: Tier, racks, generación propia y latencia](docs/23_entradas_simulador.md)
- [Riesgo regulatorio: criterio del índice y avisos del RD 1032/2026](docs/24_riesgo_regulatorio.md)
- [Glosario de términos y supuestos (qué incluye cada cifra)](docs/25_glosario_supuestos.md)

## Hoja de ruta
- [x] Fase 1: fuentes de datos e ingesta
- [x] Fase 2: ETL, Data Lake y Data Warehouse (esquema estrella)
- [x] Fase 3: EDA y correlaciones (`notebooks/01_eda_fase3.py`)
- [x] Fase 4 (parte 1): clasificador de viabilidad, validación temporal y ranking de municipios (`src/models/clasificador.py`, ver `docs/07_modelo_viabilidad.md`)
- [x] Fase 4 (parte 2): [índice experto con criterios y pesos](docs/08_indice_simulacion.md).
- [x] Fase 6 (base): tabla de resultados común y pestaña «Ranking» del dashboard (`src/resultados/`, ver `docs/17_tabla_resultados.md`).
- [x] Fase 5 (prototipo): previsión nacional de 120 meses con validación histórica a horizontes de dos años.
- [x] Fase 6 (prototipo): ranking, demanda nacional y simulación de energía, agua, coste eléctrico y emisiones en las vistas.
- [ ] Fase 6 (pendiente): retorno estimado y validación de supuestos de emplazamiento.
- [x] Fase 7 (borradores): especificación, manuales, arranque conjunto y guion de pruebas.
- [ ] Fase 7 (pendiente): ensayo en un equipo limpio y grabación final.

## Autores

- Marc Fernández González
- Arnau Gausachs Gancedo
- Yixin Huang
