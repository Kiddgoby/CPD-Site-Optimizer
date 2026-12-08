# Comparación de modelos

Generado por `python -m src.models.comparar` el 08/12/2026 19:19. Candidatos de: Arnau, Marc, Yixin.

Todos los candidatos pasan por la misma partición y las mismas métricas. El ganador se elige en **validación**: un modelo tiene que bajar el error de la mejor referencia sin modelo al menos un 5 %. La prueba se enseña para comprobar que el resultado se mantiene, no para elegir.

## Resumen

| Tarea | Ganador | De quién | Por qué |
|---|---|---|---|
| temperatura | media_mensual_3a | referencia | ningún modelo gana a la referencia (el mejor, sarima de Marc, queda un 0,3 % peor) |
| lluvia | media_mensual_3a | referencia | ningún modelo gana a la referencia (el mejor, sarima de Marc, queda un 0,9 % peor) |
| calor_extremo | climatologia_tendencia | referencia | el mejor modelo (sarima, Marc) solo mejora un 0,3 % (hace falta un 5 %): no compensa |
| humedad | media_mensual | referencia | el mejor modelo (regresion_tendencia, Marc) solo mejora un 4,5 % (hace falta un 5 %): no compensa |
| precio | media_30_dias | referencia | ningún modelo gana a la referencia (el mejor, holt_winters_semanal de Marc, queda un 41,1 % peor) |
| demanda | sarima | Marc | mejora la referencia un 30,4 % en validación |
| poblacion | regresion_global | Marc | mejora la referencia un 10,0 % en validación |
| viabilidad | ordenar_por_poblacion | referencia | el mejor modelo (catboost, Yixin) solo mejora un 4,4 % (hace falta un 5 %): no compensa |
| precio_mensual | media_mensual | referencia | los modelos no se pueden evaluar con estos datos: gradient_boosting (Arnau) |
| co2 | media_mensual_3a | referencia | ningún modelo gana a la referencia (el mejor, gradient_boosting de Arnau, queda un 5,5 % peor) |
| gas | media_mensual_3a | referencia | ningún modelo gana a la referencia (el mejor, gradient_boosting de Arnau, queda un 64,8 % peor) |
| agua | gradient_boosting | Arnau | mejora la referencia un 51,0 % en validación |

## temperatura

Temperatura media mensual de España (°C).

Bloques: entrenamiento 1996-01-01 a 2013-12-01 (216); validación 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | ref. | 1,05 | 0,84 | 6,4 % | 0,964 | 1,20 | 6,7 % | 0,953 | -0,65 |
| 2 | sarima | Marc | -0,3 % | 1,05 | 0,85 | 6,4 % | 0,964 | 1,15 | 6,4 % | 0,957 | -0,58 |
| 3 | climatologia_tendencia | Arnau | ref. | 1,06 | 0,85 | 6,4 % | 0,964 | 1,18 | 6,6 % | 0,955 | -0,63 |
| 4 | regresion_tendencia | Marc | -1,3 % | 1,06 | 0,85 | 6,4 % | 0,964 | 1,18 | 6,6 % | 0,955 | -0,63 |
| 5 | holt_winters | Marc | -2,7 % | 1,08 | 0,86 | 6,5 % | 0,962 | 1,25 | 7,0 % | 0,949 | -0,74 |
| 6 | media_mensual | referencia | ref. | 1,09 | 0,87 | 6,5 % | 0,962 | 1,43 | 7,9 % | 0,934 | -1,02 |
| 7 | gradient_boosting_clima | Arnau | -10,5 % | 1,16 | 0,93 | 7,0 % | 0,957 | 1,39 | 7,4 % | 0,938 | -0,87 |
| 8 | ingenuo_estacional | referencia | ref. | 1,51 | 1,20 | 8,7 % | 0,926 | 1,25 | 7,0 % | 0,949 | -0,62 |

## lluvia

Lluvia mensual (media de la rejilla) (mm).

Bloques: entrenamiento 1996-01-01 a 2013-12-01 (216); validación 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | ref. | 20,41 | 15,94 | 42,2 % | 0,382 | 21,63 | 53,4 % | 0,373 | -1,30 |
| 2 | sarima | Marc | -0,9 % | 20,60 | 15,71 | 42,1 % | 0,371 | 21,82 | 46,1 % | 0,361 | -3,70 |
| 3 | media_mensual | referencia | ref. | 21,03 | 15,90 | 45,8 % | 0,344 | 21,56 | 46,2 % | 0,377 | -2,65 |
| 4 | holt_winters | Marc | -3,3 % | 21,08 | 15,99 | 45,4 % | 0,341 | 21,62 | 45,5 % | 0,373 | -3,19 |
| 5 | regresion_tendencia | Marc | -4,2 % | 21,27 | 16,21 | 43,3 % | 0,330 | 21,93 | 43,2 % | 0,355 | -4,81 |
| 6 | ingenuo_estacional | referencia | ref. | 29,43 | 20,51 | 55,1 % | -0,284 | 30,25 | 54,3 % | -0,227 | -2,48 |

## calor_extremo

Días al mes con máxima por encima de 35 °C (días).

Bloques: entrenamiento 1996-01-01 a 2013-12-01 (216); validación 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sarima | Marc | 0,3 % | 0,86 | 0,39 | 58,6 % | 0,828 | 1,27 | 142,3 % | 0,799 | -0,26 |
| 2 | climatologia_tendencia | Arnau | ref. | 0,86 | 0,53 | 148,0 % | 0,827 | 1,36 | 187,3 % | 0,768 | -0,23 |
| 3 | regresion_tendencia | Marc | -0,0 % | 0,86 | 0,53 | 148,0 % | 0,827 | 1,36 | 187,3 % | 0,768 | -0,23 |
| 4 | holt_winters | Marc | -1,5 % | 0,87 | 0,45 | 80,2 % | 0,822 | 1,41 | 108,9 % | 0,749 | -0,43 |
| 5 | media_mensual | referencia | ref. | 0,89 | 0,41 | 55,2 % | 0,815 | 1,45 | 77,3 % | 0,738 | -0,53 |
| 6 | gradient_boosting_clima | Arnau | -8,0 % | 0,93 | 0,42 | 51,1 % | 0,798 | 1,47 | 187,1 % | 0,729 | -0,15 |
| 7 | media_mensual_3a | referencia | ref. | 0,94 | 0,40 | 68,1 % | 0,794 | 1,27 | 89,2 % | 0,797 | -0,35 |
| 8 | ingenuo_estacional | referencia | ref. | 0,98 | 0,43 | 54,1 % | 0,776 | 1,20 | 132,9 % | 0,820 | -0,33 |

## humedad

Humedad relativa media mensual (%).

Bloques: entrenamiento 1996-01-01 a 2013-12-01 (216); validación 2014-01-01 a 2019-12-01 (72); prueba 2020-01-01 a 2025-12-01 (72).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | regresion_tendencia | Marc | 4,5 % | 2,95 | 2,38 | 3,4 % | 0,866 | 3,29 | 3,6 % | 0,852 | -1,12 |
| 2 | **media_mensual** | referencia | ref. | 3,09 | 2,41 | 3,5 % | 0,853 | 3,11 | 3,6 % | 0,868 | 0,07 |
| 3 | media_mensual_3a | referencia | ref. | 3,18 | 2,60 | 3,7 % | 0,845 | 3,29 | 3,7 % | 0,852 | -0,69 |
| 4 | holt_winters | Marc | -7,3 % | 3,32 | 2,73 | 3,9 % | 0,831 | 3,19 | 3,8 % | 0,861 | 0,70 |
| 5 | sarima | Marc | -24,5 % | 3,85 | 3,16 | 4,5 % | 0,772 | 3,15 | 3,7 % | 0,865 | 0,61 |
| 6 | ingenuo_estacional | referencia | ref. | 4,22 | 3,34 | 4,9 % | 0,727 | 4,51 | 5,0 % | 0,722 | -1,72 |

## precio

Precio spot medio diario (€/MWh).

Bloques: entrenamiento 2024-01-01 a 2025-09-18 (627); validación 2025-09-19 a 2026-04-15 (209); prueba 2026-04-16 a 2026-11-10 (209).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_30_dias** | referencia | ref. | 33,97 | 29,58 | 342,7 % | -0,021 | 97,84 | 68,5 % | -2,602 | -83,16 |
| 2 | media_historica | referencia | ref. | 34,37 | 29,79 | 355,9 % | -0,045 | 70,90 | 44,3 % | -0,891 | -48,68 |
| 3 | ingenuo_semanal | referencia | ref. | 38,23 | 31,77 | 338,9 % | -0,293 | 88,27 | 59,1 % | -1,931 | -71,66 |
| 4 | holt_winters_semanal | Marc | -41,1 % | 47,93 | 38,58 | 468,6 % | -1,032 | 76,31 | 46,5 % | -1,191 | -57,37 |
| 5 | regresion_calendario | Marc | -41,5 % | 48,07 | 39,72 | 336,6 % | -1,044 | 68,11 | 50,9 % | -0,746 | -54,88 |
| 6 | ultimo_valor | referencia | ref. | 52,99 | 43,96 | 566,6 % | -1,483 | 71,93 | 44,6 % | -0,947 | -50,17 |

## demanda

Demanda eléctrica mensual de España (GWh).

Bloques: entrenamiento 2014-01-01 a 2021-08-01 (92); validación 2021-09-01 a 2024-03-01 (31); prueba 2024-04-01 a 2026-10-01 (31).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **sarima** | Marc | 30,4 % | 658,18 | 515,82 | 2,5 % | 0,699 | 1.346,98 | 5,0 % | 0,283 | -1.073,72 |
| 2 | holt_winters | Marc | 18,2 % | 773,26 | 652,19 | 3,2 % | 0,584 | 1.145,90 | 4,1 % | 0,481 | -863,12 |
| 3 | ingenuo_estacional | referencia | ref. | 945,18 | 763,44 | 3,7 % | 0,379 | 1.095,23 | 3,9 % | 0,526 | -817,45 |
| 4 | media_mensual_3a | referencia | ref. | 1.088,85 | 898,33 | 4,4 % | 0,175 | 906,51 | 3,3 % | 0,675 | -475,75 |
| 5 | gradient_boosting | Arnau | -19,6 % | 1.130,93 | 883,41 | 4,3 % | 0,111 | 1.745,39 | 5,9 % | -0,204 | -1.275,24 |
| 6 | sarima_log | Yixin | -20,5 % | 1.138,70 | 980,13 | 4,8 % | 0,098 | 681,59 | 2,4 % | 0,816 | -79,44 |
| 7 | regresion_tendencia | Marc | -22,3 % | 1.156,38 | 1.015,79 | 5,0 % | 0,070 | 1.078,34 | 3,7 % | 0,540 | -664,15 |
| 8 | media_mensual | referencia | ref. | 1.203,82 | 1.056,15 | 5,2 % | -0,008 | 778,87 | 3,1 % | 0,760 | 191,20 |

## poblacion

Población de cada municipio por año (habitantes).

Bloques: entrenamiento 2015 a 2021 (7); validación 2022 a 2023 (2); prueba 2024 a 2025 (2).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **regresion_global** | Marc | 10,0 % | 447,52 | 71,57 | 3,4 % | 1,000 | 1.655,86 | 3,5 % | 0,999 | -85,30 |
| 2 | ultimo_valor | referencia | ref. | 497,44 | 78,14 | 3,4 % | 1,000 | 1.745,99 | 3,5 % | 0,999 | -101,44 |
| 3 | tendencia_amortiguada | Marc | -9,3 % | 543,92 | 57,41 | 3,5 % | 1,000 | 1.625,16 | 3,5 % | 0,999 | -73,64 |
| 4 | crecimiento_3a | referencia | ref. | 553,98 | 57,27 | 3,8 % | 1,000 | 1.743,14 | 4,2 % | 0,999 | -63,70 |
| 5 | crecimiento_medio | referencia | ref. | 561,24 | 60,77 | 3,6 % | 1,000 | 1.281,60 | 3,4 % | 0,999 | -66,01 |
| 6 | tendencia_lineal | Marc | -77,1 % | 880,81 | 83,16 | 4,7 % | 1,000 | 1.246,69 | 4,5 % | 0,999 | -96,02 |

## viabilidad

Municipios con CPD operativo (partición por provincias de split.py).

Bloques: entrenamiento  (4985, 51 positivos); validación  (1599, 16 positivos); prueba  (1551, 17 positivos).

| # | Candidato | De quién | Mejora | PR-AUC val | ROC-AUC val | recall@50 val | PR-AUC prueba | recall@50 prueba |
|---|---|---|---|---|---|---|---|---|
| 1 | catboost | Yixin | 4,4 % | 0,502 | 0,982 | 0,750 | 0,562 | 0,824 |
| 2 | **ordenar_por_poblacion** | referencia | ref. | 0,481 | 0,965 | 0,688 | 0,450 | 0,824 |
| 3 | random_forest | Arnau | -7,7 % | 0,444 | 0,971 | 0,688 | 0,544 | 0,824 |
| 4 | gradient_boosting | Arnau | -11,2 % | 0,427 | 0,968 | 0,625 | 0,544 | 0,882 |
| 5 | logistica | Arnau | -20,0 % | 0,385 | 0,960 | 0,625 | 0,577 | 0,941 |

## precio_mensual

Precio medio mensual de la electricidad (mercado spot, REE) (€/MWh).

Bloques: entrenamiento 2024-01-01 a 2025-08-01 (20); validación 2025-09-01 a 2026-03-01 (7); prueba 2026-04-01 a 2026-10-01 (7).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_mensual** | referencia | ref. | 31,49 | 24,92 | 76,1 % | -1,394 | 51,86 | 41,6 % | -0,449 | -42,99 |
| 2 | media_mensual_3a | referencia | ref. | 31,49 | 24,92 | 76,1 % | -1,394 | 51,86 | 41,6 % | -0,449 | -42,99 |
| 3 | ingenuo_estacional | referencia | ref. | 42,41 | 32,30 | 110,2 % | -3,342 | 53,91 | 42,4 % | -0,566 | -43,93 |

Fallaron: gradient_boosting (Arnau): ValueError: historia demasiado corta (20 meses).

## co2

Emisiones de la generación eléctrica (kg CO2/MWh).

Bloques: entrenamiento 2015-01-01 a 2022-02-01 (86); validación 2022-03-01 a 2024-07-01 (29); prueba 2024-08-01 a 2026-12-01 (29).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | ref. | 37,56 | 30,92 | 29,4 % | -0,337 | 34,99 | 29,1 % | -2,124 | 27,79 |
| 2 | gradient_boosting | Arnau | -5,5 % | 39,63 | 34,38 | 30,2 % | -0,488 | 49,89 | 38,1 % | -5,351 | -43,37 |
| 3 | ingenuo_estacional | referencia | ref. | 40,82 | 32,58 | 29,6 % | -0,579 | 27,26 | 18,2 % | -0,896 | -1,95 |
| 4 | media_mensual | referencia | ref. | 95,28 | 88,11 | 76,8 % | -7,604 | 95,32 | 85,2 % | -22,182 | 92,10 |

## gas

Precio del gas (MIBGAS-ES) (€/MWh).

Bloques: entrenamiento 2016-01-01 a 2022-07-01 (79); validación 2022-08-01 a 2024-09-01 (26); prueba 2024-10-01 a 2026-11-01 (26).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **media_mensual_3a** | referencia | ref. | 38,14 | 22,51 | 36,2 % | -0,370 | 23,74 | 53,1 % | -1,167 | 16,13 |
| 2 | media_mensual | referencia | ref. | 39,88 | 22,75 | 31,9 % | -0,498 | 19,45 | 28,5 % | -0,454 | -11,28 |
| 3 | ingenuo_estacional | referencia | ref. | 53,56 | 45,84 | 120,3 % | -1,702 | 19,51 | 28,0 % | -0,463 | -11,57 |
| 4 | gradient_boosting | Arnau | -64,8 % | 62,86 | 56,25 | 156,0 % | -2,721 | 29,73 | 35,7 % | -2,396 | -18,92 |

## agua

Precio del agua de red (IPC, 2021 = 100) (índice).

Bloques: entrenamiento 2002-01-01 a 2016-11-01 (179); validación 2016-12-01 a 2021-11-01 (60); prueba 2021-12-01 a 2026-10-01 (59).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **gradient_boosting** | Arnau | 51,0 % | 0,12 | 0,09 | 0,1 % | 0,279 | 8,11 | 6,8 % | -2,060 | -6,75 |
| 2 | ingenuo_estacional | referencia | ref. | 0,24 | 0,20 | 0,2 % | -1,997 | 8,46 | 7,1 % | -2,329 | -7,08 |
| 3 | media_mensual_3a | referencia | ref. | 0,66 | 0,57 | 0,6 % | -22,286 | 8,48 | 7,1 % | -2,346 | -7,11 |
| 4 | media_mensual | referencia | ref. | 17,70 | 17,69 | 19,7 % | -16.815,669 | 20,96 | 20,9 % | -19,428 | -20,45 |

![Mejora sobre la referencia](../img/comparacion/resumen.png)
