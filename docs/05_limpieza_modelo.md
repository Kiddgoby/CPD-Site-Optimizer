# 05 · Limpieza de los datos para el modelo

`src/models/limpieza.py` prepara la tabla con la que se entrena el modelo. Lee `data/gold/features.parquet` (la vista `vw_features_municipio`, 8.135 municipios × 66 columnas) y escribe `data/gold/features_modelo.parquet` (8.135 × 67).

```bash
python -m src.warehouse.build      # si no existe features.parquet
python -m src.models.limpieza      # data/gold/features_modelo.parquet
python -m src.models.split         # comprueba la partición 60/20/20 sobre la tabla limpia
```

Silver no se toca: allí los atípicos y los vacíos se conservan tal como vienen de la fuente (ver [04_calidad_datos.md](04_calidad_datos.md)). Aquí se aplican las decisiones que solo tienen sentido para el modelo. La escritura es atómica (temporal, validación y reemplazo) y cada ejecución queda registrada en `data/bronze/_manifest.jsonl`.

## 1. Columnas que se quitan (11)

| Motivo | Columnas |
|---|---|
| Constantes (un solo valor) | `regulacion_provisional`, `anio_poblacion`, `anio_renta`, `periodo_paro` |
| Texto libre (dejaría memorizar el sitio) | `nudo_ree_cercano`, `amarre_cable_cercano` |
| Casi duplicadas según la EDA (Spearman > 0,9) | `poblacion_2015` (≈ `poblacion`), `parados_medios_12m` (≈ `poblacion`), `pct_inundable_t500` (≈ `pct_inundable_t100`), `renta_mediana_uc` (≈ `renta_neta_persona`, y un 17,5 % vacía) |
| Sustituidas por una variable nueva | `dias_tmedia_menor_18` → `pct_free_cooling`, `valor_tasado_origen` → `valor_tasado_provincial` |

## 2. Vacíos

| Columna | Vacíos | Qué significa | Qué se hace |
|---|---:|---|---|
| `mag_max_50km` | 518 | No hubo terremotos en 50 km | 0 |
| `dist_nudo_100mw_km` | 90 | Canarias, Ceuta y Melilla no tienen ningún nudo de 100 MW en su sistema eléctrico | Distancia máxima observada y marca `sin_nudo_100mw` |
| Renta, crecimiento, paro, población, distancias a nudos, valor tasado | 1 a 83 | La fuente no publica el dato | Se dejan vacíos con una marca `falta_<columna>` y se imputan dentro del modelo con la mediana del conjunto de entrenamiento, para no filtrar información de validación ni de prueba |

## 3. Valores extremos

Los atípicos son valores reales (Madrid, campus de hiperescala, nudos de 400 kV), así que no se borran. Solo se recortan dos casos que no aportan información:

- `dist_rio_principal_km` a 150 km (152 municipios). En Canarias no hay ríos en la fuente y salían distancias de hasta 874 km.
- `crecimiento_poblacion_pct` a los percentiles 1 y 99 (−38,6 % y +41,0 %). Son pueblos muy pequeños donde unos pocos vecinos cambian mucho el porcentaje.

## 4. Logaritmos

Las variables muy sesgadas se sustituyen por `log1p(x)`, con el prefijo `log_`: población, población a 50 km, MW libres (nudo, 25 km y 50 km), terremotos (todos y de magnitud 4 o más), universidades, bomberos, embalses, suelo industrial, amarres de cable, valor tasado y % inundable.

## 5. Variables nuevas

| Variable | Cómo se calcula | Por qué |
|---|---|---|
| `es_insular` | Provincia en Baleares o Canarias | Allí cambian la red eléctrica, los cables y los ríos |
| `pct_free_cooling` | Días con temperatura media < 18 ºC / 365 | Parte del año en que se puede refrigerar con aire exterior |
| `poblacion_50km` (en log) | Suma de la población de los municipios a menos de 50 km (BallTree con distancia haversine) | Mercado y talento cercano, más allá del propio municipio |
| `valor_tasado_provincial` | 1 si el valor tasado es la media de la provincia y no el del municipio | Indica que el dato es aproximado |

## 6. Fuga de la etiqueta

Además de las columnas de CPD operativos que ya excluía la partición, `src/models/split.py` excluye ahora también los **CPD en cartera** (`n_cpd_cartera`, `mw_cpd_cartera` y sus versiones a 50 km): casi siempre están donde ya hay CPD y delatan la etiqueta. La EDA los marcaba como "revisar". Siguen en el fichero porque la regla de saturación usará los MW instalados.

Con todo esto quedan **50 variables predictoras**, todas numéricas. La partición no cambia: 4.977 / 1.562 / 1.596 municipios (51 / 15 / 18 con CPD) y ninguna provincia compartida entre entrenamiento y prueba.

Tests: `tests/test_limpieza.py`.
