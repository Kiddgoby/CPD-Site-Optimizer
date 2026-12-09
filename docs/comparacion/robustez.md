# Validación con varios cortes

Generado por `python -m src.models.robustez`. Repite la validación de la prueba común en varios
cortes dentro del 80 % de validación (la prueba no se toca). Series y población: RMSE medio de 3
orígenes entre el 40 % y el 60 % de la serie; viabilidad: PR-AUC juntando los 4 grupos de
provincias que no son prueba. Misma regla: un modelo se queda si mejora la mejor referencia un 5 %.

| Tarea | Gana | De quién | Mejor modelo | Mejora del mejor modelo |
|---|---|---|---|---|
| temperatura | climatologia_tendencia | referencia | sarima (Marc) | 0,7 % |
| lluvia | media_mensual | referencia | holt_winters (Marc) | -0,4 % |
| calor_extremo | media_mensual | referencia | sarima (Marc) | 1,6 % |
| humedad | media_mensual | referencia | regresion_tendencia (Marc) | 1,4 % |
| precio | media_30_dias | referencia | regresion_calendario (Marc) | 2,0 % |
| demanda | media_mensual | referencia | sarima_log (Yixin) | 0,5 % |
| poblacion | regresion_global | Marc | regresion_global (Marc) | 7,6 % |
| viabilidad | ordenar_por_poblacion | referencia | catboost (Yixin) | 1,5 % |
| precio_mensual | media_mensual_3a | referencia | gradient_boosting (Arnau) | -39,9 % |
| co2 | gradient_boosting | Arnau | gradient_boosting (Arnau) | 6,6 % |
| gas | media_mensual_3a | referencia | gradient_boosting (Arnau) | -0,7 % |
| agua | ingenuo_estacional | referencia | gradient_boosting (Arnau) | -36,7 % |

## temperatura

Cortes: 2007-12-01, 2010-12-01, 2013-12-01; horizonte 72 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | sarima | Marc | 1,053 | 0,7 % | 1,00 · 1,11 · 1,05 |
| 2 | **climatologia_tendencia** | Arnau | 1,060 | ref. | 1,01 · 1,11 · 1,06 |
| 3 | regresion_tendencia | Marc | 1,060 | -0,0 % | 1,01 · 1,11 · 1,06 |
| 4 | media_mensual | referencia | 1,063 | ref. | 0,99 · 1,12 · 1,09 |
| 5 | holt_winters | Marc | 1,065 | -0,5 % | 0,99 · 1,13 · 1,08 |
| 6 | media_mensual_3a | referencia | 1,091 | ref. | 1,07 · 1,15 · 1,05 |
| 7 | gradient_boosting_clima | Arnau | 1,099 | -3,7 % | 0,94 · 1,19 · 1,16 |
| 8 | ingenuo_estacional | referencia | 1,370 | ref. | 1,20 · 1,40 · 1,51 |

## lluvia

Cortes: 2007-12-01, 2010-12-01, 2013-12-01; horizonte 72 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **media_mensual** | referencia | 20,994 | ref. | 20,83 · 21,12 · 21,03 |
| 2 | holt_winters | Marc | 21,083 | -0,4 % | 21,05 · 21,11 · 21,09 |
| 3 | regresion_tendencia | Marc | 21,506 | -2,4 % | 22,36 · 20,89 · 21,27 |
| 4 | media_mensual_3a | referencia | 23,142 | ref. | 23,12 · 25,89 · 20,41 |
| 5 | sarima | Marc | 26,868 | -28,0 % | 34,20 · 25,80 · 20,60 |
| 6 | ingenuo_estacional | referencia | 29,011 | ref. | 27,19 · 30,42 · 29,43 |

## calor_extremo

Cortes: 2007-12-01, 2010-12-01, 2013-12-01; horizonte 72 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | sarima | Marc | 0,754 | 1,6 % | 0,65 · 0,76 · 0,86 |
| 2 | holt_winters | Marc | 0,755 | 1,5 % | 0,60 · 0,80 · 0,87 |
| 3 | **media_mensual** | referencia | 0,766 | ref. | 0,60 · 0,81 · 0,89 |
| 4 | regresion_tendencia | Marc | 0,774 | -1,0 % | 0,66 · 0,80 · 0,86 |
| 5 | climatologia_tendencia | Arnau | 0,774 | ref. | 0,66 · 0,80 · 0,86 |
| 6 | media_mensual_3a | referencia | 0,783 | ref. | 0,65 · 0,76 · 0,94 |
| 7 | gradient_boosting_clima | Arnau | 0,827 | -7,8 % | 0,59 · 0,96 · 0,93 |
| 8 | ingenuo_estacional | referencia | 0,902 | ref. | 0,84 · 0,89 · 0,98 |

## humedad

Cortes: 2007-12-01, 2010-12-01, 2013-12-01; horizonte 72 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | regresion_tendencia | Marc | 3,059 | 1,4 % | 3,22 · 3,00 · 2,95 |
| 2 | **media_mensual** | referencia | 3,104 | ref. | 3,06 · 3,16 · 3,09 |
| 3 | media_mensual_3a | referencia | 3,270 | ref. | 3,32 · 3,32 · 3,18 |
| 4 | holt_winters | Marc | 3,559 | -14,7 % | 4,33 · 3,03 · 3,32 |
| 5 | ingenuo_estacional | referencia | 4,174 | ref. | 4,29 · 4,01 · 4,22 |
| 6 | sarima | Marc | 4,400 | -41,8 % | 6,35 · 3,00 · 3,85 |

## precio

Cortes: 2019-03-05, 2020-06-20, 2021-10-06; horizonte 945 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | regresion_calendario | Marc | 76,385 | 2,0 % | 29,86 · 102,33 · 96,97 |
| 2 | **media_30_dias** | referencia | 77,932 | ref. | 30,34 · 118,00 · 85,45 |
| 3 | media_historica | referencia | 79,361 | ref. | 30,37 · 104,19 · 103,52 |
| 4 | ingenuo_semanal | referencia | 82,088 | ref. | 30,35 · 114,57 · 101,34 |
| 5 | holt_winters_semanal | Marc | 86,774 | -11,3 % | 30,17 · 113,80 · 116,36 |
| 6 | ultimo_valor | referencia | 91,319 | ref. | 30,28 · 114,87 · 128,81 |

## demanda

Cortes: 2019-02-01, 2020-06-01, 2021-09-01; horizonte 31 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | sarima_log | Yixin | 1.096,634 | 0,5 % | 1.279,97 · 868,91 · 1.141,02 |
| 2 | **media_mensual** | referencia | 1.102,093 | ref. | 1.102,23 · 1.001,19 · 1.202,86 |
| 3 | media_mensual_3a | referencia | 1.167,334 | ref. | 1.277,11 · 1.162,40 · 1.062,49 |
| 4 | ingenuo_estacional | referencia | 1.248,926 | ref. | 1.378,08 · 1.398,03 · 970,67 |
| 5 | holt_winters | Marc | 1.306,414 | -18,5 % | 1.558,17 · 1.546,95 · 814,13 |
| 6 | regresion_tendencia | Marc | 1.431,790 | -29,9 % | 1.772,50 · 1.375,72 · 1.147,15 |
| 7 | gradient_boosting | Arnau | 1.437,356 | -30,4 % | 2.062,78 · 1.395,33 · 853,97 |
| 8 | sarima | Marc | 1.726,911 | -56,7 % | 847,34 · 3.332,34 · 1.001,06 |

## poblacion

Cortes: 2018, 2020, 2021; horizonte 2 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **regresion_global** | Marc | 683,932 | 7,6 % | 1.075,18 · 529,10 · 447,52 |
| 2 | ultimo_valor | referencia | 740,192 | ref. | 1.075,18 · 647,95 · 497,44 |
| 3 | tendencia_amortiguada | Marc | 825,802 | -11,6 % | 740,99 · 1.192,49 · 543,92 |
| 4 | crecimiento_medio | referencia | 842,659 | ref. | 612,56 · 1.354,18 · 561,24 |
| 5 | tendencia_lineal | Marc | 865,952 | -17,0 % | 682,29 · 1.034,75 · 880,81 |
| 6 | crecimiento_3a | referencia | 917,561 | ref. | 612,56 · 1.586,14 · 553,98 |

## viabilidad

Turnos: 4 (67 municipios con CPD).

| # | Candidato | De quién | PR-AUC | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | catboost | Yixin | 0,448 | 1,5 % | 0,502 · 0,448 · 0,616 · 0,325 |
| 2 | **ordenar_por_poblacion** | referencia | 0,441 | ref. | 0,481 · 0,435 · 0,477 · 0,414 |
| 3 | gradient_boosting | Arnau | 0,423 | -4,1 % | 0,449 · 0,448 · 0,502 · 0,348 |
| 4 | random_forest | Arnau | 0,353 | -20,0 % | 0,442 · 0,304 · 0,389 · 0,423 |
| 5 | logistica | Arnau | 0,337 | -23,5 % | 0,385 · 0,424 · 0,255 · 0,387 |

## precio_mensual

Cortes: 2019-02-01, 2020-06-01, 2021-09-01; horizonte 31 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | 74,495 | ref. | 27,64 · 98,06 · 97,78 |
| 2 | media_mensual | referencia | 74,838 | ref. | 26,55 · 99,07 · 98,90 |
| 3 | ingenuo_estacional | referencia | 76,326 | ref. | 26,88 · 107,34 · 94,75 |
| 4 | gradient_boosting | Arnau | 104,250 | -39,9 % | 29,36 · 102,84 · 180,55 |

## co2

Cortes: 2019-10-01, 2020-12-01, 2022-02-01; horizonte 29 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **gradient_boosting** | Arnau | 47,733 | 6,6 % | 44,45 · 59,12 · 39,63 |
| 2 | ingenuo_estacional | referencia | 51,130 | ref. | 83,73 · 28,83 · 40,82 |
| 3 | media_mensual_3a | referencia | 71,524 | ref. | 118,69 · 58,32 · 37,56 |
| 4 | media_mensual | referencia | 102,671 | ref. | 122,30 · 90,44 · 95,28 |

## gas

Cortes: 2020-04-01, 2021-06-01, 2022-07-01; horizonte 26 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | 49,135 | ref. | 43,78 · 65,49 · 38,14 |
| 2 | media_mensual | referencia | 49,343 | ref. | 43,63 · 64,52 · 39,88 |
| 3 | gradient_boosting | Arnau | 49,467 | -0,7 % | 53,90 · 31,65 · 62,86 |
| 4 | ingenuo_estacional | referencia | 56,161 | ref. | 48,44 · 66,48 · 53,56 |

## agua

Cortes: 2011-11-01, 2014-05-01, 2016-11-01; horizonte 60 pasos.

| # | Candidato | De quién | RMSE medio | Mejora | Por corte |
|---|---|---|---|---|---|
| 1 | **ingenuo_estacional** | referencia | 4,592 | ref. | 10,93 · 2,60 · 0,24 |
| 2 | gradient_boosting | Arnau | 6,276 | -36,7 % | 3,55 · 15,16 · 0,12 |
| 3 | media_mensual_3a | referencia | 6,789 | ref. | 12,71 · 7,00 · 0,66 |
| 4 | media_mensual | referencia | 20,303 | ref. | 22,25 · 20,96 · 17,70 |
