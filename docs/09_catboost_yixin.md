# 09 · CatBoost con movilidad para la priorización de emplazamientos de CPD

## 1. Objetivo y versión entregada

En este informe, la versión final de la rama `yixin-model` es **CatBoost con 107
variables**. El modelo asigna una puntuación a cada municipio para ayudar
a ordenar los emplazamientos que superan un cribado territorial. Entrena
con la etiqueta `tiene_cpd_operativo`: identifica el perfil de los municipios
que ya tienen al menos un CPD operativo. La puntuación de 0 a 1 expresa
afinidad con ese perfil y se usa como referencia de orden.

La ejecución del 05/12/2026 produjo una puntuación para los **8.135
municipios** de la instantánea Gold. En el conjunto de prueba, el modelo
obtuvo **0,5215 de PR-AUC** y recuperó **14 de 17** positivos en los primeros
50 puestos. El ranking se generó en el entorno local y su uso en este
informe se limita a la evaluación fuera de la web de cliente.

## 2. Por qué se eligió CatBoost

Los datos tienen una fila por municipio y combinan variables numéricas de
electricidad, clima, conectividad y demografía. Los árboles de CatBoost
permiten aprender relaciones no lineales e interacciones entre esas
variables. Su tratamiento de los nulos numéricos permite utilizar las
tablas con coberturas distintas sin convertir un dato ausente de educación
o empleo en un cero. La búsqueda se acotó a árboles de profundidad 3 y 4
porque el bloque de entrenamiento solo contiene **51 positivos**.

La clase positiva supone el 1,03 % del conjunto (84 de 8.135). Una
predicción constante de «sin CPD» acertaría aproximadamente el 99 % de los
municipios sin recuperar ningún positivo. Para elegir la configuración
se utilizó la precisión media, calculada con `average_precision_score` y
denominada PR-AUC en los resultados. El **Recall@50** mide la proporción de
positivos que aparecen entre los 50 primeros municipios.

## 3. Variables y procedencia

El modelo conserva las 104 variables de la tabla limpia original y añade
tres de movilidad y empleo. La lista exacta y su orden están registrados
en `predictoras` dentro del JSON de métricas.

| Grupo | Ejemplos de indicadores utilizados |
|---|---|
| Electricidad | Capacidad libre del nudo cercano y capacidad máxima a 25 y 50 km, distancias a nudos y subestaciones, centrales cercanas y CO₂ por MWh. |
| Clima, agua y riesgos | Temperaturas, días de calor extremo, condiciones de refrigeración con aire exterior, estrés hídrico, sequías, distancia a embalses, inundabilidad T100, sismicidad y superficie quemada. |
| Conectividad y accesos | Cobertura de fibra y 5G, distancia a un punto de intercambio de Internet, cables submarinos y distancias a autopistas, aeropuertos y puertos. |
| Población, educación y economía | Población municipal y a 50 km, crecimiento, estructura por edades, renta, paro aproximado, empresas y sus sectores, y cuatro porcentajes de nivel educativo. También se incluyen la distancia a universidades y el número de universidades cercanas. |
| Territorio y registros incompletos | Suelo industrial, valor tasado de vivienda como aproximación al coste del suelo, regulación autonómica provisional y marcas de datos ausentes. |

Las tres variables incorporadas se obtuvieron del INE:

| Variable | Cálculo y referencia | Municipios con valor |
|---|---|---:|
| `pct_nacidos_otro_municipio_espana` | Residentes nacidos en otro municipio español / población residente × 100. Censo 2025. | 8.132 |
| `pct_nacidos_extranjero` | Residentes nacidos en el extranjero o en antiguos territorios españoles, según la categoría del INE / población residente × 100. Censo 2025. | 8.132 |
| `pct_ocupados_trabajan_mismo_municipio` | Ocupados que viven y trabajan en el mismo municipio / ocupados residentes de al menos 16 años × 100. Censo 2024. | 7.326 |

La procedencia se mide por lugar de nacimiento. El indicador de empleo es
una foto de residencia y trabajo en el mismo año. La retención de las
mismas personas a lo largo del tiempo requeriría datos longitudinales.
El INE publica las celdas de la matriz residencia–trabajo a partir de cinco
ocupados; la falta de una celda o del denominador se conserva como nulo.
[Fuentes del INE](01_origen_datos.md)

El flujo utiliza archivos oficiales en Bronze, `municipio_movilidad.parquet`
en Silver y `features_movilidad.parquet` en Gold. La unión con la tabla del
modelo usa el código INE como texto de cinco dígitos, conserva los ceros
iniciales y exige una fila por municipio. Se mantienen los tres municipios
sin datos de nacimiento y los 809 sin dato de empleo local.
[Almacenamiento y unión con Gold](02_data_warehouse.md)

## 4. Entrenamiento y ajustes realizados

Los municipios se separaron por provincia con la semilla 178. La versión
ampliada conserva exactamente la partición de la versión de referencia de
104 variables. Se excluyeron del entrenamiento los identificadores, las
coordenadas y los campos que revelan la existencia de CPD operativos o en
cartera, incluidos sus recuentos y potencias.

| Bloque | Municipios | Con CPD operativo | Uso |
|---|---:|---:|---|
| Entrenamiento | 4.985 | 51 | Ajustar cada configuración. |
| Validación | 1.599 | 16 | Seleccionar la configuración por PR-AUC. |
| Prueba | 1.551 | 17 | Medir el rendimiento tras ajustar con entrenamiento y validación. |

Primero se entrenó la versión de referencia de 104 variables. Un ensayo
posterior mezcló su ranking con el de población. En los cuatro pliegues
internos de entrenamiento, ordenar solo por población obtuvo mayor PR-AUC
media que las mezclas ensayadas. La mezcla no se incorporó al modelo
exportado. La población se conservó como referencia para la comparación.

Después se añadieron los tres indicadores del INE y se volvió a comparar
la profundidad y la ponderación de clases. Se mantuvieron fijas 400
iteraciones, una tasa de aprendizaje de 0,05 y una regularización L2 de 5.

| Configuración en la variante de 107 variables | PR-AUC de validación | Aciertos en el top 50 de validación |
|---|---:|---:|
| Profundidad 3, sin ponderación adicional | 0,4655 | 10 de 16 |
| Profundidad 3, `SqrtBalanced` | 0,4689 | 11 de 16 |
| **Profundidad 4, sin ponderación adicional** | **0,4998** | **12 de 16** |
| Profundidad 4, `SqrtBalanced` | 0,4951 | 11 de 16 |

La configuración exportada es profundidad **4**, **sin ponderación de
clases**. La versión de 104 variables había seleccionado `SqrtBalanced`.
Por tanto, el cambio de rendimiento entre las dos versiones refleja tanto
las nuevas columnas como la nueva selección de ponderación. Atribuir la
mejora a cada factor exigiría repetir la comparación con parámetros fijos.

## 5. Expectativas y resultados observados

Las expectativas describen lo que se buscaba comprobar. No se fijó un
umbral contractual de aceptación en estos ensayos.

| Qué se esperaba comprobar | Qué ocurrió |
|---|---|
| Incorporar señales territoriales de origen y empleo local con una cobertura útil. | Se añadieron tres variables. Las dos de nacimiento cubren el 99,96 % de los municipios y la de empleo local, el 90,06 %. Se conservaron las filas sin dato. |
| Mejorar la ordenación de los CPD operativos frente a la versión de 104 variables. | La PR-AUC de prueba pasó de **0,5047 a 0,5215**. Los aciertos entre las primeras 50 posiciones pasaron de **12 a 14**. |
| Aportar una señal útil al revisar posibles nuevos emplazamientos. | En el ejercicio de cartera, la PR-AUC pasó de **0,0177 a 0,0328** y los aciertos en el top 50 de **2 a 4**. Ordenar por población obtuvo **0,0453** y **6** aciertos. La evidencia de mejora frente a población sigue siendo insuficiente para ese ejercicio. |
| Cambiar la lista de candidatos cuando aumente la potencia requerida. | En el cribado con PUE 1,3, la lista bajó de **5.330 a 4.955** municipios al pasar de 26 a 65 MW totales. La potencia actúa en el filtro; la puntuación que emite el clasificador para cada municipio permanece fija con la misma instantánea. |

| Evaluación | CatBoost con 107 variables | Población |
|---|---:|---:|
| Validación de CPD operativo, PR-AUC | 0,4998 | 0,4812 |
| Prueba de CPD operativo, PR-AUC | 0,5215 | 0,4503 |
| Prueba de CPD operativo, Recall@50 | 82,35 % (14 de 17) | 82,35 % (14 de 17) |
| Primer CPD planificado o en construcción, PR-AUC | 0,0328 | 0,0453 |
| Primer CPD planificado o en construcción, Recall@50 | 12,90 % (4 de 31) | 19,35 % (6 de 31) |

El ejercicio de cartera evalúa **8.051 municipios sin CPD operativo**, de
los cuales 31 tienen un primer proyecto en construcción o planificado. Se
obtuvieron puntuaciones fuera de muestra en cinco pliegues por provincia.
El estado de cada proyecto sirve como aproximación a una futura apertura.
Las variables territoriales se observan en una instantánea y la evaluación
reutiliza casos ya conocidos. Las métricas cuantifican coincidencias con
proyectos en cartera; la potencia y la viabilidad real de esos proyectos
no forman parte de la etiqueta.

## 6. Resultado en los escenarios de emplazamiento

El cribado compara la potencia total del escenario (`MW TI × PUE`) con la
capacidad libre histórica máxima de un solo nudo a 50 km. La instantánea
de REE del proyecto es del 03/11/2026. Para la comparación se exigen datos
de capacidad, estrés hídrico e inundabilidad T100. Entre los elegibles,
la regla promedia percentiles de margen eléctrico favorable, bajo estrés
hídrico y baja inundabilidad. En el escenario de prioridad hídrica se
duplica el peso del estrés. La ordenación híbrida asigna el mismo peso al
percentil de la regla y al percentil del modelo. El código INE resuelve los
empates. La señal base exportada no lleva una penalización por saturación
de CPD.

| Escenario | Elegibles | Proyectos de cartera elegibles | Solo reglas, aciertos top 50 | Reglas + modelo, aciertos top 50 | Primer municipio con reglas + modelo |
|---|---:|---:|---:|---:|---|
| 20 MW TI × 1,3 = 26 MW | 5.330 | 23 | 0 | 3 | Culleredo |
| 50 MW TI × 1,3 = 65 MW | 4.955 | 22 | 0 | 3 | Culleredo |
| 26 MW, prioridad hídrica | 5.330 | 23 | 0 | 4 | Cáceres |

Los escenarios generan prioridades municipales para los supuestos
indicados. La disponibilidad de conexión y agua del terreno requiere
verificación específica. El estrés hídrico es un indicador territorial y
T100 describe la zona inundable cartografiada alrededor del centroide.
Estos resultados respaldan el uso de la puntuación como complemento del
cribado en los escenarios probados; la mejora frente a otras referencias
requiere más casos independientes.

## 7. Archivos, ejecución y evidencia

| Archivo | Contenido |
|---|---|
| [`src/models/catboost_yixin.py`](../src/models/catboost_yixin.py) | Entrenamiento, evaluación por provincia, escenarios y exportación. |
| [`src/ingest/ine_movilidad.py`](../src/ingest/ine_movilidad.py), [`src/etl/movilidad.py`](../src/etl/movilidad.py), [`src/warehouse/export_movilidad.py`](../src/warehouse/export_movilidad.py) | Descarga, limpieza y publicación de los tres indicadores del INE. |
| `data/gold/modelo_catboost_yixin_movilidad.cbm` | Modelo ajustado con todos los municipios después de la evaluación. |
| `data/gold/ranking_catboost_yixin_movilidad.parquet` | 8.135 filas con INE, municipio, provincia, puntuación base y versión. |
| `data/gold/particion_catboost_yixin_movilidad.parquet` | Asignación por INE a entrenamiento, validación y prueba. |
| `data/gold/metricas_catboost_yixin_movilidad.json` | Variables, huellas SHA-256 de los datos, configuraciones, métricas y resultados de escenarios fuera de muestra. |

Se usaron Python 3.12.10, CatBoost 1.2.10 y scikit-learn 1.9.1. Desde la
raíz de la rama, con `features.parquet` y `features_modelo.parquet` en Gold:

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-catboost.txt
python -m src.ingest.ine_movilidad
python -m src.etl.movilidad
python -m src.warehouse.export_movilidad
python -m src.models.catboost_yixin --movilidad
```

Con el parquet de movilidad ya presente, basta con ejecutar el último
comando. En la ejecución original se descargaron los archivos con
PowerShell y los certificados de Windows. Se verificaron la lectura
desde esos archivos, las uniones, el entrenamiento y la recarga del
modelo. La descarga Python desde una caché vacía queda sin verificar
en este equipo. Los resultados pueden demostrarse con los tres escenarios
del informe y los archivos de Gold.
