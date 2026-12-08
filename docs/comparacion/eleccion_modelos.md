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
   provincias en viabilidad). Un modelo pasa si mejora la mejor referencia sin
   modelo al menos un 5 %, con RMSE en las series y PR-AUC en viabilidad.
2. **Validación con varios cortes.** Se repite lo mismo en 3 cortes de la
   serie, o en los 4 grupos de provincias de viabilidad, sin tocar la prueba. El
   modelo tiene que volver a mejorar la referencia un 5 %. Este paso se añade
   porque una sola ventana puede dar un ganador por suerte, como pasa en
   demanda y en agua.
3. **Prueba.** Se enseña para ver si el resultado se mantiene, pero no se usa
   para elegir.

Si ningún modelo pasa los dos filtros, nos quedamos con una referencia sin
modelo. Es lo que acordamos: si algo se puede hacer sin modelo, no se hace
modelo. Entre referencias se elige la que gana con varios cortes, porque se ha
medido en más ventanas.

## Resultado

| Tarea | Nos quedamos con | De quién | Mejor modelo: mejora en validación oficial / varios cortes | Por qué |
|---|---|---|---|---|
| población | **regresión global** | Marc | +10,0 % / +7,6 % | Es el único modelo que pasa los dos filtros. |
| temperatura | climatología + tendencia | Arnau (sin modelo) | SARIMA (Marc): −0,3 % / +0,7 % | Ningún modelo mejora de forma clara. La base de Arnau gana con varios cortes y además recoge el calentamiento, algo útil para prever a 10 años. |
| lluvia | media de cada mes | referencia | SARIMA (Marc): −0,9 % / −28,0 % | La lluvia no tiene patrón aprovechable más allá de la estación. |
| calor extremo | media de cada mes | referencia | SARIMA (Marc): +0,3 % / +1,6 % | La mejora es menor del 1-2 %. |
| humedad | media de cada mes | referencia | regresión con tendencia (Marc): +4,5 % / +1,4 % | Queda cerca del 5 % en la validación oficial, pero con varios cortes baja al 1,4 %. |
| precio diario | media histórica | referencia | Holt-Winters semanal (Marc): −41,1 % / −13,0 % | Los modelos pierden en las dos validaciones. |
| demanda | media de cada mes | referencia | SARIMA (Marc): +30,4 % / −76,8 %; SARIMA log (Yixin): −20,5 % / +2,1 % | Ver abajo. |
| viabilidad | ordenar por población | referencia | CatBoost (Yixin): +4,4 % / +1,5 % | Ver abajo. |
| precio mensual | media de cada mes | referencia | gradient boosting (Arnau): no se puede entrenar | Solo hay 34 meses de datos: el 60 % de entrenamiento son 20 meses y el modelo necesita al menos 36. |
| CO2 | repetir el último año | referencia | gradient boosting (Arnau): −5,5 % / +6,6 % | Pasa con varios cortes pero no en la validación oficial, y en la prueba queda peor (49,9 frente a 27,3). |
| gas | media de los 3 últimos años | referencia | gradient boosting (Arnau): −64,8 % / −0,7 % | Los modelos pierden en las dos validaciones. |
| agua | repetir el último año | referencia | gradient boosting (Arnau): +51,0 % / −36,7 % | Ver abajo. |

**De 32 modelos, uno pasa los dos filtros: la regresión global de población.**
En el resto de tareas una regla sencilla predice igual o mejor. No es un fallo
de los modelos. Con series cortas, de 34 a 360 meses, y con pocos municipios
con CPD (84), lo normal es que las reglas sencillas sean difíciles de batir.
Como se vio en clase, a veces no hace falta matar moscas a cañonazos.

### Demanda: por qué no el SARIMA

El SARIMA de Marc gana la validación oficial con mucha ventaja (+30 %). Esa
ventana va de septiembre de 2021 a marzo de 2024, justo la crisis energética, y
el SARIMA acierta su forma. En la prueba de 2024 a 2026 queda peor que tres
referencias (1.347 GWh de RMSE frente a 779 de la media de cada mes). Con
varios cortes, el corte de mayo de 2020 lo hace entrenar justo después del
confinamiento, y su previsión se dispara (4.428 GWh de RMSE). El Holt-Winters
de Marc tiene el mismo problema. Ganó por la ventana, no por ser mejor.

El SARIMA logarítmico de Yixin es el mejor modelo de demanda con varios cortes
y en la prueba (682 GWh, el más bajo). Aun así, solo mejora la referencia un
2,1 %, así que no llega al 5 %. Su previsión a 10 años acaba en un perfil
estacional casi constante, prácticamente igual que la media de cada mes. Si el
equipo prefiere enseñar un modelo de series en la aplicación, es el candidato
más sólido. Sabiendo eso, no aporta precisión sobre la referencia.

### Agua: por qué no el gradient boosting

La validación oficial cae en 2017-2021, cuando el IPC del agua casi no se
movió. Ahí cualquier método que repita el último valor acierta, y el modelo de
Arnau gana un 51 % sobre errores de décimas. En los otros cortes, con subidas
de precio, pierde un 37 %. En la prueba empata con repetir el último año (8,1
frente a 8,5).

### Viabilidad: CatBoost frente a ordenar por población

- CatBoost (Yixin) es el mejor clasificador en las tres comprobaciones: PR-AUC
  de 0,502 en validación, 0,448 con varios cortes y 0,562 en la prueba. Ordenar
  por población obtiene 0,481, 0,441 y 0,450. Pero la mejora sobre la
  referencia es del 4,4 % y del 1,5 %, por debajo del 5 %.
- Los modelos de Arnau quedan por debajo de CatBoost. Con varios cortes, la
  regresión logística pierde un 23,5 %, el Random Forest un 20,1 % y el
  gradient boosting un 7,3 %.
- La etiqueta es "ya tiene un CPD", y los CPD de hoy están en las ciudades
  grandes. Por eso la población es tan difícil de batir: la métrica mide dónde
  están los CPD, no dónde conviene poner el siguiente.
- **Las variables de movilidad de Yixin sí se quedan.** Con ellas mejoran tres
  de los cuatro clasificadores en validación: CatBoost de 0,474 a 0,502,
  Random Forest de 0,373 a 0,444 y gradient boosting de 0,404 a 0,427. La
  logística se queda igual (0,390 frente a 0,385).

Para la puntuación de la aplicación también cuenta la
[comparación del índice con CatBoost](indice_catboost.md). El índice por
criterios solo no acierta ninguno de los proyectos en cartera entre sus 50
primeros. La mezcla al 50 % con CatBoost acierta 4, los mismos que ordenar por
población. **Recomendación:** que la puntuación de la aplicación sea la mezcla
índice + CatBoost. Acierta lo mismo que la población y además explica el
porqué con los criterios del simulador, que es lo que pide el enunciado. En la
documentación hay que decir claramente que el modelo iguala a la referencia y
no la supera.

## Ideas que solo tuvo una persona

| Idea | De quién | ¿Se queda? |
|---|---|---|
| Regresión global de población, un solo modelo para todos los municipios | Marc | Sí: es el modelo elegido para población. |
| Climatología + tendencia como referencia de clima | Arnau | Sí: es la elegida en temperatura. |
| Variables de movilidad del INE en los clasificadores | Yixin | Sí: mejoran tres de los cuatro clasificadores. |
| CatBoost y su mezcla con el índice | Yixin | Para la puntuación de la aplicación: ver viabilidad. |
| SARIMA logarítmico de demanda | Yixin | No como elegido: es la alternativa si se quiere enseñar un modelo. |
| Gradient boosting de precio mensual, CO2, gas y agua (F2-F5) | Arnau | No: no pasa los dos filtros en ninguna. |
| Gradient boosting de clima sobre la anomalía (F6) | Arnau | No: pierde entre un 4 % y un 11 % en temperatura y calor extremo. |
| Modelos de precio diario, lluvia y humedad | Marc | No. |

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

## Qué limpiar al unir a main

Esto se ha hecho en una rama aparte (`comparativa-final`). Al unirla a `main`
conviene revisar:

- `docs/comparacion/evaluacion_yixin.md`: es una comparación parcial (solo
  demanda y viabilidad, con otra instantánea de datos). Queda sustituida por
  este documento, `informe.md` y `robustez.md`. Se puede borrar, o dejar con
  un aviso al principio que remita aquí.
- `docs/09_catboost_yixin.md` comparte el número 09 con
  `docs/09_comparar_modelos.md`, así que hay que renumerarlo. Los números 10 y
  11 los usa la rama `arnau-modelos`.
- `README.md`: la sección de la evaluación con movilidad tiene que apuntar a
  este documento.
- La aplicación (`src/warehouse/export_resultados.py`) usa por defecto la
  previsión de demanda del SARIMA logarítmico (`prevision_demanda_yixin.parquet`).
  Si se aplica la regla, debería ser la media de cada mes. Como las dos
  previsiones a 10 años son casi iguales, no es urgente: basta con decidirlo y
  documentarlo.
- `src/models/demanda_yixin.py` y `src/models/catboost_yixin.py` no se borran:
  los usan la prueba común y la aplicación.

## Reproducir

```bash
python -m pip install -r requirements-catboost.txt
python -m src.ingest.ine_movilidad && python -m src.etl.movilidad && python -m src.warehouse.export_movilidad
python -m src.models.comparar --movilidad data/gold/features_movilidad.parquet
python -m src.models.robustez --movilidad data/gold/features_movilidad.parquet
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
