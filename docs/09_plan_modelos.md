# 09 · Plan de modelos (2026-12-03)

> Estado: **implementado** M1 (ajuste fino) y F1-F6 con el calendario de refrigeración (rama `arnau-modelos`, sobre la fase 5 de `marc-forecasting`). Resultados en [10_modelos_prevision.md](10_modelos_prevision.md) y [07_modelo_viabilidad.md](07_modelo_viabilidad.md); cambios respecto al plan en el apartado 6. Pendiente: `simulador.py` y las proyecciones externas (Aqueduct, PVGIS, población INE).
>
> Objetivo: el simulador tiene que dar cifras **a futuro**: costes, agua, huella de carbono y comportamiento de la refrigeración durante la vida útil del CPD. Si una previsión ya la publica alguien fiable, se toma de fuera. Si no, se entrena un modelo. Todo lo demás se calcula con fórmulas.

## 1. Qué necesita la aplicación y de dónde sale

### 1.1 Lo que cambia con el tiempo: hay que preverlo

| Variable futura | Para qué la usa la app | Origen | Decisión |
|---|---|---|---|
| Demanda eléctrica de España | Pregunta del enunciado (10 años); presión sobre la red | REE, demanda mensual 2014-2026 (ya en silver) | **Modelo F1** |
| Precio de la electricidad | Coste operativo y ROI; meses en que conviene la red frente al gas | Mercado mayorista mensual 2014-2026 (REE/OMIE: ampliar la ingesta de precios, hoy desde 2024) + diferencial hasta el precio que paga una empresa grande (Eurostat `nrg_pc_205`, banda 70-150 GWh/año, 38 semestres 2007-2026) | **Modelo F2** |
| Emisiones por MWh (huella de carbono) y % renovable | Huella de carbono futura del CPD | REE, emisiones de CO₂ y generación nacional mensual desde 2015 (comprobado en REData). Se pasa a cada CCAA con su factor relativo actual (`ree_co2_ccaa`) | **Modelo F3** |
| Precio del agua | Coste del agua de refrigeración | IPC del INE, subclase «Suministro de agua a través de sistemas de red» (tabla 76128): 298 meses, 2002-2026, comprobado. El nivel de partida en €/m³ por CCAA sale de la Estadística sobre el suministro y saneamiento del agua (INE, operación 285). No hay datos por municipio | **Modelo F4** |
| Precio del gas | Coste si el CPD genera con gas (cogeneración o trigeneración); en qué meses sale más barato que la red; variable explicativa de F2, porque el gas marca el precio eléctrico | MIBGAS, precio diario del mercado español (PVB), 2016-2026: los ficheros anuales se descargan (comprobado). Diferencial hasta el precio que paga una empresa: Eurostat `nrg_pc_203` (38 semestres) | **Modelo F5** |
| Clima de cada mes (temperatura, máxima, humedad, calor extremo) | Saber si los servidores pasarán calor con la refrigeración elegida; recomendar el modo de refrigeración por meses; PUE y agua mes a mes | NASA POWER, 30 años diarios (1996-2025) en 150 puntos de España, **ya descargados** en bronze (T media, máxima, mínima, humedad, lluvia y viento) | **Modelo F6** |
| Riesgo hídrico futuro | Pregunta «¿existe riesgo hídrico?» a 10-20 años | WRI Aqueduct 4.0, proyecciones de estrés hídrico para 2030 y 2050 (la línea base ya está en el warehouse) | **De fuera** |
| Producción fotovoltaica y eólica propia | Variables del CPD en el enunciado; reduce el coste y la huella | PVGIS (JRC, Comisión Europea): kWh por kWp en cada coordenada. Eólica: viento medio de 30 años con la curva de potencia de un aerogenerador tipo | **De fuera** y fórmula |
| Tiempo de los próximos días (operación diaria) | Aviso de ola de calor para la semana que viene | API de previsión de Open-Meteo (hasta 16 días) | **De fuera**: el tiempo de un día concreto no se puede predecir a meses vista; eso es trabajo de un servicio meteorológico |
| Población y talento | Índice (población y talento) | INE, Proyecciones de Población (operación 326) | **De fuera**: el INE ya la publica |
| Capacidad futura de la red | Disponibilidad energética | REE, Planificación eléctrica 2025-2030 (nudos que se refuerzan) | **De fuera**: es una decisión planificada, no una tendencia |
| Precio del suelo | Inversión inicial | MIVAU, valor tasado actual | **No se prevé**: el suelo se compra el primer año |

### 1.2 Lo que se calcula con las previsiones

| Lo que hay que dar | Cómo se obtiene |
|---|---|
| Qué municipios son más adecuados (puntuación y ranking) | **Modelo M1 · clasificador de viabilidad** (ya existe, `src/models/clasificador.py`) |
| Índice 0-100 por temas | Sistema experto: reglas y pesos por tema |
| **¿Pasarán calor los servidores?** (riesgo por mes) | Reglas sobre F6: la máxima del mes en un año caluroso (cuantil 90) y el bulbo húmedo, comparados con el límite de cada refrigeración. Ver 1.4 |
| **Calendario recomendado** («de tal mes a tal mes») | Reglas sobre F6 + F2 + F5: en cada mes, el modo de refrigeración más barato que mantiene los servidores en rango y, si hay gas, si conviene generar o comprar a la red. Ver 1.4 |
| PUE y agua de cada mes | Según el modo de refrigeración que toque ese mes (calendario) |
| Consumo eléctrico del CPD | `MW TI × carga × PUE(mes) × horas del mes` |
| Huella de carbono de cada año | consumo de la red × F3 en su CCAA + gas quemado × 0,202 t CO₂/MWh − renovable propia |
| Coste operativo de cada año | energía × F2 (o gas × F5 en los meses de autogeneración) + agua × F4 + personal + mantenimiento |
| ROI, VAN y retorno | flujos de caja año a año con los costes anteriores |
| Empleo generado | empleos por MW según el tipo de CPD (supuesto documentado) |

En total se entrenan **siete modelos**: el clasificador M1 y seis previsiones, F1 a F6.

Las seis previsiones **comparten el mismo código**: un único motor, `src/models/prevision.py`, con una configuración por serie. Mejorar el motor mejora las seis a la vez.

- F1 a F5 son una sola serie nacional cada una.
- F6 es la misma idea aplicada a 150 series, una por punto de clima. Cada municipio toma la de su punto más cercano, como ya hace el warehouse.

### 1.3 Comprobación con el enunciado (P3, «Sistema de Predicción Viabilidad Instalación CPD»)

| Lo que pide el enunciado | Qué lo cubre |
|---|---|
| Obj. 7 · Modelos predictivos con Machine Learning | M1 (clasificación) y F1-F6 (regresión), todos con gradient boosting |
| Obj. 8 · Simulador que evalúe escenarios | `simulador.py`: entradas del CPD (MW, PUE, refrigeración, WUE, % renovable, FV/eólica propia, vida útil…). Escenarios pesimista, base y optimista con los cuantiles 90, 50 y 10 de F1-F6 |
| Obj. 10 · Predicciones de evolución futura con series temporales | F1-F6, a 10 años |
| Objetivo general · Puntuación global de viabilidad | M1 + índice experto 0-100 |
| Objetivo general · Previsiones a corto y medio plazo sobre la sostenibilidad operativa | F1-F6 llevadas al CPD mes a mes (coste, agua, CO₂, riesgo de calor) |
| Climatología: «un clima más frío reduce significativamente los costes de refrigeración» | **F6** + calendario de refrigeración |
| Tipo de refrigeración: aire, evaporativa, adiabática, inmersión; PUE y WUE | Reglas de 1.4 sobre F6 |
| ¿Qué municipios son los más adecuados? | M1 + índice experto |
| ¿Qué impacto tendrá sobre los recursos locales? | Fórmula: consumo del CPD / demanda de la CCAA (F1 repartida con su peso en `ree_ccaa_anual`), y agua del CPD / consumo de agua de la CCAA (INE). No hay datos por municipio |
| ¿Hay suficiente disponibilidad energética? | MW libres de REE a 50 km (dato) + Planificación 2025-2030 (de fuera) |
| ¿Existe riesgo hídrico? | Aqueduct y SPI-12 (datos) + Aqueduct 2030/2050 (de fuera) + meses de refrigeración por agua (F6) |
| ¿Cómo evolucionará la demanda eléctrica en 10 años? | **F1** (+ escenario con los CPD en cartera) |
| ¿Cuál será el coste operativo? | Fórmula con **F2** (electricidad), **F5** (gas) y **F4** (agua) |
| ¿Cuál será el ROI? | Fórmula: flujos de caja con los costes anteriores |
| ¿Qué zonas tienen menor riesgo regulatorio o ambiental? | Regulación por CCAA, espacios protegidos y riesgos (datos) dentro del índice experto |
| Impacto ambiental: huella de carbono, emisiones indirectas | **F3** y **F5** × consumo; las emisiones indirectas (construcción y equipos) con un factor por MW de la literatura |
| Impacto socioeconómico: empleo, inversión inducida | Ratios por MW y multiplicador de la inversión (supuestos citados) |

**Resultado:**

- **Ningún punto del enunciado se queda sin cubrir.**
- **El gas no aparece en el enunciado.** Se añade porque el equipo lo pide y porque hace falta para dos cosas: la opción de cogeneración o trigeneración del simulador y explicar el precio eléctrico (F2).
- **Datos que pide el enunciado y no existen en abierto:** consumo eléctrico y de agua por municipio, calidad del agua, PIB municipal y precio del suelo industrial.
  - Se sustituyen por aproximaciones: demanda de la CCAA, estrés hídrico de Aqueduct, renta y empresas, y valor tasado de la vivienda.
  - En la memoria se declaran como limitación.
  - No se pueden predecir porque no hay historia de la que aprender.

### 1.4 Reglas de refrigeración sobre F6 (sistema experto)

Los umbrales se toman de ASHRAE TC 9.9 y de fichas de fabricantes, se citan en la memoria y se guardan en un solo diccionario de `simulador.py` para poder cambiarlos.

**Rango de los servidores.** Según ASHRAE (clase A1), el aire de entrada a los servidores debe estar entre 18 y 27 °C (recomendado) y nunca por encima de 32 °C (máximo admisible).

**Qué modos de refrigeración sirven cada mes,** según el clima previsto:

| Modo | Sirve cuando… | Coste |
|---|---|---|
| Aire exterior (*free cooling*) | la temperatura exterior está por debajo de unos 20-24 °C | el más barato (PUE ≈ 1,1-1,2) |
| Adiabática o evaporativa | el bulbo húmedo está por debajo de unos 21-24 °C | barata, pero gasta agua (WUE alto) |
| Enfriadoras mecánicas | siempre funcionan | caras (PUE ≈ 1,4-1,6) |
| Inmersión líquida | aguanta máximas exteriores de unos 40-45 °C con aerorrefrigeradores | PUE ≈ 1,05 |

**Riesgo de calor por mes, según el modo de refrigeración elegido:**

- **Verde:** la máxima del mes en un año caluroso (cuantil 90 de F6) no pasa del límite de diseño.
- **Ámbar:** lo pasa en el cuantil 90, pero no en la mediana.
- **Rojo:** lo pasa incluso en un año normal. Ejemplo de mensaje: «con aire exterior, aquí los servidores pasarían calor en julio y agosto».

**Calendario recomendado.** Cada mes se elige el modo más barato que da riesgo verde. Los meses seguidos que comparten modo se agrupan en tramos, por ejemplo:

> «Aire exterior de noviembre a abril, adiabática en mayo, junio, septiembre y octubre, enfriadoras en julio y agosto.»

**Gas o red.** Si el CPD tiene trigeneración:

- Generar 1 MWh con gas cuesta, más o menos: precio del gas (F5) / rendimiento eléctrico + CO₂ (precio de la tonelada × 0,202 t/MWh de gas).
- Ese coste se compara cada mes con el precio de la red (F2).
- El calor que sobra produce frío por absorción, así que la trigeneración rinde más justo en los meses calurosos.
- Resultado de ejemplo: «gas mejor que red de diciembre a febrero».

**Mantenimiento.** Se recomienda hacerlo en los meses de menos carga térmica y precio eléctrico más bajo.

## 2. Algoritmo común: gradient boosting de scikit-learn

Los siete modelos usan el mismo algoritmo, **`HistGradientBoosting`**: `Classifier` para M1 y `Regressor` para F1-F6.

Por qué este y no otro:

- Ya ganó en la fase 4 a la regresión logística y al Random Forest.
- Viene con scikit-learn: no hay que instalar nada.
- Acepta valores vacíos sin rellenarlos.
- Admite **restricciones monótonas**, útiles para meter criterio experto en M1.
- Con `loss="quantile"` da **bandas de incertidumbre** y años calurosos en F1-F6 sin cambiar de algoritmo.
- En clase se cita el gradient boosting tanto para clasificar como para hacer previsiones.

**Su punto débil:** un árbol no extrapola, así que no sabe seguir una tendencia más allá de los valores que ha visto. Para evitarlo:

- **F1-F5 (precios y cantidades):** se predice la **variación interanual en logaritmo** (`log(y_t) − log(y_t−12)`) y el nivel se reconstruye a partir de esa variación.
- **F6 (temperaturas, que pueden ser negativas):** se separan la **tendencia de calentamiento** de cada punto, una recta ajustada solo con el bloque de entrenamiento, y la **anomalía** del mes respecto a esa recta. Gradient boosting predice la anomalía (estacionalidad, variabilidad y años calurosos) y la recta prolonga el calentamiento.

**Referencias, que no son modelos nuevos sino la marca que hay que batir:**

- **M1:** ordenar por población.
- **F1-F5:** repetir el mismo periodo del año anterior y Holt-Winters (statsmodels, ya instalado).
- **F6:** la climatología del mes, es decir, la media de ese mes en los años de entrenamiento más la tendencia.

Si gradient boosting no gana a su referencia en la prueba, se dice en la memoria y se usa la referencia.

**Contraste externo,** que no sustituye al modelo:

- F1 y F3 se comparan con el PNIEC 2030 (demanda; 81 % de electricidad renovable).
- F2 y F5 se comparan con los futuros de OMIP y de MIBGAS.
- F6 se compara con las proyecciones regionales de AdapteCCa (CMIP6).

Si un modelo se aleja mucho de esas cifras, se explica por qué.

## 3. Reserva de datos 60-20-20

Las tres partes se separan **antes** de mirar nada:

- **Entrenamiento (60 %):** para aprender.
- **Validación (20 %):** para elegir el modelo y los ajustes.
- **Prueba (20 %):** se usa **una sola vez**, al final.

En las series temporales el corte es **por orden de tiempo**, nunca al azar; si no, el modelo vería el futuro.

| Modelo | Datos | Entrenamiento 60 % | Validación 20 % | Prueba 20 % |
|---|---|---|---|---|
| M1 viabilidad | 8.135 municipios | 4.985 (51 con CPD) | 1.599 (16) | 1.551 (17) |
| F1 demanda | 154 meses | 2014-01 → 2021-08 | 2021-09 → 2024-03 | 2024-04 → 2026-10 |
| F2 precio eléctrico | 155 meses | 2014-01 → 2021-09 | 2021-10 → 2024-04 | 2024-05 → 2026-11 |
| F3 emisiones/MWh | 143 meses | 2015-01 → 2022-02 | 2022-03 → 2024-07 | 2024-08 → 2026-11 |
| F4 precio del agua (IPC) | 298 meses | 2002-01 → 2016-11 | 2016-12 → 2021-11 | 2021-12 → 2026-10 |
| F5 precio del gas (MIBGAS) | 131 meses | 2016-01 → 2022-07 | 2022-08 → 2024-09 | 2024-10 → 2026-11 |
| F6 clima | 360 meses × 150 puntos | 1996-01 → 2013-12 | 2014-01 → 2019-12 | 2020-01 → 2025-12 |

- **M1:** se usa la partición de `src/models/split.py`, estratificada por la etiqueta y agrupada por provincia (semilla 178).
- **F4 y F5:** se modela la serie nacional y se aplica al nivel actual de cada CCAA (F4) o al diferencial de Eurostat (F5), igual que en F2.
- **F6:** los 150 puntos están en los tres bloques. El corte es por años, porque lo que se quiere saber es si acierta años que no ha visto. Los 6 años de prueba (2020-2025) son los más calurosos de la serie, así que es la prueba más exigente.

Lo que no hay que olvidar:

- F2 y F5 tienen el pico de la crisis energética de 2022 en la validación y no en el entrenamiento. Es una prueba dura pero honesta: el modelo no la ha visto.
- En F1 la COVID (2020) se marca con una variable indicadora.
- En F1-F5 la prueba cubre unos 2,5 años. Más allá, la previsión es una extrapolación y se presenta con su banda de incertidumbre, que se ensancha con el horizonte.

## 4. Plan de entrenamiento para mejorar los modelos

**Regla general:**

- Cada paso se mide solo en validación (en M1, también con la validación cruzada por provincia dentro del 60 %).
- Un cambio se queda solo si mejora la métrica. Si no, se descarta y se anota.
- La prueba no se toca hasta el final.
- Cada ejecución guarda sus métricas en `docs/modelo/metricas_<modelo>.json` para comparar versiones.

### M1 · Viabilidad (métrica: PR-AUC y recall@50)

Punto de partida (2026-11-30):

| Métrica | Modelo | Ordenar por población |
|---|---|---|
| PR-AUC en validación | 0,438 | 0,481 |
| PR-AUC en validación cruzada | 0,431 ± 0,109 | 0,455 |
| PR-AUC en validación temporal | 0,023 | 0,045 |

El modelo todavía no supera a ordenar por población.

1. **Etiqueta.** Probar «sitio elegido» = CPD operativo **o** en cartera: de 84 a 115 municipios positivos. Los 31 nuevos se apartan para la validación temporal. *Decisión del equipo.*
2. **Menos variables.** Quitar las que no aportan nada en la importancia por permutación y uno de cada par redundante: de 104 a unas 30 (selección «integrada», vista en clase).
3. **Restricciones monótonas** con criterio experto: MW libres (↑), distancia al nudo (↓), riesgo sísmico, de inundación e hídrico (↓), fibra y 5G (↑).
4. **Ajuste de hiperparámetros:** `learning_rate`, `max_leaf_nodes`, `min_samples_leaf`, `l2_regularization` y `max_iter` con parada temprana. Búsqueda aleatoria de unas 60 combinaciones, con validación cruzada por provincia.
5. **Desbalance:** comparar `class_weight="balanced"` con no usarlo, y calibrar la probabilidad (isotónica) con la validación.
6. **Final:** reentrenar con entrenamiento + validación y medir **una vez** en prueba y en la validación temporal.

### F1-F5 · Series de energía, agua y gas (métricas: MAPE y MAE a 12 meses)

Los pasos son los mismos para las cinco series. Lo que cambia en cada una es su configuración: retardos y variables externas.

1. **Referencias:** repetir el mismo periodo del año anterior y Holt-Winters.
2. **Primer modelo:**
   - Objetivo: la variación interanual en logaritmo.
   - Variables: mes, retardos de 1, 2, 3, 12 y 24 meses, medias móviles de 3 y de 12, y días laborables.
   - En F1, además, el indicador de COVID.
3. **Variables cruzadas,** solo si mejoran la validación:
   - En F2, el gas (F5), el % renovable (F3) y la demanda (F1).
   - En F3, el % de hidráulica.
   - Si una serie usa otra, al prever el futuro se encadenan: primero F1, F3 y F5, después F2.
   - Si encadenar empeora la previsión, cada serie usa solo su propia historia.
4. **Ajuste de hiperparámetros** con `TimeSeriesSplit` (ventana creciente) dentro del 60 %.
5. **Previsión recursiva:** cada mes previsto alimenta los retardos del siguiente. Se mide el error según el horizonte (1, 6, 12 y 24 meses) en validación.
6. **Bandas:** dos modelos más del mismo tipo con `loss="quantile"` (cuantiles 10 y 90).
7. **Final:** medir **una vez** en prueba. Después, reentrenar con toda la historia y prever hasta 2036.
8. **De la serie al CPD,** con sumas y no modelos:
   - F2 y F5 + los diferenciales de Eurostat dan lo que pagaría el CPD.
   - F3 × el factor relativo de la CCAA da la huella de carbono local.
   - F1 + los MW en cartera da el escenario «con la nueva ola de CPD» (7.459 MW declarados en 51 de 83 proyectos).

### F6 · Clima mensual

**Métricas:**

- Error medio de la temperatura media y de la máxima del mes (MAE, en °C).
- **Acierto de los meses de riesgo:** en prueba (2020-2025), cuántos meses que de verdad superaron 35 °C de máxima marca el cuantil 90.

**Pasos:**

1. **Preparar las salidas** a partir de los datos diarios de cada punto y mes:
   - temperatura media;
   - máxima del mes;
   - bulbo húmedo medio (con la fórmula de Stull a partir de temperatura y humedad);
   - días con más de 35 °C.
2. **Referencia:** la climatología del mes más la tendencia.
3. **Primer modelo:**
   - Objetivo: la anomalía respecto a la tendencia del punto.
   - Variables: mes, latitud, longitud, altitud, distancia a la costa y anomalías del mismo punto 1, 2, 3 y 12 meses antes.
4. **Ajuste de hiperparámetros** con `TimeSeriesSplit` por años dentro del 60 %.
5. **Cuantiles 10, 50 y 90:** año fresco, normal y caluroso. El 90 es el que decide si los servidores «pasan calor».
6. **Final:** medir **una vez** en prueba (2020-2025). Después, reentrenar con los 30 años, prever cada mes de 2027-2036 en los 150 puntos y comparar con AdapteCCa.
7. **De F6 al CPD:** riesgo de calor, calendario de refrigeración, PUE y agua de cada mes (reglas de 1.4).

### Mejora continua (después de la entrega)

- Cuando la ingesta traiga meses nuevos de REE, OMIE, MIBGAS, INE o NASA POWER, o CPD nuevos, se vuelve a ejecutar el motor con los mismos cortes y se compara con las métricas guardadas.
- El modelo nuevo se publica en gold **solo si no empeora** (la misma idea que el build atómico del warehouse).
- Cada mes que llega se compara con lo que se había previsto. Ese error real es la mejor medida de si el motor funciona.

## 5. Entregables

**Datos nuevos que hay que ingerir:**
- Precio mayorista desde 2014 (ampliar `src/ingest/ree.py`).
- Emisiones y generación mensual de REE desde 2015.
- MIBGAS 2016-2026 (ficheros anuales).
- Eurostat `nrg_pc_205` y `nrg_pc_203`.
- IPC del agua (INE, tabla 76128) y precio del agua por CCAA (INE, operación 285).
- Proyecciones de Aqueduct 2030/2050 y PVGIS.
- Proyecciones de población del INE.

El clima diario (NASA POWER) ya está descargado. AdapteCCa y los futuros de OMIP y MIBGAS solo se usan para contrastar.

**Código:**
- `src/models/prevision.py`: nuevo, el motor F1-F6 con las referencias, los cuantiles y una configuración por serie.
- `src/models/clasificador.py`: ampliado con los pasos 1-5 de M1.
- `src/models/simulador.py`: nuevo, cálculo mes a mes de refrigeración (riesgo, calendario, PUE y agua), consumo, gas o red, CO₂, coste, ROI y empleo, usando F1-F6 y las proyecciones externas.

**Salidas en `data/gold/`:**
- `ranking_municipios.parquet`.
- `prevision_series.parquet`: F1-F5, una fila por serie, mes y cuantil.
- `prevision_clima.parquet`: F6, una fila por punto, mes, variable y cuantil.

**Tests:**
- Los cortes temporales no tienen fuga (ninguna fecha de prueba es anterior a la última de entrenamiento).
- Las reglas de refrigeración dan lo esperado en casos conocidos. Por ejemplo, un julio de Sevilla con aire exterior debe salir en rojo.
- El simulador da lo esperado en casos conocidos.

## 6. Lo implementado y lo que cambió respecto al plan

Código: `src/ingest/{ree,ree_co2,mibgas,eurostat_precios,ine_ipc}.py` → `src/etl/series_modelos.py` (silver) → `src/models/prevision.py` (gold y [10_modelos_prevision.md](10_modelos_prevision.md)); M1 en `src/models/clasificador.py`. Tests en `tests/test_prevision.py`.

- **Se entrena solo con el 60 %, también para la prueba.** Por indicación expresa, todos los modelos (M1 y F1-F6) se miden en prueba con el modelo entrenado **solo** con el bloque de entrenamiento; los meses de validación entran como historia (retardos), no para reentrenar. La previsión hasta 2036 y el modelo guardado de M1 también son los del 60 %; `--reentrenar-todo` reentrena con el 100 % solo para la previsión final. (La fase 5 de Marc, `forecasting.py`, reentrena con entrenamiento + validación antes de la prueba: son criterios distintos y conviven.)
- **Objetivo de F1-F5.** La variación interanual en logaritmo hacía estallar la previsión recursiva del gas y del precio (el 60 % acaba en la subida de 2021-2022 y cada año se multiplicaba por el anterior: 11 millones de €/MWh en 2036). Se cambió a **cada mes respecto a la media del último año** (en logaritmo), con dos salvaguardas: la predicción no sale del rango visto en entrenamiento y el nivel no sale del rango de la historia ×/÷ 2.
- **Bandas.** Los cuantiles encadenados daban bandas sin sentido. Ahora los cuantiles 10 y 90 se calculan sobre el camino central y se **calibran en validación** (conformalized quantile regression) para cubrir el 80 %, abriéndose con la raíz del horizonte. La banda se centra en el método que usa la aplicación.
- **Referencias.** Las de `forecasting.py` (ingenuo estacional y media de cada mes en 3 años); para F6, climatología + tendencia y media de 3 años. Holt-Winters ya lo compara la fase 5 de Marc.
- **Resultado de la regla del 5 %:** gradient boosting gana solo en F4 (agua). En F1, F2, F3, F5 y F6 la aplicación usa la referencia, porque el modelo no la mejora en validación. En F6 los cuantiles del modelo sí se usan: dan el año caluroso (p90), que avisa del 95 % de los meses de prueba que pasaron de 35 ºC.
- **M1.** Hecho: pasos 2 (30 variables, por importancia fuera de pliegue dentro del 60 %), 4 (rejilla de 48 combinaciones con validación cruzada por provincia dentro del 60 %) y 5 (pesos de clase). Gana en validación (0,447 frente a 0,438) y se usa; en prueba, PR-AUC 0,618 frente a 0,450 de ordenar por población. **No hecho:** el cambio de etiqueta (decisión del equipo), las restricciones monótonas y la calibración isotónica (con 51 positivos en entrenamiento se sobreajusta).
