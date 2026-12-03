# 08 · Forecasting: temperatura, precio de la electricidad y demanda (fase 5)

Generado por `python -m src.models.forecasting` el 2026-12-03 17:16. Métricas completas en [forecasting/metricas.json](forecasting/metricas.json). Las series salen de `python -m src.etl.series_temporales` (clima mensual y precio diario) y de la demanda de REE.

## 1. Cómo se ha hecho

- **Regla:** si algo se puede hacer sin modelo, no se hace modelo. Cada serie compite contra referencias sin modelo (repetir el último año o la última semana, la media de cada mes...). Un modelo solo se usa si en validación baja el RMSE de la mejor referencia al menos un 5 %.
- **Partición temporal 60/20/20**, sin barajar: el 60 % más antiguo para entrenar, el 20 % siguiente para validar (elegir el método) y el 20 % más reciente para la prueba final, que se mira una sola vez con el método reentrenado con entrenamiento + validación.
- **Horizonte:** cada bloque se predice entero de una vez, porque al proyecto le interesa el largo plazo.
- **Métricas:** MAE, MSE, RMSE, MAPE y R². El R² puede salir negativo: significa que el método lo hace peor que predecir la media del propio bloque. El MAPE no se usa para elegir porque se dispara con valores cercanos a cero (temperaturas de invierno, precios muy bajos).

## 2. Temperatura media mensual de España

Media de los 150 puntos de NASA POWER. Partición temporal 60/20/20: entrenamiento 1996-01-01 a 2013-12-01 (216); validacion 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

Validación (°C):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| media_mensual_3a | sí | 0,838 | 1,105 | 1,051 | 6,36 | 0,964 |
| sarima | no | 0,847 | 1,111 | 1,054 | 6,37 | 0,964 |
| regresion_tendencia | no | 0,855 | 1,133 | 1,065 | 6,41 | 0,964 |
| holt_winters | no | 0,865 | 1,166 | 1,080 | 6,46 | 0,962 |
| media_mensual | sí | 0,869 | 1,180 | 1,086 | 6,48 | 0,962 |
| ingenuo_estacional | sí | 1,200 | 2,292 | 1,514 | 8,65 | 0,926 |

**Elegido: media_mensual_3a (sin modelo).** El mejor modelo (sarima) lo hace un 0,3 % peor que esta referencia en validación, así que no se usa ningún modelo.

Prueba (una sola vez, °C):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| media_mensual_3a (elegido) | 0,971 | 1,449 | 1,204 | 6,75 | 0,953 |

**Sesgo:** en prueba el método se queda por debajo de forma sistemática (error medio -0,65). La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda baja.

![Temperatura](img/forecasting/temperatura.png)

**Proyección 2026-2035:** 16,23 °C de media frente a 15,75 °C en 2016-2025 (+0,48 °C). Si el método elegido no tiene tendencia (una media de años recientes), la proyección no extrapola el calentamiento: solo recoge que los últimos años ya son más cálidos. Es una estimación prudente.

**Por municipio (sin otro modelo):** el método elegido se aplica a cada punto de la rejilla y cada municipio toma el de su punto más cercano. Los días de free cooling (temperatura media < 18 °C) se pasan al futuro contando cuántos días del histórico seguirían por debajo de 18 °C con el calentamiento previsto (interpolando entre +1, +2 y +3 °C).

- Calentamiento medio de los municipios: 0,48 °C (de 0,25 a 0,80).
- Free cooling medio: 67,3 % del año ahora y 65,5 % en 2026-2035.

## 3. Precio de la electricidad (spot, media diaria)

Partición temporal 60/20/20: entrenamiento 2024-01-01 a 2025-09-18 (627); validacion 2025-09-19 a 2026-04-15 (209); prueba 2026-04-16 a 2026-11-10 (209).

Validación (€/MWh):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| media_30_dias | sí | 29,58 | 1.153,82 | 33,97 | 342,68 | -0,021 |
| media_historica | sí | 29,79 | 1.181,18 | 34,37 | 355,93 | -0,045 |
| ingenuo_semanal | sí | 31,77 | 1.461,38 | 38,23 | 338,88 | -0,293 |
| holt_winters_semanal | no | 38,59 | 2.297,84 | 47,94 | 468,59 | -1,032 |
| regresion_calendario | no | 39,72 | 2.311,07 | 48,07 | 336,65 | -1,044 |
| ultimo_valor | sí | 43,96 | 2.807,62 | 52,99 | 566,57 | -1,483 |

**Elegido: media_30_dias (sin modelo).** El mejor modelo (holt_winters_semanal) lo hace un 41,1 % peor que esta referencia en validación, así que no se usa ningún modelo.

Prueba (una sola vez, €/MWh):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| media_30_dias (elegido) | 83,22 | 9.573,59 | 97,84 | 68,46 | -2,602 |

El R² de prueba es negativo (-2,60): en este periodo la serie se sale de todo lo visto antes y ningún método lo podía anticipar. **Sesgo:** en prueba el método se queda por debajo de forma sistemática (error medio -83,16). La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda baja.

![Precio](img/forecasting/precio.png)

**A 10 años no se hace modelo:** con tres años de precios (y una crisis energética reciente) cualquier proyección a 2035 sería inventada. Se dan escenarios sin modelo con los percentiles 10, 50 y 90 del precio mensual observado: bajo 22,89, medio 70,01 y alto 115,44 €/MWh. Para un CPD que consume 1 MW de media eso son 0,20, 0,61 y 1,01 millones de euros al año de energía (sin peajes ni impuestos).

## 4. Demanda eléctrica mensual de España

Partición temporal 60/20/20: entrenamiento 2014-01-01 a 2021-08-01 (92); validacion 2021-09-01 a 2024-03-01 (31); prueba 2024-04-01 a 2026-10-01 (31). El último mes se quita si está incompleto. La regresión marca como atípicos los meses del confinamiento de 2020.

Validación (GWh):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| sarima | no | 516 | 433.201 | 658 | 2,48 | 0,699 |
| holt_winters | no | 631 | 553.903 | 744 | 3,09 | 0,615 |
| ingenuo_estacional | sí | 763 | 893.374 | 945 | 3,71 | 0,379 |
| media_mensual_3a | sí | 898 | 1.185.600 | 1.089 | 4,37 | 0,175 |
| regresion_tendencia | no | 1.016 | 1.337.207 | 1.156 | 4,98 | 0,070 |
| media_mensual | sí | 1.056 | 1.449.182 | 1.204 | 5,17 | -0,008 |

**Elegido: sarima.** Baja el RMSE de validación un 30,4 % respecto a la mejor referencia sin modelo (ingenuo_estacional), por encima del 5 % exigido.

Prueba (una sola vez, GWh):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| ingenuo_estacional (referencia) | 858 | 1.199.521 | 1.095 | 3,91 | 0,526 |
| sarima (elegido) | 1.102 | 1.814.345 | 1.347 | 5,03 | 0,283 |

**Ojo:** en prueba la referencia sin modelo (ingenuo_estacional, RMSE 1.095,23) gana al modelo elegido (RMSE 1.346,98). La elección se hizo en validación y no se cambia mirando la prueba, pero indica que la ventaja del modelo no es estable. **Sesgo:** en prueba el método se queda por debajo de forma sistemática (error medio -1.073,72). La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda baja.

![Demanda](img/forecasting/demanda.png)

**Escenario con los CPD en cartera.** Supuestos: los 7.459 MW de CPD planificados o en construcción (frente a 928 MW operativos) entran en servicio poco a poco entre 2027 y 2031 y consumen de media el 70 % de su potencia. Eso son unos 45.739 GWh al año.

| año | base (GWh) | con CPD (GWh) | aumento |
|---|---|---|---|
| 2027 | 264.083 | 273.231 | 3,5 % |
| 2028 | 267.159 | 285.505 | 6,9 % |
| 2029 | 270.235 | 297.679 | 10,2 % |
| 2030 | 273.311 | 309.902 | 13,4 % |
| 2031 | 276.387 | 322.126 | 16,5 % |
| 2032 | 279.463 | 325.327 | 16,4 % |
| 2033 | 282.539 | 328.278 | 16,2 % |
| 2034 | 285.615 | 331.354 | 16,0 % |
| 2035 | 288.691 | 334.430 | 15,8 % |

Por comunidad en 2031 (la proyección nacional se reparte según el peso de cada comunidad en 2023-2025 y se le suma su cartera):

| comunidad | MW en cartera | demanda base (GWh) | demanda de los CPD (GWh) | aumento |
|---|---|---|---|---|
| Aragón | 2.986 | 11.199 | 18.310 | 163,5 % |
| Extremadura | 1.034 | 5.391 | 6.340 | 117,6 % |
| Cantabria | 500 | 4.039 | 3.066 | 75,9 % |
| Castilla-La Mancha | 732 | 13.219 | 4.489 | 34,0 % |
| Comunidad de Madrid | 727 | 30.796 | 4.459 | 14,5 % |
| Cataluña | 839 | 49.163 | 5.145 | 10,5 % |
| Región de Murcia | 140 | 10.111 | 858 | 8,5 % |
| Principado de Asturias | 100 | 9.252 | 613 | 6,6 % |
| Andalucía | 310 | 43.649 | 1.901 | 4,4 % |
| País Vasco | 80 | 16.341 | 491 | 3,0 % |
| Castilla y León | 6 | 14.529 | 37 | 0,2 % |
| Comunitat Valenciana | 5 | 29.771 | 31 | 0,1 % |

![Escenario por comunidad](img/forecasting/demanda_ccaa.png)

## 5. Lluvia, calor extremo y humedad

Mismo método que la temperatura: media mensual de los 150 puntos, partición 60/20/20, referencias sin modelo frente a modelos y la regla del 5 %. La lluvia y los días de calor no pueden ser negativos, así que las predicciones se recortan a 0. Para cada municipio se da el valor anual de 2016-2025 y el proyectado para 2026-2035 con el método elegido aplicado a su punto de la rejilla.

### 5.1 Lluvia

Partición temporal 60/20/20: entrenamiento 1996-01-01 a 2013-12-01 (216); validacion 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

Validación (mm):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| media_mensual_3a | sí | 15,94 | 416,69 | 20,41 | 42,18 | 0,382 |
| sarima | no | 15,71 | 424,45 | 20,60 | 42,12 | 0,371 |
| media_mensual | sí | 15,90 | 442,17 | 21,03 | 45,81 | 0,344 |
| holt_winters | no | 16,01 | 445,03 | 21,10 | 45,36 | 0,340 |
| regresion_tendencia | no | 16,21 | 452,24 | 21,27 | 43,31 | 0,330 |
| ingenuo_estacional | sí | 20,51 | 866,08 | 29,43 | 55,12 | -0,284 |

**Elegido: media_mensual_3a (sin modelo).** El mejor modelo (sarima) lo hace un 0,9 % peor que esta referencia en validación, así que no se usa ningún modelo.

Prueba (una sola vez):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| media_mensual_3a (elegido) | 16,98 | 467,70 | 21,63 | 53,37 | 0,373 |



![Lluvia](img/forecasting/precipitacion_mm.png)

**España:** 562 mm al año en 2016-2025 y 563 mm al año proyectados para 2026-2035.

Por municipio, el cambio va de -105 a 175 mm al año (media 3).

### 5.2 Días de calor extremo

Partición temporal 60/20/20: entrenamiento 1996-01-01 a 2013-12-01 (216); validacion 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

Validación (días):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| sarima | no | 0,39 | 0,73 | 0,86 | 58,61 | 0,828 |
| regresion_tendencia | no | 0,53 | 0,74 | 0,86 | 148,00 | 0,827 |
| holt_winters | no | 0,45 | 0,76 | 0,87 | 80,19 | 0,822 |
| media_mensual | sí | 0,41 | 0,79 | 0,89 | 55,16 | 0,815 |
| media_mensual_3a | sí | 0,40 | 0,88 | 0,94 | 68,12 | 0,794 |
| ingenuo_estacional | sí | 0,43 | 0,96 | 0,98 | 54,12 | 0,776 |

**Elegido: media_mensual (sin modelo).** El mejor modelo (sarima) solo mejora la referencia un 3,8 % en validación, menos del 5 % exigido, así que no compensa usar un modelo.

Prueba (una sola vez):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| media_mensual (elegido) | 0,63 | 2,09 | 1,45 | 77,34 | 0,738 |

**Sesgo:** en prueba el método se queda por debajo de forma sistemática (error medio -0,53). La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda baja.

![Días de calor extremo](img/forecasting/dias_calor_extremo.png)

**España:** 16,4 días al año en 2016-2025 y 12,7 días al año proyectados para 2026-2035.

Por municipio, el cambio va de -14,0 a 0,0 días al año (media -4,4).

### 5.3 Humedad

Partición temporal 60/20/20: entrenamiento 1996-01-01 a 2013-12-01 (216); validacion 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

Validación (%):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| regresion_tendencia | no | 2,38 | 8,72 | 2,95 | 3,41 | 0,866 |
| media_mensual | sí | 2,41 | 9,57 | 3,09 | 3,50 | 0,853 |
| media_mensual_3a | sí | 2,60 | 10,08 | 3,18 | 3,74 | 0,845 |
| holt_winters | no | 2,73 | 11,02 | 3,32 | 3,87 | 0,831 |
| sarima | no | 3,16 | 14,84 | 3,85 | 4,47 | 0,772 |
| ingenuo_estacional | sí | 3,34 | 17,79 | 4,22 | 4,86 | 0,727 |

**Elegido: media_mensual (sin modelo).** El mejor modelo (regresion_tendencia) solo mejora la referencia un 4,5 % en validación, menos del 5 % exigido, así que no compensa usar un modelo.

Prueba (una sola vez):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| media_mensual (elegido) | 2,52 | 9,67 | 3,11 | 3,62 | 0,868 |



![Humedad](img/forecasting/humedad_media_pct.png)

**España:** 70,6 % en 2016-2025 y 70,9 % proyectados para 2026-2035.

Por municipio, el cambio va de -1,5 a 2,3 % (media 0,2).

## 6. Población de cada municipio

8124 series anuales (una por municipio) de 2015 a 2025. Con 11 años, el 60/20/20 queda en 7 años para entrenar, 2 para validar y 2 para la prueba. Partición temporal 60/20/20: entrenamiento 2015 a 2021 (7); validacion 2022 a 2023 (2); prueba 2024 a 2025 (2). Las métricas se calculan sobre todos los municipios y años del bloque a la vez.

Validación (habitantes):

| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|---|
| regresion_global | no | 71,6 | 200.272,6 | 447,5 | 3,36 | 1,000 |
| ultimo_valor | sí | 78,1 | 247.448,7 | 497,4 | 3,41 | 1,000 |
| tendencia_amortiguada | no | 57,4 | 295.850,8 | 543,9 | 3,45 | 1,000 |
| crecimiento_3a | sí | 57,3 | 306.892,3 | 554,0 | 3,78 | 1,000 |
| crecimiento_medio | sí | 60,8 | 314.989,0 | 561,2 | 3,61 | 1,000 |
| tendencia_lineal | no | 83,2 | 775.831,9 | 880,8 | 4,74 | 1,000 |

**Elegido: regresion_global.** Baja el RMSE de validación un 10,0 % respecto a la mejor referencia sin modelo (ultimo_valor), por encima del 5 % exigido.

Prueba (una sola vez, habitantes):

| método | MAE | MSE | RMSE | MAPE % | R² |
|---|---|---|---|---|---|
| ultimo_valor (referencia) | 118,4 | 3.048.486,0 | 1.746,0 | 3,52 | 0,999 |
| regresion_global (elegido) | 106,1 | 2.741.886,4 | 1.655,9 | 3,51 | 0,999 |

En prueba se confirma: regresion_global sigue por delante de ultimo_valor (RMSE 1.655,86 frente a 1.745,99). **Sesgo:** en prueba el método se queda por debajo de forma sistemática (error medio -85,30). La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda baja.

Ojo con el R²: sale casi 1 porque las diferencias de tamaño entre municipios (de unos pocos vecinos a Madrid) son enormes comparadas con el error. Por eso se mira sobre todo el MAE y el MAPE.

En la prueba, la suma de todos los municipios en 2025 sale 48,19 millones frente a 49,10 reales: los métodos basados en la tendencia de cada municipio se quedan cortos cuando la población crece de golpe (inmigración de 2023-2025), así que la proyección a 2035 es prudente.

![Población](img/forecasting/poblacion.png)

**Proyección con regresion_global:** 49,10 millones en 2025 y 49,30 millones en 2035 (0,4 %). Municipios que más crecen en porcentaje: 45080 (7,2 %), 40083 (5,1 %), 26173 (4,7 %), 26045 (3,6 %), 47070 (3,2 %).

## 7. Comparación de métodos

![Métodos](img/forecasting/metodos.png)

## 8. Limitaciones

- La banda de las proyecciones (±1,96 × RMSE de prueba) supone que el error no crece con el horizonte: a 10 años es optimista.
- La temperatura es la de la rejilla de NASA POWER (reanálisis), no la de estaciones; sirve para comparar zonas y tendencias, no para el valor exacto de un municipio.
- El escenario de CPD depende de dos supuestos (factor de carga y años de entrada) y de que la potencia anunciada se construya entera.
- Por comunidad solo hay demanda de 2021 a 2025 y los primeros años tienen saltos (Galicia); se usa el peso medio de 2023-2025.
- La población se proyecta con la tendencia de cada municipio; no tiene en cuenta saltos por migraciones ni las proyecciones oficiales del INE.

Salidas en `data/gold/` (Parquet): `forecast_clima_mensual` (temperatura, lluvia, calor y humedad), `forecast_clima_municipio`, `forecast_precio`, `forecast_demanda_mensual`, `forecast_demanda_ccaa` y `forecast_poblacion_municipio`.
