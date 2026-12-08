# Tabla de resultados común entre modelos y aplicación

**Rama:** `arnau-tabla-comun` · **Código:** `src/resultados/` · **Pruebas:** `tests/test_resultados.py`

## Qué es y para qué sirve

Es el «idioma común» entre los modelos y la aplicación. Cada modelo escribe sus
resultados en una tabla con columnas fijas y la vista de cliente y el dashboard
solo leen esa tabla. Así se puede cambiar de modelo sin tocar la interfaz.

En inglés, para la presentación: *a shared results table per municipality that
every model writes to and both the web app and the dashboard read from, so we can
swap models without touching the interface.*

```
modelo (hoy: clasificador de viabilidad)
        │  escribe
        ▼
data/gold/resultados_municipio.parquet   ← contrato.validar() lo comprueba
        │  leen
        ├──► dashboard: pestaña «Ranking» (src/dashboard/vistas/ranking.py)
        └──► src/warehouse/export_resultados.py ──► resultados.json ──► web de cliente
                                                        └──► pestaña «Recomendaciones»
```

## Cómo encaja con el contrato de la web (resultados.json)

El exportador de la web (`src/warehouse/export_resultados.py`) acepta esta tabla
como ranking: la valida con `contrato.validar()`, toma `fuente` como nombre del
modelo y copia `nota_<criterio>` en `puntuaciones`, que antes quedaban vacías.
`python -m src.arrancar` la usa por defecto si existe; si no, usa
`ranking_municipios.parquet` del clasificador. Los criterios tienen las mismas
claves en los dos sitios: `energia`, `agua`, `clima`, `conectividad`, `riesgo`
y `coste`.

Para probar el modelo que se elija basta con que escriba esta tabla:

```powershell
.venv\Scripts\python -m src.arrancar --ranking ruta\al\resultados_del_modelo.parquet
```

## Cómo se genera

```powershell
.venv\Scripts\python -m src.resultados.generar
```

Necesita `data/gold/ranking_municipios.parquet` (del clasificador, ver
[07](07_modelo_viabilidad.md)) y `data/gold/dash_municipios.parquet`. Después
de regenerarla, reinicia Streamlit o limpia su caché (menú ⋮ → *Clear cache*):
el dashboard guarda los datos una hora (ver E4 en el [registro de errores](18_registro_errores.md)).

## Columnas (el contrato)

Una fila por municipio (8.135). Definidas en `src/resultados/contrato.py`.

| Columna | Tipo | Qué es |
|---|---|---|
| `ine` | texto | Código INE de 5 cifras (clave, sin repetir) |
| `municipio`, `provincia`, `ccaa` | texto | Nombre y territorio |
| `lat`, `lon` | decimal | Coordenadas del municipio |
| `fuente` | texto | Modelo o método que ha calculado el índice (hoy `clasificador_viabilidad`) |
| `indice` | decimal 0-100 | Índice de viabilidad, más es mejor |
| `puesto` | entero | 1 = mejor; de 1 a N sin repetir y siguiendo el orden del índice |
| `nota_energia`, `nota_clima`, `nota_agua`, `nota_conectividad`, `nota_riesgo`, `nota_coste` | decimal 0-100 | Nota por criterio, más es mejor |
| `fortaleza`, `debilidad` | texto | Criterio con la nota más alta y más baja |
| `datos_faltantes` | entero | Variables sin dato en las notas (se imputan con la mediana) |

`contrato.validar()` rechaza la tabla y lista **todos** los problemas a la vez
si falta una columna, hay valores vacíos, un índice o nota fuera de 0-100,
puestos repetidos o que no siguen el índice, códigos INE mal formados o
coordenadas fuera de España.

## Notas por criterio

No son un modelo: cada nota es la media de los percentiles (0-100) de pocas
variables, orientadas para que más sea mejor. Se lee como «este municipio está
mejor que el X % de los municipios de España en este criterio». La media de
cada nota en España es 50.

| Criterio | Variables (sentido) |
|---|---|
| Energía | MW libres a 50 km (+), distancia al nudo REE (−), distancia a nudo de 100 MW (−), % electricidad sin emisiones (+) |
| Refrigeración y clima | días con media < 18 °C (+), días > 35 °C (−), temperatura media de 30 años (−) |
| Agua | riesgo hídrico Aqueduct (−), estrés hídrico BWS (−), % de meses en sequía SPI-12 (−) |
| Conectividad | distancia al punto neutro IX (−), % hogares con fibra (+), centros de interconexión a 50 km (+), distancia a cable submarino (−) |
| Riesgo natural | aceleración sísmica 475 años (−), % suelo inundable 500 años (−), ha quemadas a 10 km al año (−) |
| Suelo y coste | valor tasado de la vivienda (−), distancia a suelo industrial (−), distancia a autopista (−) |

Ejemplos de la tabla actual:

| Municipio | Puesto | Energía | Clima | Agua | Conectividad | Riesgo | Coste |
|---|---|---|---|---|---|---|---|
| València | 1 | 67 | 17 | 59 | 97 | 18 | 60 |
| Bilbao | 11 | 61 | 53 | 90 | 74 | 34 | 58 |
| Madrid | 23 | 61 | 34 | 12 | 77 | 69 | 58 |
| Barcelona | 34 | 45 | 37 | 79 | 97 | 54 | 53 |

## Cómo conectar otro modelo

1. Escribe una función como `desde_clasificador()` en `src/resultados/generar.py`
   que devuelva las columnas del contrato. Las notas por criterio se reutilizan
   con `criterios.calcular(municipios)`.
2. Pon en `fuente` el nombre del modelo.
3. Guarda con `contrato.guardar(tabla)`. Si algo no cuadra, el mensaje dice qué.

La vista de cliente y el dashboard no cambian.

## Limitaciones conocidas

- Dentro de cada criterio todas las variables pesan igual. Por ejemplo, Madrid
  pierde conectividad por estar lejos de un cable submarino, aunque es el mayor
  nodo de intercambio de España.
- El riesgo hídrico de Aqueduct es de referencia a largo plazo, no recoge la
  sequía reciente: Barcelona saca 79 en agua.
- El índice de hoy es el del clasificador y empata a 100 en los primeros
  puestos; el orden entre ellos sale de la puntuación fina del propio modelo.
