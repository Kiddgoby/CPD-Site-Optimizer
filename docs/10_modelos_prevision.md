# 10 · Modelos de previsión con gradient boosting (F1-F6)

Generado por `python -m src.models.prevision` el 2026-12-04 16:06. Plan en [09_plan_modelos.md](09_plan_modelos.md); métricas completas en [modelo/metricas_prevision.json](modelo/metricas_prevision.json). Explicación para el equipo, con gráficos, en [11_modelos_explicados.md](11_modelos_explicados.md).

## Cómo se ha hecho

- **Un solo algoritmo** para las seis previsiones: `HistGradientBoostingRegressor` de scikit-learn.
- **Reserva 60/20/20 por orden de tiempo.** El modelo se **entrena solo con el 60 %** más antiguo; los hiperparámetros se eligen dentro de ese 60 % (validación cruzada temporal). El 20 % de validación decide si la aplicación usa el modelo o la referencia sin modelo (regla del 5 % de `forecasting.py`). El último 20 % (prueba) se mira una vez, **con el mismo modelo del 60 %**: los meses de validación solo entran como historia (retardos), no para reentrenar.
- **Cada bloque se prevé entero de una vez** (recursivo: cada mes previsto alimenta al siguiente), porque al proyecto le interesa el largo plazo.
- **Los árboles no extrapolan:** F1-F5 predicen cada mes respecto a la media del último año (en logaritmo), con salvaguardas para que la previsión recursiva no se dispare; F6 predice la anomalía sobre la climatología y la tendencia de cada punto (ajustadas con el 60 %).
- **Bandas p10-p90:** gradient boosting con pérdida cuantil, calibrado en validación (conformal) para cubrir el 80 % y centrado en el método que usa la aplicación. La prueba mide si de verdad lo cubre.
- **Previsión hasta 2036** con el modelo entrenado con el 60 % de los datos.

## F1-F5 · Series mensuales

| serie | entrenamiento | validación | prueba | GB val (RMSE) | mejor referencia val (RMSE) | ¿usa el modelo? | GB prueba (MAPE %) | referencia prueba (MAPE %) | cobertura p10-p90 en prueba |
|---|---|---|---|---|---|---|---|---|---|
| F1_demanda (GWh) | 2014-01 → 2021-08 | 2021-09 → 2024-03 | 2024-04 → 2026-10 | 1.130,93 | 945,18 (ingenuo_estacional) | no (-19,6 %) | 4,5 | 3,9 | 71 % |
| F3_co2 (kg CO2/MWh) | 2015-01 → 2022-02 | 2022-03 → 2024-07 | 2024-08 → 2026-11 | 39,63 | 37,56 (media_mensual_3a) | no (-5,5 %) | 24,1 | 29,5 | 68 % |
| F4_agua (índice) | 2002-01 → 2016-11 | 2016-12 → 2021-11 | 2021-12 → 2026-10 | 0,12 | 0,24 (ingenuo_estacional) | sí (51,0 %) | 6,2 | 7,1 | 3 % |
| F5_gas (€/MWh) | 2016-01 → 2022-07 | 2022-08 → 2024-09 | 2024-10 → 2026-11 | 62,86 | 38,14 (media_mensual_3a) | no (-64,8 %) | 54,9 | 53,1 | 96 % |
| F2_precio_electricidad (€/MWh) | 2014-01 → 2021-09 | 2021-10 → 2024-04 | 2024-05 → 2026-11 | 172,99 | 94,75 (ingenuo_estacional) | no (-82,6 %) | 51,3 | 52,6 | 100 % |

«¿Usa el modelo?»: sí si en validación baja el RMSE de la mejor referencia al menos un 5 % (entre paréntesis, la mejora). La decisión no se cambia mirando la prueba.

- **Demanda eléctrica de España**: la aplicación usa `ingenuo_estacional`; media prevista 2027: 21.892,19 GWh, 2030: 21.892,19 GWh, 2036: 21.892,19 GWh.
- **Emisiones de la generación eléctrica**: la aplicación usa `media_mensual_3a`; media prevista 2027: 104,91 kg CO2/MWh, 2030: 104,91 kg CO2/MWh, 2036: 104,91 kg CO2/MWh.
- **Precio del agua de red (IPC, 2021 = 100)**: la aplicación usa `gradient_boosting`; media prevista 2027: 108,23 índice, 2030: 129,14 índice, 2036: 180,77 índice.
- **Precio del gas (MIBGAS-ES)**: la aplicación usa `media_mensual_3a`; media prevista 2027: 41,77 €/MWh, 2030: 41,77 €/MWh, 2036: 41,77 €/MWh. Precio para el CPD: + 6,45 €/MWh de peajes, cargos e impuestos (Eurostat, GJ100000-999999).
- **Precio de la electricidad (spot)**: la aplicación usa `ingenuo_estacional`; media prevista 2027: 89,56 €/MWh, 2030: 89,56 €/MWh, 2036: 89,56 €/MWh. Precio para el CPD: + 27,68 €/MWh de peajes, cargos e impuestos (Eurostat, MWH70000-149999).

## F6 · Clima de cada mes (150 puntos)

| variable | GB val (MAE) | mejor referencia val (MAE) | ¿usa el modelo? | GB prueba (MAE) | referencia prueba (MAE) | cobertura p10-p90 en prueba |
|---|---|---|---|---|---|---|
| Temperatura media del mes (ºC) | 1,07 | 0,98 (climatologia_tendencia) | no (-9,4 %) | 1,47 | 1,30 | 67 % |
| Máxima del mes (ºC) | 1,56 | 1,53 (climatologia_tendencia) | no (-2,1 %) | 1,61 | 1,60 | 78 % |
| Bulbo húmedo medio (ºC) | 0,96 | 0,83 (media_mensual_3a) | no (-14,8 %) | 1,44 | 0,96 | 76 % |
| Bulbo húmedo máximo del mes (ºC) | 0,84 | 0,82 (climatologia_tendencia) | no (-3,7 %) | 1,01 | 1,01 | 69 % |
| Días con más de 35 ºC | 0,65 | 0,64 (climatologia_tendencia) | no (-4,4 %) | 0,87 | 0,90 | 73 % |

Bloques: entrenamiento 1996-01 → 2013-12, validación 2014-01 → 2019-12, prueba 2020-01 → 2025-12.

**Aviso de calor en prueba:** de 1614 meses-punto que pasaron de 35 ºC, el cuantil 90 avisó del 95 % (precisión del aviso: 70 %).

## Calendario de refrigeración (reglas sobre F6)

Por punto y mes, media de 2027-2036. Un modo es **verde** si ni en un año caluroso (p90) el aire de entrada a los servidores pasa de 32 ºC (ASHRAE A1), **ámbar** si solo en un año caluroso y **rojo** si también en uno normal. Cada mes se recomienda el modo verde más barato (aire exterior, después adiabática, después enfriadoras).

| modo recomendado | % de meses-punto |
|---|---|
| aire_exterior | 62,5 % |
| adiabatica | 37,5 % |

Ejemplos (punto de la rejilla más cercano):

- **Madrid:** aire_exterior: nov-abr; adiabatica: may-oct
- **Barcelona:** aire_exterior: todo el año
- **Sevilla:** aire_exterior: nov-mar; adiabatica: abr-oct
- **Zaragoza:** aire_exterior: nov-mar; adiabatica: abr-oct
- **Bilbao:** aire_exterior: oct-may; adiabatica: jun-sep

## Limitaciones

- La prueba de F1-F5 cubre unos 2,5 años; más allá la previsión es una extrapolación.
- Banda demasiado estrecha en F4_agua: el bloque de validación con el que se calibra fue más tranquilo que la prueba, así que la incertidumbre real es mayor que la mostrada.
- Banda muy ancha en F5_gas, F2_precio_electricidad: la validación cae en la crisis energética de 2021-2023; el precio a largo plazo es muy incierto y la aplicación debe tratarlo como escenarios.
- F6 no predice el tiempo de un día concreto, sino cómo será cada mes. Para avisar de una ola de calor la semana que viene hace falta un servicio de previsión meteorológica.
- Los umbrales de refrigeración, PUE y WUE son supuestos de la literatura (ASHRAE, fabricantes).
