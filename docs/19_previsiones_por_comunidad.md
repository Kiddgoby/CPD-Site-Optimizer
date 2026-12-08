# Previsiones por comunidad para el simulador

**Rama:** `arnau-simulador-ccaa` · **Código:** `src/previsiones/` · **Pruebas:** `tests/test_previsiones.py`

## Qué resuelve

El simulador calcula el coste eléctrico y las emisiones de cada municipio. Antes
usaba una sola previsión de precio para toda España y el histórico de Gold para
el CO2, porque nadie escribía las previsiones en el formato que espera. Ahora
hay un formato común **por comunidad autónoma** y un conversor que lo rellena a
partir de cualquier previsión nacional. No contiene ningún modelo: solo lee la
salida del modelo que el grupo elija tras la prueba común.

## Formato común (`src/previsiones/contrato.py`)

Un fichero por serie en `data/gold/`:

| Fichero | Unidad |
|---|---|
| `prevision_precio_electricidad.parquet` | €/MWh |
| `prevision_factor_emision.parquet` | kg CO2/MWh |

| Columna | Qué es |
|---|---|
| `ambito` | Comunidad autónoma con el nombre exacto de `dash_municipios.ccaa`, o `España` |
| `mes` | Primer día del mes |
| `valor` | Previsión central (p50) |
| `p10`, `p90` | Banda baja y alta (opcionales). El coste operativo las usa para dar una horquilla |
| `origen` | Modelo o método, se enseña en la web junto al dato |

`contrato.validar()` rechaza la tabla y lista todos los problemas: ámbitos que
no son comunidades, meses repetidos, menos de doce meses seguidos, valores
negativos o una banda que no cumple p10 ≤ valor ≤ p90.

## Cómo elige el simulador

Para cada municipio, en este orden:

1. Previsión de **su comunidad** (12 primeros meses, media ponderada por horas).
2. Previsión de **España**.
3. **Histórico**: precio spot de REE de los últimos 12 meses completos, o factor
   de la comunidad en Gold.

La web y Streamlit muestran de dónde sale cada dato y el periodo.

## Cómo se reparte una previsión nacional

`python -m src.previsiones.por_comunidad` lee `data/gold/prevision_series.parquet`
(o la que se le pase con `--entrada`) y escribe los dos ficheros:

- **Precio:** el mercado mayorista es único (MIBEL). En Baleares, Canarias,
  Ceuta y Melilla el consumidor paga el mismo precio gracias a la compensación
  extrapeninsular. Cada comunidad recibe la previsión nacional.
- **CO2:** la previsión nacional × (factor de la comunidad ÷ factor nacional
  ponderado por la generación de cada comunidad, último año en Gold). Con 2025
  el factor nacional ponderado es 108,4 kg/MWh, igual que la media real de F3.
  Ejemplo (diciembre 2026 a noviembre 2027): Castilla y León 22, Madrid 185 y
  Baleares 410 kg CO2/MWh.

## Para conectar el modelo elegido

Si el modelo escribe una tabla con `fecha`, `valor`, `p10`, `p90` y,
opcionalmente, `serie` y `tipo` («prevision» para los meses futuros):

```powershell
.venv\Scripts\python -m src.arrancar --previsiones ruta\a\previsiones.parquet
```

Si sus series se llaman distinto, se indican con `--serie-precio` y
`--serie-co2` en `python -m src.previsiones.por_comunidad`. Si el modelo ya
predice por comunidad, basta con escribir los dos ficheros en el formato común
con `contrato.guardar()`.
