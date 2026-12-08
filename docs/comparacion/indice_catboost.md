# Comparación del índice experto con CatBoost

Se evaluó si incorporar CatBoost al índice de seis criterios de la
aplicación permite recuperar más municipios con su primer CPD en
construcción o planificado. La instantánea contiene 8.051 municipios sin
CPD operativo y 31 de ellos tienen un proyecto en cartera.

## Protocolo

- Los cuatro métodos principales comparten los municipios y el filtro
  territorial de la aplicación en cada escenario. Se usa PUE 1,3 y
  capacidad histórica de un nudo a ≤ 50 km. Los escenarios no exigen un
  mínimo de generación sin emisiones.
- El índice experto usa los seis criterios de la aplicación. La mezcla
  promedia su percentil y el percentil de CatBoost dentro del conjunto
  elegible. También se ensayó una mezcla con un 25 % de peso para CatBoost.
- CatBoost usa 107 variables, incluidas las tres de movilidad, 400
  iteraciones y profundidad 4, sin ponderación de clases. Se aplicaron los
  cinco pliegues agrupados por provincia del proyecto. Cada municipio se
  puntúa con un modelo que no ha visto su provincia. La presencia de un
  CPD operativo es la etiqueta de ajuste; se excluyen las variables que
  revelan la existencia de CPD operativos o en cartera.
- Un acierto es un municipio con un proyecto en cartera entre los primeros
  50 puestos. Se publica también la PR-AUC de toda la lista elegible.

## Aciertos entre los 50 primeros

| Escenario | Municipios elegibles | Con proyecto en cartera | Índice experto | Mezcla 50/50 | CatBoost | Población |
|---|---:|---:|---:|---:|---:|---:|
| 20 MW IT, equilibrado | 5.330 | 23 | 0 | 4 | 3 | 4 |
| 50 MW IT, equilibrado | 4.955 | 22 | 0 | 4 | 3 | 4 |
| 20 MW IT, prioridad hídrica | 5.330 | 23 | 0 | 4 | 3 | 4 |

En el escenario equilibrado de 20 MW, la mezcla situó a Mérida en el puesto
6, Cáceres en el 17, Soria en el 22 y Villaescusa en el 45. La mezcla con
un 25 % de CatBoost obtuvo 3, 3 y 2 aciertos, respectivamente.

## PR-AUC de la lista elegible

| Escenario | Índice experto | Mezcla 50/50 | CatBoost | Población |
|---|---:|---:|---:|---:|
| 20 MW IT, equilibrado | 0,00479 | 0,03239 | 0,03305 | 0,03802 |
| 50 MW IT, equilibrado | 0,00491 | 0,03374 | 0,03702 | 0,04268 |
| 20 MW IT, prioridad hídrica | 0,00576 | 0,03319 | 0,03305 | 0,03802 |

Incorporar CatBoost subió de 0 a 4 aciertos frente al índice experto en
los tres escenarios. Ordenar por población obtuvo los mismos aciertos
en el top 50 y la mayor PR-AUC en los tres casos. El ejercicio es
retrospectivo y los escenarios comparten municipios y proyectos. Las
coincidencias con la cartera describen el orden de priorización; la
capacidad de ejecutar proyectos concretos requiere validación adicional.

## Reproducir

Desde la raíz, instala `requirements-catboost.txt` y prepara los Parquet
del dashboard, `features_modelo.parquet` y
[la movilidad Gold](../10_catboost_movilidad.md#7-archivos-ejecución-y-evidencia).

```powershell
python -m src.models.comparar_indice --salida data/gold/comparacion_indice_catboost.json
```

Para usar la movilidad de otra copia del proyecto, pasa su fichero con
`--movilidad ruta/al/features_movilidad.parquet`. El JSON incluye las
métricas por escenario, los municipios acertados y las huellas de
las entradas. Ejecución verificada con Python 3.12.10 y CatBoost 1.2.10.

| Entrada | SHA-256 |
|---|---|
| `dash_municipios.parquet` | `fc62cb6c2e7346af07093fe4666c850ebb10a421e0a000fb5363cabe3f9abcfe` |
| `features_modelo.parquet` | `906e892d2e76b97acef1c4b29da29cf8b636307c58b54cd32d9e0318c70b9f3d` |
| `features_movilidad.parquet` | `8a558e6fbf310d2a1aeb8d02fe65df8e50c119c6ba41b61dde9bb0420aad95e1` |
