# 12 · Previsión de la demanda eléctrica de España a diez años

## Objetivo y datos

Esta previsión responde a la pregunta del enunciado sobre la evolución de
la demanda eléctrica en los próximos diez años. La unidad de trabajo es un
mes de demanda del conjunto de España, expresada en GWh. El módulo se
implementó y evaluó de forma independiente en la rama `yixin-model`.

Se emplea la serie de REE ya preparada por el proyecto. El proceso de
electricidad normaliza los datos en Silver y el exportador del dashboard
publica `data/gold/dash_demanda_mensual.parquet`. La previsión lee la
columna en MWh, la divide entre 1.000 y comprueba la continuidad, la
unicidad y los valores válidos. Se conservaron **154 meses**, de
enero de 2014 a octubre de 2026. La instantánea incluye un registro de
noviembre de 2026 cuyo cierre no se verificó y se dejó fuera del ajuste.
La huella SHA-256 del fichero de entrada y el corte se guardan en JSON.

## Método y verificación

Se compararon dos formas de prever la serie:

- **Referencia estacional:** repite los doce últimos meses conocidos en
  su mismo orden. Permite comprobar si aprender un patrón mejora una regla
  sencilla.
- **SARIMA (1,0,1)(0,1,1)[12]:** estima relaciones entre meses y la
  estacionalidad de un año sobre el logaritmo de la demanda. Se comprueba
  la convergencia antes de aceptar una previsión. El ajuste utiliza Powell
  con un máximo de 150 iteraciones.

Se usaron tres bloques de validación de 24 meses, sin solaparse entre sí.
En cada bloque se entrenó con todos los meses anteriores. La selección se
realizó por RMSE a partir de las 72 predicciones de validación juntas. Los
24 meses más recientes se reservaron para comprobar el método elegido.

| Bloque de validación | Referencia, RMSE (GWh) | SARIMA, RMSE (GWh) |
|---|---:|---:|
| Nov. 2018 – oct. 2020 | 1.476 | 1.395 |
| Nov. 2020 – oct. 2022 | 1.241 | 710 |
| Nov. 2022 – oct. 2024 | 988 | 984 |
| **Validación global** | **1.251** | **1.068** |

SARIMA redujo el RMSE global de validación un **14,6 %**. La ventaja varía
entre ventanas, por ejemplo, en la última fue de unos 4 GWh.

| Prueba, nov. 2024 – oct. 2026 | Referencia | SARIMA |
|---|---:|---:|
| MAE (GWh) | 901 | 559 |
| RMSE (GWh) | 1.199 | 771 |
| MAPE (%) | 4,04 | 2,54 |
| Sesgo, previsto − real (GWh) | −797 | −274 |

En prueba, SARIMA redujo el RMSE un **35,7 %** y tendió a subestimar la
demanda en 274 GWh por mes. Las medidas se publican con más precisión en
el JSON de resultados.

## Proyección y uso en el proyecto

Tras evaluar, se reajustó el método elegido con los 154 meses. El resultado
incluye **120 valores mensuales consecutivos, de noviembre de 2026 a octubre
de 2036**. Las tres cifras siguientes son sumas de doce meses consecutivos:

| Intervalo | Demanda proyectada (TWh) |
|---|---:|
| Nov. 2026 – oct. 2027 | 257,96 |
| Nov. 2030 – oct. 2031 | 256,77 |
| Nov. 2035 – oct. 2036 | 256,77 |

El modelo converge a un perfil estacional casi constante. Esta es una
proyección condicionada a la historia observada. El ejercicio de prueba
cubre dos años y la incertidumbre a diez años queda sin medir. Cambios en
electrificación, nuevos CPD o en la red podrían alterar la tendencia.

![Demanda observada, prueba de los modelos y proyección a diez años](img/demanda_yixin.png)

La serie anual o mensual puede mostrarse como contexto en la vista de
cliente. La potencia libre de un nudo se mide en MW, es local y necesita
información adicional. Las 120 previsiones nacionales se mantienen fuera
del ranking municipal actual. La estimación de condiciones de refrigeración
por lugar queda pendiente de un análisis específico.

## Reproducir y entregar

Con el intérprete del proyecto, el entorno de `requirements.txt` y la
tabla Gold preparada, ejecutar desde la raíz de la rama:

```bash
python -m src.models.demanda_yixin --corte 2026-10
python -m pytest -q tests/test_demanda_yixin.py
```

| Salida | Contenido |
|---|---|
| `data/gold/prevision_demanda_yixin.parquet` | 120 meses, demanda prevista en GWh y método elegido. |
| `data/gold/prueba_demanda_yixin.parquet` | Observaciones y previsiones de ambos métodos en los 24 meses de prueba. |
| `data/gold/metricas_demanda_yixin.json` | Cortes, configuración, huella de entrada y errores por ventana. |
| `docs/img/demanda_yixin.png` | Gráfico de prueba y de proyección para el informe y la demostración. |

Para el vídeo, mostrar primero la comparación con la demanda observada y
después el horizonte de diez años, indicando el ámbito nacional y la
duración de la prueba. La integración con la web de cliente y la grabación
siguen pendientes.
