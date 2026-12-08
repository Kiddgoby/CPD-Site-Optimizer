# Prueba común para comparar modelos

Cada integrante hace sus modelos y después escogemos uno por tarea. Para que la
elección se haga con datos y no a ojo, todos los modelos pasan por el mismo
script, con la misma partición y las mismas métricas:

```bash
python -m src.models.comparar            # todo
python -m src.models.comparar --listar   # qué tareas y candidatos hay
```

El resultado queda en [comparacion/informe.md](comparacion/informe.md)
(tablas y ganador por tarea), `docs/comparacion/resultados.csv` y
`docs/img/comparacion/resumen.png`.

La [evaluación con movilidad](comparacion/evaluacion_yixin.md) incorpora los
candidatos SARIMA y CatBoost de Yixin. Usa `--salida ruta` para guardar una
comparación parcial con su propio CSV, JSON, informe y gráfico. La opción
`--movilidad ruta/al/parquet` añade las mismas tres columnas censales a
todos los clasificadores y verifica la cobertura de INE. La opción
`--corte-demanda AAAA-MM` fija el último mes confirmado para todos los
candidatos de demanda. CatBoost requiere `requirements-catboost.txt`.

## Validación con varios cortes

Una sola ventana de validación puede dar un ganador por suerte: en demanda, por
ejemplo, el 20 % de validación cae justo en la crisis de precios de 2022. Por
eso hay una segunda comprobación, también dentro del 80 % de validación (la
prueba no se toca):

```bash
python -m src.models.robustez --movilidad data/gold/features_movilidad.parquet
```

- **Series y población:** 3 orígenes repartidos entre el 40 % y el 60 % de la
  serie; en cada uno se entrena con lo anterior y se predice lo mismo que en la
  validación oficial. Se compara el RMSE medio. El último origen es el oficial.
- **Viabilidad:** los 4 grupos de provincias que no son prueba se turnan como
  validación, así la PR-AUC se calcula con 67 municipios con CPD en vez de 16.

Un modelo se queda si mejora la mejor referencia un 5 % en la validación
oficial **y** también en la de varios cortes. El resultado está en
[comparacion/robustez.md](comparacion/robustez.md) y la decisión final, con el
porqué de cada tarea, en [comparacion/eleccion_modelos.md](comparacion/eleccion_modelos.md).

## Cómo añadir tus modelos

1. Copia `src/models/candidatos/_plantilla.py` como
   `src/models/candidatos/<tu_nombre>.py`. Un fichero por persona, así nadie
   pisa el de otro al unir ramas.
2. Escribe una función por modelo y apúntala en `CANDIDATOS` con la tarea, un
   nombre y una descripción.
3. Ejecuta `python -m src.models.comparar --autor <TuNombre>` para ver solo lo
   tuyo frente a las referencias.

No hace falta que todos hagamos modelos de lo mismo:

- Si eres el único con modelos de una tarea, se comparan igual contra las
  referencias sin modelo.
- Si predices algo que no está en la lista, defínelo en `TAREAS` dentro de tu
  fichero (tipo, función que carga los datos, descripción y unidad). Entra en
  la comparación con las mismas reglas.
- Si un modelo falla o devuelve un tamaño equivocado, sale en la tabla como
  error y el resto se evalúa igual.

## Tareas que ya existen

| Tarea | Tipo | Datos | Qué recibe tu función |
|---|---|---|---|
| temperatura, lluvia, calor_extremo, humedad | serie mensual | NASA POWER (media de la rejilla) | `(historia, horizonte)` |
| precio | serie diaria | Precio spot de REE | `(historia, horizonte)` |
| demanda | serie mensual | Demanda de REE (GWh) | `(historia, horizonte)` |
| poblacion | panel | Padrón por municipio y año | `(H, horizonte)`, H = municipios x años |
| viabilidad | clasificación | `features_modelo.parquet` | `(X_train, y_train, X_eval)` |

En las series, si la función tiene un tercer parámetro (`contexto`) recibe
también las fechas a predecir y otras series cortadas en la misma fecha. Así se
puede usar, por ejemplo, la temperatura para predecir la demanda sin ver el
futuro.

## Reglas (iguales para todos)

- **Partición:** 60/20/20 en orden temporal. El modelo se entrena con el 60 %
  más antiguo y predice el 20 % siguiente (validación). Después se entrena con
  el 80 % y predice el último 20 % (prueba). En viabilidad no hay fechas: se usa
  la partición 60/20/20 por provincias de `src/models/split.py`, la misma del
  clasificador.
- **Métricas:** en series y población, MAE, RMSE, MAPE, R² y sesgo; se elige
  por RMSE. En viabilidad, PR-AUC, ROC-AUC y precisión y cobertura en los 25,
  50 y 100 primeros; se elige por PR-AUC.
- **Referencias sin modelo:** cada tarea lleva las suyas (repetir el último
  año, la media de cada mes, el crecimiento medio, ordenar por población...).
  Un modelo solo merece la pena si mejora la mejor referencia al menos un 5 %
  en validación. Si no, nos quedamos con la referencia.
- **Se elige en validación.** La prueba se enseña para ver si el resultado se
  mantiene, pero no se usa para elegir; si no, dejaría de ser una prueba.

Los tests de `tests/test_comparar.py` comprueban la partición, las métricas, la
regla del 5 % y que un fichero roto, una tarea nueva o un modelo que falla no
paran la comparación.
