# Impacto local

**Rama:** `arnau-impacto-local` · **Código:** `src/models/impacto_local.py`, litros por
habitante en `src/models/supuestos.py` (`AGUA_L_HAB_DIA`) · **Pruebas:** `tests/test_impacto_local.py`

## Qué calcula

Compara lo que consumiría el CPD simulado con lo que ya se consume en la zona:

| Recurso | Consumo de referencia | Fuente |
|---|---|---|
| Electricidad, comunidad | Demanda eléctrica del último año en Gold (`dash_ccaa_energia`, grupo `demanda`) | REE [P] |
| Electricidad, municipio | Demanda de la comunidad × población del municipio ÷ población de la comunidad | derivado [D] |
| Agua, municipio | Población × litros por habitante y día de su comunidad × 365 | INE, ESSA 2024, hogares [P] |

El resultado es un porcentaje del consumo local y un nivel:

| Nivel | % del consumo local |
|---|---|
| bajo | menos del 1 % |
| moderado | del 1 % al 10 % |
| alto | del 10 % al 50 % |
| muy alto | 50 % o más |

Los umbrales son una **convención del proyecto [C]**, no una norma. Sirven para comparar
municipios, no para decidir si un proyecto se puede hacer.

## Datos en el contrato

`export_resultados.py` publica en la raíz de `resultados.json` el bloque `comunidades`:
`{ccaa: {demanda_gwh, anio, poblacion}}` (población = suma de sus municipios). La
simulación (`escenarios.simular`) añade `impacto_local` a cada municipio.

## Limitaciones

- La demanda del municipio se reparte por población: un polígono industrial consume
  mucho más de lo que dice su padrón, y un pueblo dormitorio, menos.
- El agua de referencia es solo la de los **hogares**; no incluye industria ni riego.
  Por eso los porcentajes de agua son conservadores (más altos de lo real).
- En municipios pequeños el porcentaje pasa fácilmente del 100 %: el CPD consumiría
  más que todo el pueblo. Es un dato real, no un error, y la red que lo alimenta es la
  de transporte, no la del municipio.
- Ceuta y Melilla tienen el mismo dato de litros porque el INE los publica juntos.
