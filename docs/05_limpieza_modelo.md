# 05 · Limpieza de los datos para el modelo

`src/models/limpieza.py` prepara la tabla con la que se entrena el modelo. Lee `data/gold/features.parquet` (la vista `vw_features_municipio`, 8.135 municipios × 137 columnas) y escribe `data/gold/features_modelo.parquet` (8.135 × 122).

```bash
python -m src.warehouse.build      # si no existe features.parquet
python -m src.models.limpieza      # data/gold/features_modelo.parquet
python -m src.models.split         # comprueba la partición 60/20/20 sobre la tabla limpia
```

Silver no se toca: allí los atípicos y los vacíos se conservan tal como vienen de la fuente (ver [04_calidad_datos.md](04_calidad_datos.md)). Aquí se aplican las decisiones que solo tienen sentido para el modelo. La escritura es atómica (temporal, validación y reemplazo) y cada ejecución queda registrada en `data/bronze/_manifest.jsonl`.

## 1. Columnas que se quitan (36)

| Motivo | Columnas |
|---|---|
| Constantes (un solo valor) | `regulacion_provisional`, `anio_poblacion`, `anio_renta`, `periodo_paro` |
| Texto libre (dejaría memorizar el sitio) | `nudo_ree_cercano`, `amarre_cable_cercano` |
| Casi duplicadas según la EDA (Spearman > 0,9) | `poblacion_2015` (≈ `poblacion`), `parados_medios_12m` (≈ `poblacion`), `pct_inundable_t500` (≈ `pct_inundable_t100`), `renta_mediana_uc` (≈ `renta_neta_persona`, y un 17,5 % vacía) |
| Sustituidas por una variable nueva | `dias_tmedia_menor_18` y `dias_tmedia_menor_18_anual` → `pct_free_cooling`, `valor_tasado_origen` → `valor_tasado_provincial`, `pct_ftth_anio_anterior` → `var_ftth_pp` |
| Casi duplicadas entre los datos del enunciado (Spearman > 0,9) | `pct_generacion_sin_emisiones` (= `co2_kg_mwh`), `n_centrales_renovables_50km` (≈ `n_centrales_50km`), `bws_raw`, `bws_cat`, `riesgo_hidrico_score` y `riesgo_hidrico_cat` (≈ `bws_score`), `drr_cat` (tramos de `drr_score`), `empresas_total` (≈ `poblacion`), `empresas_industria` y `empresas_tic` (≈ sus porcentajes), `indice_envejecimiento` (≈ `pct_menores_15` y `pct_65_mas`, y 421 vacíos por dividir entre 0), `n_incendios` y `n_incendios_10km` (≈ hectáreas quemadas), `ha_quemadas_10km_anual` (la misma entre 10), `ncse02_listado` (≈ `ab_ncse02_g`, que vale 0 si no está listado), `noches_tropicales_anual` (≈ `pct_free_cooling`), `dias_tmax_mayor_35_anual` (≈ `dias_tmax_mayor_30_anual`), `precipitacion_anual_mm` (≈ `indice_aridez`) |

## 2. Vacíos

| Columna | Vacíos | Qué significa | Qué se hace |
|---|---:|---|---|
| `mag_max_50km` | 518 | No hubo terremotos en 50 km | 0 |
| `dist_nudo_100mw_km` | 90 | Canarias, Ceuta y Melilla no tienen ningún nudo de 100 MW en su sistema eléctrico | Distancia máxima observada y marca `sin_nudo_100mw` |
| `k_ncse02` | 5.504 | La norma sísmica NCSE-02 solo da el coeficiente K de los municipios listados (aceleración ≥ 0,04 g) | 1,0, el valor más bajo de la norma |
| `pct_empresas_industria`, `pct_empresas_tic` | 1.206 | El municipio no tiene ninguna empresa | 0 |
| Renta, crecimiento, paro, población, distancias a nudos, valor tasado, demografía, educación (572), variación de empresas (1.218), banda ancha, `drr_score` (88, Canarias) | 1 a 1.218 | La fuente no publica el dato | Se dejan vacíos con una marca `falta_<columna>` y se imputan dentro del modelo con la mediana del conjunto de entrenamiento, para no filtrar información de validación ni de prueba |

Si varias columnas faltan siempre en los mismos municipios (las 9 de banda ancha, las 2 de renta, las 4 de educación...), se crea una sola marca, con el nombre de la primera. Así quedan 11 marcas en lugar de 29.

## 3. Valores extremos

Los atípicos son valores reales (Madrid, campus de hiperescala, nudos de 400 kV), así que no se borran. Solo se recortan tres casos que no aportan información:

- `dist_rio_principal_km` a 150 km (152 municipios). En Canarias no hay ríos en la fuente y salían distancias de hasta 874 km.
- `crecimiento_poblacion_pct` a los percentiles 1 y 99 (−38,6 % y +41,0 %). Son pueblos muy pequeños donde unos pocos vecinos cambian mucho el porcentaje.
- `var_empresas_5a_pct` a los percentiles 1 y 99 (−100 % y +75 %). Llegaba a +1.050 % en pueblos que pasan de 2 a 23 empresas.

## 4. Logaritmos

Las variables muy sesgadas se sustituyen por `log1p(x)`, con el prefijo `log_`: población, población a 50 km, MW libres (nudo, 25 km y 50 km), terremotos (todos y de magnitud 4 o más), universidades, bomberos, embalses, suelo industrial, amarres de cable, valor tasado y % inundable, y de los datos del enunciado: hectáreas quemadas (municipio y 10 km), espacios protegidos, distancia y número de subestaciones, distancia al IX y % de empresas TIC.

## 5. Variables nuevas

| Variable | Cómo se calcula | Por qué |
|---|---|---|
| `es_insular` | Provincia en Baleares o Canarias | Allí cambian la red eléctrica, los cables y los ríos |
| `pct_free_cooling` | Días con temperatura media < 18 ºC / 365 (media de 30 años; si no está, el último año) | Parte del año en que se puede refrigerar con aire exterior |
| `poblacion_50km` (en log) | Suma de la población de los municipios a menos de 50 km (BallTree con distancia haversine) | Mercado y talento cercano, más allá del propio municipio |
| `valor_tasado_provincial` | 1 si el valor tasado es la media de la provincia y no el del municipio | Indica que el dato es aproximado |
| `var_ftth_pp` | `pct_ftth` − `pct_ftth_anio_anterior` | Ritmo al que llega la fibra al municipio |

## 6. Fuga de la etiqueta

Además de las columnas de CPD operativos que ya excluía la partición, `src/models/split.py` excluye ahora también los **CPD en cartera** (`n_cpd_cartera`, `mw_cpd_cartera` y sus versiones a 50 km): casi siempre están donde ya hay CPD y delatan la etiqueta. La EDA los marcaba como "revisar". Siguen en el fichero porque la regla de saturación usará los MW instalados.

Con los datos del enunciado entra también `n_fac_peeringdb_50km`: las instalaciones de PeeringDB son CPD de colocation, así que también delatan la etiqueta.

Con todo esto quedan **104 variables predictoras**, todas numéricas. En la ejecución del 01/12/2026, la partición de entrenamiento, validación y prueba da 4.985 / 1.599 / 1.551 municipios (51 / 16 / 17 con CPD) y ninguna provincia compartida entre entrenamiento y prueba.

Tests: `tests/test_limpieza.py`.
