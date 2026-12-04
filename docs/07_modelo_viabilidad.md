# 07 · Modelo de viabilidad (fase 4)

Generado por `python -m src.models.clasificador` el 2026-12-03 19:29. Métricas completas en [modelo/metricas.json](modelo/metricas.json).

## 1. Planteamiento

- **Etiqueta:** `tiene_cpd_operativo` (84 municipios con CPD de 8135, 1 de cada 96).
- **Variables:** 30 predictoras numéricas de `features_modelo.parquet` (sin las columnas con fuga ni los identificadores de `split.py`).
- **Partición:** train 4985 (51 con CPD), val 1599 (16 con CPD), test 1551 (17 con CPD). Agrupada por provincia: ninguna provincia está a la vez en entrenamiento y prueba.
- **Métrica principal:** PR-AUC (precisión media). Con este desbalance, un modelo que diga siempre «no» acierta el 99 %, así que la exactitud no sirve. También se mide la precisión y la cobertura entre los k primeros municipios del ranking.

## 2. Selección del modelo (validación)

Se entrenan los candidatos con el bloque de entrenamiento y se comparan en validación. La prueba no se mira hasta el final.

| familia | parametros | pr_auc | roc_auc | recall@50 |
|---|---|---|---|---|
| logistica | {"C": 0.01} | 0.387 | 0.961 | 0.688 |
| logistica | {"C": 0.1} | 0.340 | 0.943 | 0.562 |
| logistica | {"C": 1.0} | 0.252 | 0.915 | 0.438 |
| random_forest | {"min_samples_leaf": 3, "max_depth": null} | 0.374 | 0.960 | 0.500 |
| random_forest | {"min_samples_leaf": 3, "max_depth": 12} | 0.365 | 0.965 | 0.562 |
| random_forest | {"min_samples_leaf": 10, "max_depth": null} | 0.375 | 0.970 | 0.625 |
| random_forest | {"min_samples_leaf": 10, "max_depth": 12} | 0.371 | 0.970 | 0.625 |
| gradient_boosting | {"learning_rate": 0.03, "min_samples_leaf": 20} | 0.399 | 0.964 | 0.750 |
| gradient_boosting | {"learning_rate": 0.03, "min_samples_leaf": 50} | 0.436 | 0.956 | 0.688 |
| gradient_boosting | {"learning_rate": 0.1, "min_samples_leaf": 20} | 0.384 | 0.969 | 0.688 |
| gradient_boosting | {"learning_rate": 0.1, "min_samples_leaf": 50} | 0.438 | 0.951 | 0.688 |

**Elegido:** gradient_boosting {"learning_rate": 0.03, "max_leaf_nodes": 31, "min_samples_leaf": 20, "class_weight": null, "variables": "top30"} (PR-AUC en validación 0.447; azar 0.010; ordenar por población 0.481).

**Ajuste fino de gradient boosting** (el algoritmo común del proyecto), elegido solo con el 60 % de entrenamiento (validación cruzada agrupada por provincia, 48 combinaciones): {"learning_rate": 0.03, "max_leaf_nodes": 31, "min_samples_leaf": 20, "class_weight": null} con 30 variables (top30), PR-AUC en CV 0.428 ± 0.124. En validación: 0.447 frente a 0.438 del mejor candidato -> **se usa**.

Validación cruzada agrupada por provincia sobre entrenamiento + validación (5 pliegues): PR-AUC 0.425 ± 0.078 frente a 0.455 ± 0.044 de ordenar por población; el modelo gana en 1 de 5 pliegues.

**Lectura:** con 16-17 municipios con CPD por bloque la varianza es grande. La población sola ya explica buena parte de dónde están hoy los CPD; el modelo aporta sobre todo al combinarla con conectividad (5G, fibra), tejido empresarial TIC y suelo industrial. Que la energía, el agua, el clima y los riesgos apenas pesen no significa que no importen: la etiqueta mide dónde hay CPD hoy (decisiones pasadas, muy urbanas), no dónde serían viables. Por eso el índice final debe combinar este modelo con criterios expertos (índice 0-100 por temas).

## 3. Resultado en prueba (una sola vez)

Con el modelo entrenado **solo con el 60 %** de entrenamiento: validación y prueba no se usan para entrenar.

| modelo | pr_auc | roc_auc | precision@25 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|
| elegido | 0.618 | 0.986 | 0.480 | 0.706 | 0.824 | 0.882 |
| población | 0.450 | 0.982 | 0.440 | 0.647 | 0.824 | 0.941 |

Hay 17 municipios con CPD en prueba. 
![Curva PR en prueba](img/modelo/curva_pr_prueba.png)

## 4. Qué pesa en el modelo

Importancia por permutación en validación: cuánto baja la PR-AUC al desordenar cada variable (media de 10 repeticiones).

![Importancia](img/modelo/importancia.png)

| tema | caida_pr_auc | variables |
|---|---|---|
| Población y talento | 0.449 | 8 |
| Territorio y accesos | 0.250 | 5 |
| Conectividad | 0.204 | 2 |
| Economía | 0.128 | 4 |
| Agua y sequía | 0.054 | 5 |
| Energía | 0.034 | 2 |
| Riesgos | 0.016 | 3 |
| Clima | 0.000 | 1 |

## 5. Validación temporal: ¿acierta dónde llegan los CPD nuevos?

Ningún CPD trae fecha de apertura (el Observatorio no la publica y la fecha de alta de PeeringDB solo cubre unos pocos), así que no se puede cortar por un año concreto. El estado hace de tiempo: el modelo se entrena **solo con los CPD operativos** (presente) y se reservan, sin usarlos nunca para entrenar, los CPD **en construcción o planificados** (futuro). Se mide en los 8,051 municipios que hoy no tienen CPD: 31 recibirán el primero. Se usan las puntuaciones fuera de muestra (el modelo no ha visto la provincia).

| modelo | pr_auc | roc_auc | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|
| elegido | 0.023 | 0.721 | 0.065 | 0.065 | 0.161 |
| población | 0.045 | 0.812 | 0.129 | 0.194 | 0.226 |

Azar: PR-AUC 0.0039. De los 31 municipios con CPD futuro, 5 están entre los 100 primeros del ranking (de 8,051); puesto mediano 1696.

Limitación: las variables son una foto actual (2024-2025), no la situación de cuando se decidió cada CPD; la validación temporal es aproximada.

## 6. Ablación: CPD en cartera

Con las 4 columnas de cartera (planificados y en construcción) la PR-AUC de validación pasa de 0.447 a 0.433. No mejoran el modelo: se quedan fuera igualmente por fuga.

## 7. Ranking y regla de saturación

Cada municipio se puntúa con un modelo que no ha visto su provincia (5 pliegues agrupados), así el ranking no premia haber estado en el entrenamiento. La probabilidad es relativa (los pesos de clase la inflan); sirve para ordenar, no como probabilidad real.

**Saturación (propuesta, a validar por el equipo):** `saturacion = MW de CPD a 50 km / (MW de CPD a 50 km + MW libres a 50 km)` y `puntuacion_ajustada = probabilidad x (1 - 0.5 x saturacion)`. `indice_viabilidad` es el percentil (0-100) de la puntuación ajustada. El índice experto con pesos por tema sigue pendiente.

**Los 15 municipios sin CPD mejor puntuados** (candidatos):

| puesto | municipio | provincia | indice | saturacion |
|---|---|---|---|---|
| 2 | Santa Cruz de Tenerife | Santa Cruz de Tenerife | 100.000 | 0.000 |
| 7 | Oleiros | Coruña, A | 99.900 | 0.000 |
| 9 | Alboraia / Alboraya | Valencia/València | 99.900 | 0.021 |
| 10 | Alacant / Alicante | Alicante/Alacant | 99.900 | 0.000 |
| 12 | Vitoria-Gasteiz | Araba/Álava | 99.900 | 0.170 |
| 16 | Burgos | Burgos | 99.800 | 0.000 |
| 17 | Barakaldo | Bizkaia | 99.800 | 0.089 |
| 18 | Catarroja | Valencia/València | 99.800 | 0.021 |
| 20 | Pontevedra | Pontevedra | 99.800 | 0.000 |
| 24 | Irun | Gipuzkoa | 99.700 | 0.000 |
| 26 | Getxo | Bizkaia | 99.700 | 0.089 |
| 27 | Salamanca | Salamanca | 99.700 | 0.000 |
| 28 | Mairena del Aljarafe | Sevilla | 99.700 | 0.003 |
| 29 | Manises | Valencia/València | 99.700 | 0.021 |
| 35 | Adeje | Santa Cruz de Tenerife | 99.600 | 0.000 |

## 8. Limitaciones

- La etiqueta es dónde hay CPD hoy, no dónde serían viables: el modelo aprende el patrón actual (grandes áreas urbanas y su entorno).
- Solo hay 84 positivos; con 16-17 por bloque las métricas tienen mucha varianza (ver la desviación de la validación cruzada).
- La saturación y su peso son una propuesta; el índice experto 0-100 por temas está pendiente.

Salidas: `data/gold/ranking_municipios.parquet`, `data/gold/modelo_viabilidad.joblib` (entrenado con el 60 % de los municipios).
