# Elección de los modelos

Comparativa final entre los modelos de los tres integrantes (Arnau, Marc y
Yixin) para decidir con cuáles se queda el proyecto. Cada uno hizo los modelos
que le parecieron, sin repartir tareas, para que salieran ideas distintas. Por
eso hay tareas con modelos de los tres y tareas con modelos de una sola
persona. Todas pasan por las mismas reglas.

Datos de origen: [informe.md](informe.md) (validación oficial y prueba) y
[robustez.md](robustez.md) (validación con varios cortes).

## Qué se ha comparado

| Integrante | Tareas | Candidatos |
|---|---|---|
| Arnau | demanda, viabilidad, precio mensual, CO2, gas, agua, temperatura, calor extremo | gradient boosting recursivo (F1-F5), gradient boosting de clima sobre la anomalía (F6), climatología + tendencia, regresión logística, Random Forest y gradient boosting de viabilidad |
| Marc | temperatura, lluvia, calor extremo, humedad, demanda, precio diario, población | regresión con tendencia y mes, Holt-Winters, SARIMA, regresión con calendario, Holt-Winters semanal, tendencia lineal, tendencia amortiguada, regresión global de población |
| Yixin | demanda, viabilidad | SARIMA (1,0,1)(0,1,1)12 sobre el logaritmo, CatBoost con las variables de movilidad del INE |

En total hay 32 modelos (20 de Marc, 10 de Arnau y 2 de Yixin) y 37 referencias
sin modelo en 12 tareas. Dos de esas referencias son de Arnau: climatología +
tendencia, en temperatura y en calor extremo. Las variables de movilidad de Yixin se añaden a **todos** los
clasificadores, no solo al suyo, para que la comparación sea justa.

Se han buscado modelos en todas las ramas. Los de Yixin están en `main`
(`src/models/candidatos/yixin.py`). Los de Marc vienen de `marc-forecasting` y
los de Arnau de `arnau-modelos`: los dos están escritos con la interfaz de la
prueba común en `src/models/candidatos/`. Los cambios de Arnau sobre el trabajo
de Yixin, en la tabla de resultados, el simulador y las previsiones por
comunidad, no tocan ningún modelo de predicción. Por eso no cambian esta
comparación.

## Cómo se decide

1. **Validación oficial.** Partición 60/20/20 en orden temporal (o por
   provincias en viabilidad), con RMSE en las series y PR-AUC en viabilidad.
2. **Validación con varios cortes.** Se repite lo mismo en 3 cortes de la
   serie, o en los 4 grupos de provincias de viabilidad, sin tocar la prueba. El
   último corte es la validación oficial, así que esta media la incluye. Se
   añade porque una sola ventana puede dar un ganador por suerte, como pasa en
   demanda y en agua.
3. **Prueba.** Se enseña para ver si el resultado se mantiene, pero no se usa
   para elegir.

La regla (`python -m src.models.eleccion`, que escribe
[elegidos.json](elegidos.json)):

- **Se usa el mejor modelo si, con varios cortes, no es peor que la mejor
  referencia sin modelo.** Si predice igual, nos quedamos con el modelo: sigue
  la tendencia a 10 años y se puede reentrenar con datos nuevos, cosa que una
  regla fija no hace.
- Si además mejora la referencia un 5 % en las dos validaciones, se dice que
  **gana claro**. Si no, es un **empate** y se dice así.
- Si todos los modelos son peores, o no se pueden entrenar con los datos que
  hay, se usa la mejor referencia sin modelo de los cortes.

## Resultado

| Tarea | Usamos | De quién | Mejora con varios cortes / oficial | Veredicto |
|---|---|---|---|---|
| población | **regresión global** | Marc | +7,6 % / +10,0 % | gana claro |
| CO2 | **gradient boosting** | Arnau | +6,6 % / −5,5 % | empate (pasa con varios cortes, no en la oficial) |
| demanda | **SARIMA logarítmico** | Yixin | +2,1 % / −20,5 % | empate |
| calor extremo | **SARIMA** | Marc | +1,6 % / +0,3 % | empate |
| viabilidad | **CatBoost con movilidad** | Yixin | +1,5 % / +4,4 % | empate |
| humedad | **regresión con tendencia** | Marc | +1,4 % / +4,5 % | empate |
| temperatura | **SARIMA** | Marc | +0,7 % / −0,3 % | empate |
| precio diario | **regresión con calendario** | Marc | +2,0 % / −13,5 % | empate |
| lluvia | media de cada mes | regla sin modelo | mejor modelo: Holt-Winters (Marc), −0,4 % | los modelos son peores |
| gas | media de los 3 últimos años | regla sin modelo | mejor modelo: gradient boosting (Arnau), −0,7 % | los modelos son peores |
| agua | repetir el último año | regla sin modelo | mejor modelo: gradient boosting (Arnau), −36,7 % | los modelos son peores |
| precio mensual | media de los 3 últimos años | regla sin modelo | mejor modelo: gradient boosting (Arnau), −39,9 % | los modelos son peores |

**Usamos modelo en 8 de las 12 tareas** (5 de Marc, 2 de Yixin y 1 de Arnau).
En las otras 4, los modelos predicen peor que una regla sencilla. Solo dos modelos ganan con claridad: población y, con varios cortes,
CO2. Los demás empatan con la regla. No es un fallo de los modelos: con series
cortas, de 131 a 360 meses, y con pocos municipios con CPD (84), las reglas
sencillas son difíciles de batir. Lo contamos tal cual en la memoria.

### Demanda: por qué el SARIMA de Yixin y no el de Marc

El SARIMA de Marc gana la validación oficial con mucha ventaja (+30 %). Esa
ventana va de septiembre de 2021 a marzo de 2024, justo la crisis energética, y
el SARIMA acierta su forma. En la prueba de 2024 a 2026 queda peor que tres
referencias (1.347 GWh de RMSE frente a 779 de la media de cada mes). Con
varios cortes, el corte de mayo de 2020 lo hace entrenar justo después del
confinamiento, y su previsión se dispara (4.428 GWh de RMSE). El Holt-Winters
de Marc tiene el mismo problema. Ganó por la ventana, no por ser mejor.

El SARIMA logarítmico de Yixin es el mejor modelo de demanda con varios cortes
y en la prueba (682 GWh, el más bajo). Mejora la referencia solo un 2,1 %, así
que es un empate y no una victoria clara. Su previsión a 10 años acaba en un
perfil estacional casi constante.

### Agua: por qué no el gradient boosting

La validación oficial cae en 2017-2021, cuando el IPC del agua casi no se
movió. Ahí cualquier método que repita el último valor acierta, y el modelo de
Arnau gana un 51 % sobre errores de décimas. En los otros cortes, con subidas
de precio, pierde un 37 %. En la prueba empata con repetir el último año (8,1
frente a 8,5).

### Viabilidad: CatBoost con movilidad

- CatBoost (Yixin) es el mejor clasificador en las tres comprobaciones: PR-AUC
  de 0,502 en validación, 0,448 con varios cortes y 0,562 en la prueba. Ordenar
  por población obtiene 0,481, 0,441 y 0,450. La mejora es pequeña (4,4 % y
  1,5 %), así que es un empate a favor del modelo.
- Los modelos de Arnau quedan por debajo de CatBoost. Con varios cortes, la
  regresión logística pierde un 23,5 %, el Random Forest un 20,1 % y el
  gradient boosting un 7,3 %.
- La etiqueta es "ya tiene un CPD", y los CPD de hoy están en las ciudades
  grandes. Por eso la población es tan difícil de batir: la métrica mide dónde
  están los CPD, no dónde conviene poner el siguiente. La viabilidad de un
  proyecto concreto no sale solo de este modelo, sino de la fórmula de
  viabilidad que combina los criterios, las condiciones eliminatorias y la
  economía.
- **Las variables de movilidad de Yixin se quedan.** Con ellas mejoran tres
  de los cuatro clasificadores en validación: CatBoost de 0,474 a 0,502,
  Random Forest de 0,373 a 0,444 y gradient boosting de 0,404 a 0,427. La
  logística se queda igual (0,390 frente a 0,385).

La [comparación del índice con CatBoost](indice_catboost.md) apunta en la misma
dirección. El índice por criterios solo no acierta ninguno de los proyectos en
cartera entre sus 50 primeros. La mezcla al 50 % con CatBoost acierta 4, los
mismos que ordenar por población.

## Ideas que solo tuvo una persona

| Idea | De quién | ¿Se queda? |
|---|---|---|
| Regresión global de población, un solo modelo para todos los municipios | Marc | Sí: población. |
| Modelos de humedad, calor extremo y temperatura | Marc | Sí: empatan con la regla. |
| Gradient boosting de CO2 (F3) | Arnau | Sí: CO2. |
| Variables de movilidad del INE en los clasificadores | Yixin | Sí: mejoran tres de los cuatro clasificadores. |
| CatBoost | Yixin | Sí: viabilidad. |
| SARIMA logarítmico de demanda | Yixin | Sí: demanda. |
| Climatología + tendencia como referencia de clima | Arnau | Como referencia: es la que tienen que empatar los modelos de temperatura y calor. |
| Gradient boosting de precio mensual, gas y agua (F2, F4, F5) | Arnau | No: peores que la regla. El de precio mensual ya se puede entrenar (155 meses desde 2014), pero la validación cae en la crisis energética de 2022 y pierde un 40 %. |
| Gradient boosting de clima sobre la anomalía (F6) | Arnau | No: pierde entre un 4 % y un 11 %. |
| Regresión con calendario de precio diario | Marc | Sí: empata con la regla ahora que hay precios desde 2014. |
| Modelos de lluvia | Marc | No: peores que la regla. |

## Previsiones que usa la aplicación

`python -m src.previsiones.finales` entrena el método elegido de cada serie con
toda la historia y prevé 10 años. Usa el mismo código que pasó la comparación
(`src/models/candidatos/`).

| Fichero en `data/gold/` | Qué contiene |
|---|---|
| `prevision_series.parquet` | Demanda, precio, CO2, agua, gas, temperatura, lluvia, calor extremo y humedad: historia y 120 meses previstos, con el método de cada una. |
| `prevision_demanda.parquet` | Demanda de España, la que enseña la aplicación. |
| `prevision_poblacion_municipio.parquet` | Población de cada municipio de 2026 a 2035. |
| `prevision_precio_electricidad.parquet`, `prevision_factor_emision.parquet` | Precio y CO2 por comunidad, en el formato del simulador. |

## Un problema encontrado: la partición cambiaba según el ordenador

`StratifiedGroupKFold` reparte las provincias de forma distinta según la
versión de scikit-learn. Las versiones 1.6 y 1.7 dan una validación de 1.562
municipios con 15 CPD. La 1.8 y siguientes dan 1.599 con 16, la partición con
la que se publicaron el clasificador y CatBoost. Con Python 3.9 y scikit-learn
1.6, el Random Forest de Arnau salía primero (+12 %). Con la partición buena
queda un 7,7 % por debajo de la referencia.

Para que todos obtengamos lo mismo, el grupo de cada municipio queda guardado
en [docs/modelo/particion_municipios.csv](../modelo/particion_municipios.csv),
y `split.py` lo usa. Las validaciones cruzadas internas de
`clasificador.py` y `catboost_yixin.py` siguen dependiendo de la versión. Lo
recomendable es trabajar todos con Python 3.11 o superior y scikit-learn 1.8
o superior.

## Limpieza hecha al unir a main

- Se ha borrado `docs/comparacion/evaluacion_yixin.md`: era una comparación
  parcial (solo demanda y viabilidad, con otra instantánea de datos) y queda
  sustituida por este documento, `informe.md` y `robustez.md`.
- `docs/09_catboost_yixin.md` pasa a ser `docs/10_catboost_movilidad.md`, porque
  compartía el número 09 con `docs/09_comparar_modelos.md`.
- Los enlaces del README, la especificación, las pruebas y el índice apuntan a
  los documentos nuevos.
- `src/models/demanda_yixin.py` y `src/models/catboost_yixin.py` se mantienen:
  los usan la prueba común y la aplicación.

Queda por decidir: la aplicación (`src/warehouse/export_resultados.py`) usa
por defecto la previsión de demanda del SARIMA logarítmico
(`prevision_demanda_yixin.parquet`). Si se aplica la regla, debería ser la media
de cada mes. Como las dos previsiones a 10 años son casi iguales, no es urgente.

## Reproducir

```bash
python -m pip install -r requirements-catboost.txt
python -m src.ingest.ine_movilidad && python -m src.etl.movilidad && python -m src.warehouse.export_movilidad
python -m src.models.comparar --movilidad data/gold/features_movilidad.parquet
python -m src.models.robustez --movilidad data/gold/features_movilidad.parquet
python -m src.models.eleccion
python -m src.previsiones.finales
```

Ejecutado con Python 3.13, scikit-learn 1.9.1, statsmodels 0.15.0, CatBoost
1.2.10 y pandas 3.0.5. En el ordenador con Python 3.9, scikit-learn 1.6.1 y
statsmodels 0.14.6, las series dan las mismas decisiones. Los RMSE cambian en
décimas: en demanda, por ejemplo, el Holt-Winters da 744 de RMSE allí y 773
aquí.

| Entrada | SHA-256 (primeros 16) |
|---|---|
| `features_modelo.parquet` | `f1f364cec759fa39` |
| `features_movilidad.parquet` | `a50792ffb17c3bf9` |
| `ree_demanda_mensual.parquet` | `74c850a2735076b6` |
| `clima_mensual_puntos.parquet` | `9825585444bb911c` |


## Actualización (9-12-2026): precios de REE desde 2014

El PC tenía solo dos años de precios horarios de REE (descarga antigua). Se volvió a bajar todo desde 2014
(`python -m src.ingest.ree`, 152 meses) y se repitió la cadena: ETL, series, comparación, robustez, elección y
previsiones finales. Cambian dos tareas: el **precio diario** pasa a usar la regresión con calendario de Marc
(empata con la regla) y el **precio mensual** ya se puede entrenar (155 meses), pero el gradient boosting de Arnau
queda un 40 % peor que la media de los tres últimos años y se usa la regla. El resto de elecciones no cambia.
