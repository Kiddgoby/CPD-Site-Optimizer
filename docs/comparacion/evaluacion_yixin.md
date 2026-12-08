# Comparación común con los candidatos de Yixin

Ejecución del 8 de diciembre de 2026 con Python 3.12.10, CatBoost 1.2.10 y
los candidatos de Arnau, Marc y Yixin. Se aplicó la misma partición y la misma
instantánea para todos los candidatos de cada tarea. Para demanda, octubre
de 2026 es el último mes confirmado. Para clasificación, las tres variables
de movilidad se unieron por INE para todos los clasificadores.

| Entrada | SHA-256 |
| --- | --- |
| `features_modelo.parquet` | `906e892d2e76b97acef1c4b29da29cf8b636307c58b54cd32d9e0318c70b9f3d` |
| `features_movilidad.parquet` | `8a558e6fbf310d2a1aeb8d02fe65df8e50c119c6ba41b61dde9bb0420aad95e1` |
| `ree_demanda_mensual.parquet` | `4772e86a55b90ebfec436662c39cbe8f6a2b10707b0ae32674906b8e445a93ba` |

La mínima mejora para elegir un candidato es del 5 % en validación. En
viabilidad, CatBoost mejora un 3,9 % en PR-AUC y se conserva la referencia
por población. En demanda, el SARIMA de Marc queda primero por RMSE en
validación, mientras que el SARIMA logarítmico de Yixin obtiene el menor
RMSE de prueba. Estas cifras corresponden al protocolo 60/20/20 y se
presentan junto a los [ensayos específicos de horizonte a diez años](../12_demanda_yixin.md).

## Reproducir

```powershell
python -m pip install -r requirements-catboost.txt
python -m src.models.comparar --tarea demanda --tarea viabilidad --corte-demanda 2026-10 --movilidad data/gold/features_movilidad.parquet --salida data/gold/comparacion_entrega
```

Genera primero la [movilidad Gold](../09_catboost_yixin.md) si falta.
La ejecución registrada usó el backend de hilos de Joblib en Windows.
La salida incluye CSV, JSON, un informe y el gráfico comparativo.

## Resumen

| Tarea | Ganador | De quién | Por qué |
|---|---|---|---|
| demanda | sarima | Marc | mejora la referencia un 30,4 % en validación |
| viabilidad | ordenar_por_poblacion | referencia | el mejor modelo (catboost, Yixin) solo mejora un 3,9 % (hace falta un 5 %): no compensa |

## demanda

Demanda eléctrica mensual de España (GWh).

Bloques: entrenamiento 2014-01-01 a 2021-08-01 (92); validación 2021-09-01 a 2024-03-01 (31); prueba 2024-04-01 a 2026-10-01 (31).

| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **sarima** | Marc | 30,4 % | 658,18 | 515,82 | 2,5 % | 0,699 | 1.349,88 | 5,0 % | 0,280 | -1.076,03 |
| 2 | holt_winters | Marc | 18,2 % | 773,32 | 652,24 | 3,2 % | 0,584 | 1.148,40 | 4,1 % | 0,479 | -865,55 |
| 3 | ingenuo_estacional | referencia | ref. | 945,18 | 763,44 | 3,7 % | 0,379 | 1.097,94 | 3,9 % | 0,524 | -819,76 |
| 4 | media_mensual_3a | referencia | ref. | 1.088,85 | 898,33 | 4,4 % | 0,175 | 909,06 | 3,3 % | 0,673 | -478,07 |
| 5 | gradient_boosting | Arnau | -19,6 % | 1.130,93 | 883,41 | 4,3 % | 0,111 | 1.747,53 | 5,9 % | -0,207 | -1.277,55 |
| 6 | sarima_log | Yixin | -20,5 % | 1.138,73 | 980,15 | 4,8 % | 0,098 | 682,57 | 2,4 % | 0,816 | -81,76 |
| 7 | regresion_tendencia | Marc | -22,3 % | 1.156,38 | 1.015,79 | 5,0 % | 0,070 | 1.080,68 | 3,7 % | 0,538 | -666,47 |
| 8 | media_mensual | referencia | ref. | 1.203,82 | 1.056,15 | 5,2 % | -0,008 | 779,33 | 3,1 % | 0,760 | 188,88 |

## viabilidad

Municipios con CPD operativo (partición por provincias de split.py).

Bloques: entrenamiento  (4985, 51 positivos); validación  (1599, 16 positivos); prueba  (1551, 17 positivos).

| # | Candidato | De quién | Mejora | PR-AUC val | ROC-AUC val | recall@50 val | PR-AUC prueba | recall@50 prueba |
|---|---|---|---|---|---|---|---|---|
| 1 | catboost | Yixin | 3,9 % | 0,500 | 0,981 | 0,750 | 0,504 | 0,824 |
| 2 | **ordenar_por_poblacion** | referencia | ref. | 0,481 | 0,965 | 0,688 | 0,450 | 0,824 |
| 3 | random_forest | Arnau | -8,2 % | 0,442 | 0,971 | 0,688 | 0,541 | 0,824 |
| 4 | gradient_boosting | Arnau | -8,9 % | 0,438 | 0,969 | 0,688 | 0,545 | 0,882 |
| 5 | logistica | Arnau | -21,2 % | 0,379 | 0,961 | 0,625 | 0,580 | 0,941 |
