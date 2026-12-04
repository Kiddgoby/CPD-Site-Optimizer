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
python -m src.models.clasificador    # ~9 min: entrena, evalúa y genera el ranking
```
Compara regresión logística, Random Forest y gradient boosting con la
partición 60/20/20 por provincia (elige en validación con PR-AUC), hace un ajuste
fino de gradient boosting con validación cruzada por provincia dentro del 60 % y
mide en prueba una sola vez con el modelo entrenado solo con el 60 %. Calcula la importancia de las variables y puntúa los 8.135
municipios con predicciones fuera de muestra. Aplica una regla de saturación
(capacidad eléctrica a 50 km ya ocupada por CPD) y da un `indice_viabilidad`
de 0 a 100. Salidas: `data/gold/ranking_municipios.parquet`,
`data/gold/modelo_viabilidad.joblib` e informe en
[docs/07_modelo_viabilidad.md](docs/07_modelo_viabilidad.md).

## 6. Forecasting (fase 5)

```bash
python -m src.etl.series_temporales   # clima mensual (NASA POWER) y precio diario (REE) en silver
python -m src.models.forecasting       # temperatura, precio y demanda: 60/20/20 temporal y métricas
```
Para cada serie compara referencias sin modelo con modelos de series temporales
(regresión, Holt-Winters, SARIMA) y solo usa un modelo si mejora el RMSE de la
referencia en validación al menos un 5 %. Mide MAE, MSE, RMSE, MAPE y R² en
validación y una sola vez en prueba. Proyecta a 10 años la temperatura (con el
free cooling por municipio), la lluvia, los días de calor extremo, la humedad, la
población de cada municipio y la demanda (con un escenario de los CPD en cartera),
y da escenarios de precio. Informe en [docs/08_forecasting.md](docs/08_forecasting.md).

## 7. Modelos de previsión con gradient boosting (F1-F6)

```bash
python -m src.ingest.run_all --only ree ree_co2 mibgas eurostat_precios ine_ipc
python -m src.etl.electricidad         # precio horario desde 2014
python -m src.etl.series_modelos       # series mensuales de precio, CO2, gas, agua, Eurostat y clima de refrigeración
python -m src.models.prevision         # ~1,5 min: F1-F6, calendario de refrigeración e informe
python -m src.models.graficos_prevision  # gráficos de docs/11 (real en azul, previsto en rojo)
```
Un solo algoritmo (`HistGradientBoostingRegressor`) para la demanda, el precio
de la electricidad, las emisiones por MWh, el precio del agua, el precio del gas
y el clima mensual de 150 puntos. Entrena **solo con el 60 %** más antiguo,
decide en validación si la aplicación usa el modelo o la referencia sin modelo
(regla del 5 %) y mide la prueba una vez. Prevé hasta 2036 con bandas p10-p90
calibradas y, con reglas ASHRAE sobre el clima, dice en qué meses se puede
refrigerar con aire exterior, adiabática o enfriadoras en cada punto. Salidas en
`data/gold/prevision_*.parquet` y `calendario_refrigeracion.parquet`; informe en
[docs/10_modelos_prevision.md](docs/10_modelos_prevision.md) y plan en
[docs/09_plan_modelos.md](docs/09_plan_modelos.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| `config/` | Rutas, años y parámetros comunes |
| `src/ingest/` | Un script por fuente de datos |
| `src/etl/` | Limpieza y transformación (Bronze -> Silver Parquet) |
| `src/warehouse/` | Esquema y carga del Data Warehouse (Silver -> Gold) |
| `src/models/` | Preparación de variables y partición para el entrenamiento en `main` |
| `src/dashboard/` | Cuadro de mando exploratorio (Streamlit) |
| `docs/` | Documentación del proyecto (informes del entregable) |
| `notebooks/` | Análisis exploratorio |

## Documentación
- [Informe de origen de datos](docs/01_origen_datos.md)
- [Data Warehouse](docs/02_data_warehouse.md)
- [Análisis exploratorio y correlaciones](docs/03_analisis_exploratorio.md)
- [Calidad de datos y decisiones de limpieza](docs/04_calidad_datos.md)
- [Limpieza de los datos para el modelo](docs/05_limpieza_modelo.md)
- [Dataset de CPD de España: diccionario de variables](docs/06_dataset_cpd.md)
- [Modelo de viabilidad: resultados, importancia y ranking](docs/07_modelo_viabilidad.md)
- [Forecasting: temperatura, precio de la electricidad y demanda](docs/08_forecasting.md)
- [Plan de modelos: qué se modela, algoritmo común y plan de entrenamiento 60-20-20](docs/09_plan_modelos.md)
- [Modelos de previsión F1-F6 y calendario de refrigeración: resultados](docs/10_modelos_prevision.md)
- [Los modelos de previsión explicados para el equipo, con gráficos](docs/11_modelos_explicados.md)

## Hoja de ruta
- [x] Fase 1: fuentes de datos e ingesta
- [x] Fase 2: ETL, Data Lake y Data Warehouse (esquema estrella)
- [x] Fase 3: EDA y correlaciones (`notebooks/01_eda_fase3.py`)
- [x] Fase 4 (parte 1): clasificador de viabilidad, validación temporal y ranking de municipios (`src/models/clasificador.py`, ver `docs/07_modelo_viabilidad.md`)
- [ ] Fase 4 (parte 2): definir el índice global con criterios energéticos, hídricos, ambientales y territoriales.
- [ ] Fase 5: proyectar la demanda eléctrica a 10 años y validar la proyección con la serie histórica de REE.
- [ ] Fase 6: integrar en el dashboard el ranking, las proyecciones y el simulador de escenarios. Comparar el impacto energético e hídrico, el coste operativo, el retorno estimado y los riesgos.
- [ ] Fase 7: reunir en la especificación los informes de fuentes, cuadro de mandos, análisis, visualización y almacenamiento. Completar los manuales de instalación, despliegue y usuario, y grabar el prototipo con varios casos de prueba.

## Autores

- Marc Fernández González
- Arnau Gausachs Gancedo
- Yixin Huang
