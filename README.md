# CPD-Site-Optimizer

Plataforma Big Data que predice la **viabilidad de instalar un Centro de Procesamiento de Datos (CPD)** en cualquier municipio español, a partir de variables energéticas, climáticas, hídricas, demográficas, económicas y de infraestructuras.

Proyecto 3, Máster FP en Inteligencia Artificial y Big Data (Stucom). Entrega: 15/12/2026.

## Arquitectura

```
Fuentes públicas ──► INGESTA ──► Data Lake ─────────────────────────► Gold ───────────► Modelos ML ──► Simulador + Dashboard
(INE, SEPE, REE,     src/ingest   data/bronze (original)             data/gold         src/models      src/dashboard
 AEMET, OSM,                      data/silver (Parquet)               DuckDB + Parquet                 (Streamlit)
 PeeringDB, EMSC)                 ▲ ETL: src/etl
```

## Puesta en marcha

```bash
git clone https://github.com/Kiddgoby/CPD-Site-Optimizer.git
cd CPD-Site-Optimizer
python -m venv .venv
.venv\Scripts\activate        # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
```

**Clave de AEMET** (gratuita, llega por email): https://opendata.aemet.es/centrodedescargas/altaUsuario
Crea un fichero `.env` en la raíz con:
```
AEMET_API_KEY=tu_clave
```

## Migración de datos existentes

Los ficheros locales se conservan. Antes de ejecutar la nueva ingesta/ETL, migra
las carpetas antiguas una sola vez (el comando falla sin mover nada si ya existe
alguna carpeta destino):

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

```bash
python -m src.etl.ree_nudos          # capacidad de red por municipio
python -m src.etl.cpd_espana         # BBDD de CPD + competencia por municipio
python -m src.etl.variables_extra    # cables, inundaciones, suelo, aridez...
python -m src.etl.socioeconomico     # población, renta y paro
python -m src.etl.sismicidad         # terremotos cercanos
python -m src.etl.geografia          # municipio -> provincia -> CCAA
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
El dashboard tiene drill-down Comunidad autónoma → Provincia → Municipio: clic
en una barra (o los selectores de la barra lateral) para bajar de nivel.

## 4. Limpieza para el modelo

```bash
python -m src.models.limpieza        # data/gold/features_modelo.parquet
python -m src.models.split           # comprueba la partición 60/20/20
```
Quita columnas constantes, de texto y redundantes, rellena los vacíos con
significado, recorta extremos, pasa a logaritmo las variables sesgadas y crea
variables nuevas. Detalle en [docs/05_limpieza_modelo.md](docs/05_limpieza_modelo.md).

## Modelo de emplazamientos de la rama `yixin-model`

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
[informe del modelo](docs/09_catboost_yixin.md) recoge los indicadores, las
decisiones de entrenamiento y los escenarios verificados.

## Previsión de demanda eléctrica a diez años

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
| `src/models/` | Modelos de ML y series temporales |
| `src/dashboard/` | Simulador y cuadro de mando (Streamlit) |
| `docs/` | Documentación del proyecto (informes del entregable) |
| `notebooks/` | Análisis exploratorio |

## Documentación
- [Informe de origen de datos](docs/01_origen_datos.md)
- [Data Warehouse](docs/02_data_warehouse.md)
- [Análisis exploratorio y correlaciones](docs/03_analisis_exploratorio.md)
- [Calidad de datos y decisiones de limpieza](docs/04_calidad_datos.md)
- [Limpieza de los datos para el modelo](docs/05_limpieza_modelo.md)
- [Dataset de CPD de España: diccionario de variables](docs/06_dataset_cpd.md)

## Hoja de ruta
- [x] Fase 1: fuentes de datos e ingesta
- [x] Fase 2: ETL, Data Lake y Data Warehouse (esquema estrella)
- [x] Fase 3: EDA y correlaciones (`notebooks/01_eda_fase3.py`)
- [ ] Fase 4: modelos de ML (clasificador de viabilidad + índice)
- [ ] Fase 5: forecasting de la demanda eléctrica a 10 años
- [ ] Fase 6: simulador y dashboard
- [ ] Fase 7: manuales, vídeo y documento de especificación

## Autores

- Marc Fernández González
- Arnau Gausachs Gancedo
- Yixin Huang
