# 03 · Análisis exploratorio y correlaciones (fase 3)

Análisis de `vw_features_municipio` (8.135 municipios × 66 columnas) sobre el warehouse DuckDB.
Lo genera `notebooks/01_eda_fase3.py` (solo lectura). Tablas y figuras en `docs/img/eda/`.

Reproducir desde la raíz del proyecto:

```bash
python notebooks/01_eda_fase3.py
```

## Resumen

- La etiqueta `tiene_cpd_operativo` es **muy desbalanceada**: 84 municipios positivos (1,03 %) frente a 8.051.
- **Confirmada la fuga** de `n_cpd_operativos` (correlación de Spearman 1,000 con la etiqueta). `src/models/split.py` excluye siete columnas (`FUGA`): cinco se confirman por correlación, `n_hiperescala_50km` se excluye por precaución y `n_fac_peeringdb_50km` (añadida el 30/11 con el warehouse ampliado) porque cuenta CPD de colocation.
- Ninguna variable aislada explica bien la viabilidad: la mayor correlación sin fugas es 0,16 en valor absoluto. Las señales son de **tamaño urbano y cercanía a infraestructura**, no de energía disponible.
- Hay **cinco pares de variables casi redundantes** (|ρ| > 0,9) y cuatro columnas constantes.
- Las variables de población y paro tienen asimetría muy alta: conviene una transformación logarítmica.

## 1. Calidad de los datos

| Comprobación | Resultado |
|---|---|
| Duplicados por código INE | 0 |
| Duplicados de fila completa | 0 |
| Variables con faltantes | 15 de 55 numéricas |
| Columnas constantes | 4: `regulacion_provisional`, `anio_poblacion`, `anio_renta`, `periodo_paro` |

Faltantes principales (`docs/img/eda/01_faltantes.png`):

| Variable | % faltante | Nota |
|---|---|---|
| `renta_mediana_uc` | 17,5 % | El mayor hueco. Imputar solo con datos de entrenamiento. |
| `mag_max_50km` | 6,4 % | Puede significar «sin sismos en 50 km», no dato perdido. Revisar antes de imputar. |
| `dist_nudo_100mw_km` | 1,1 % | Bajo. |
| `renta_neta_*`, `anio_renta` | 1,0 % | Mismos municipios. |
| Resto | < 0,3 % | Imputación simple. |

Atípicos y asimetría (regla del IQR):

- `poblacion`, `poblacion_2015` y `parados_medios_12m` tienen asimetría entre 35 y 48 y cerca de un 14 % de atípicos. Los valores altos corresponden a ciudades grandes; por ejemplo, Madrid tiene 133.333 parados medios, que parece coherente con su tamaño. Conviene usar transformación logarítmica o métodos basados en rangos.
- `mag_max_50km` no tiene atípicos según IQR: su distribución es discreta.

Calidad frente a fuentes: la tasa de paro es aproximada (parados entre población total), como ya documenta el [informe de origen](01_origen_datos.md).

## 2. Etiqueta: reparto territorial

| CCAA | Municipios con CPD | Municipios | % |
|---|---|---|---|
| Comunidad de Madrid | 12 | 179 | 6,7 % |
| Cataluña | 10 | 947 | 1,1 % |
| Andalucía | 10 | 785 | 1,3 % |
| Comunitat Valenciana | 8 | 542 | 1,5 % |
| País Vasco | 7 | 252 | 2,8 % |
| Castilla y León | 3 | 2.251 | 0,1 % |

(`docs/img/eda/02_cpd_por_ccaa.png`, tabla completa en `cpd_por_ccaa.csv`.)

Con 1 positivo por cada 96 negativos, la **precisión (accuracy) no sirve**: un modelo que responda siempre «no» acierta el 99 %. Hay que medir con PR-AUC y con la precisión y cobertura en el top-k de municipios puntuados.

## 3. Fugas y columnas de riesgo

Correlación de Spearman de cada columna con la etiqueta, en las columnas excluidas por `split.py`:

| Columna | Spearman | Decisión |
|---|---|---|
| `n_cpd_operativos` | **1,000** | Fuga total: cuenta los propios CPD operativos. Excluida. |
| `mw_cpd_operativos` | 0,544 | Fuga. Excluida. |
| `n_cpd_operativos_50km` | 0,121 | Incluye el propio municipio. Excluida. |
| `mw_cpd_operativos_50km` | 0,076 | Fuga. Excluida. |
| `dist_cpd_operativo_km` | −0,172 | Fuga. Excluida. |
| `n_hiperescala_50km` | 0,052 | No se ve fuga en la correlación. Se excluye por precaución; revisar su definición. |

Columnas que **no** están excluidas y deben vigilarse:

| Columna | Spearman | Riesgo |
|---|---|---|
| `n_cpd_cartera` | 0,301 | Cartera de CPD planificados. No es la etiqueta operativa, pero puede ser un proxy. |
| `mw_cpd_cartera` | 0,286 | Mismo riesgo. |
| `n_cpd_cartera_50km`, `mw_cpd_cartera_50km` | 0,067 y 0,061 | Riesgo bajo. |

**Propuesto para la fase 4:** entrenar con y sin las columnas de cartera (ablación) y decidir según el resultado y el sentido físico. Un proyecto en cartera no es un CPD operativo, pero indica que el sitio ya fue elegido.

## 4. Correlación con la viabilidad (sin fugas)

Top 10 por |Spearman| (`docs/img/eda/03_correlacion_etiqueta.png`):

| Variable | Spearman | Lectura |
|---|---|---|
| `poblacion_2015` | 0,159 | Más población, más probabilidad. |
| `poblacion` | 0,159 | Igual. |
| `parados_medios_12m` | 0,157 | Municipios grandes. Refleja tamaño, no paro. |
| `dist_universidades_km` | −0,143 | Cerca de universidades. |
| `n_industrial_10km` | 0,135 | Más suelo industrial cerca. |
| `dist_bomberos_km` | −0,131 | Cerca de servicios de emergencia. |
| `dist_nudo_ree_km` | −0,127 | Cerca de un nudo de la red eléctrica. |
| `dist_aeropuerto_km` | −0,127 | Cerca de un aeropuerto. |
| `n_universidades_30km` | 0,123 | Más universidades cerca. |
| `dist_autopista_km` | −0,121 | Cerca de una autopista. |

**Interpretación:**

- Todas las correlaciones individuales son débiles (|ρ| < 0,16). La viabilidad no se explica por una sola variable: el modelo tendrá que combinarlas.
- **La energía disponible no aparece como señal.** `mw_libres_max_25km` (0,056), `mw_libres_max_50km` (0,038) y `mw_libres_nudo_cercano` (−0,013) son casi nulas. Esto contradice la intuición de que la capacidad de red decide el emplazamiento.
- Una explicación posible, no comprobada: la etiqueta marca **dónde hay CPD hoy**, que sigue a la demanda y a la conectividad, no dónde existe capacidad libre. El modelo aprenderá a parecerse a los sitios actuales. Es una limitación a documentar en la memoria.
- Correlación no implica causalidad (lo advierte la clase de correlación del máster, 2026-10-09).

Medianas en municipios con y sin CPD (`medianas_por_etiqueta.csv`, `05_boxplots_por_etiqueta.png`):

| Variable | Sin CPD | Con CPD |
|---|---|---|
| Población | 511 | 74.822 |
| Distancia a universidades (km) | 26,3 | 3,6 |
| Suelo industrial a 10 km (nº) | 6 | 86,5 |
| Distancia a bomberos (km) | 11,9 | 2,8 |
| Distancia a nudo REE (km) | 16,8 | 4,4 |
| Distancia a aeropuerto (km) | 48,9 | 12,0 |
| Renta neta del hogar (€) | 33.154 | 41.512 |

## 5. Multicolinealidad

Pares con |Spearman| > 0,9 (`pares_multicolineales.csv`, `04_matriz_correlacion_top20.png`):

| Par | Spearman |
|---|---|
| `poblacion` · `poblacion_2015` | 0,997 |
| `pct_inundable_t100` · `pct_inundable_t500` | 0,980 |
| `poblacion` · `parados_medios_12m` | 0,967 |
| `poblacion_2015` · `parados_medios_12m` | 0,965 |
| `renta_neta_persona` · `renta_mediana_uc` | 0,915 |

**Propuesto:** conservar una variable por grupo (`poblacion`, `pct_inundable_t500`, `renta_neta_persona`) y eliminar las demás del modelo base. Esto reduce la redundancia sin perder información relevante. Los modelos lineales son los más sensibles a estos pares.

## 6. Decisiones para la fase 4 (propuesto)

1. **Métrica principal:** PR-AUC. Accuracy descartada por el desbalance.
2. **Excluir:** las seis columnas de `FUGA` en `split.py`, las constantes y los identificadores. Revisar la definición de `n_hiperescala_50km`.
3. **Transformar:** `log1p` para `poblacion`, `poblacion_2015`, `parados_medios_12m`, `valor_tasado_eur_m2`.
4. **Redundancia:** eliminar `poblacion_2015`, `pct_inundable_t100` y `renta_mediana_uc` (o `renta_neta_persona`) del modelo base.
5. **Imputación:** calcular medianas **solo sobre el bloque de entrenamiento** y aplicarlas a validación y prueba, para no filtrar información.
6. **Ablación:** con y sin `n_cpd_cartera*`, `mw_cpd_cartera*`.
7. **Validación:** usar la partición de `cargar_particion()`. El bloque de prueba no se mira hasta el final.

## 7. Limitaciones del análisis

- Análisis univariado: no captura interacciones entre variables.
- La etiqueta mide la presencia de CPD actuales, no su viabilidad teórica. Los positivos son pocos (84) y muy concentrados en áreas urbanas.
- Las variables de regulación son provisionales en todas las CCAA (`regulacion_provisional` es constante).
- Los faltantes de `mag_max_50km` podrían ser ceros de «sin sismos». Hay que confirmarlo con la definición de la [ETL de sismicidad](../src/etl/sismicidad.py).
