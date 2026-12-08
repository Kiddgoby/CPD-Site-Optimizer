# Riesgo regulatorio

**Rama:** `arnau-riesgo-regulatorio` · **Código:** `src/models/regulacion.py`, criterio
`regulacion` en `src/models/escenarios.py` (`REGLAS`), supuestos `VIA_RAPIDA_CCAA`,
`SEQUIA_CCAA` y `RD_CPD` en `src/models/supuestos.py` · **Pruebas:** `tests/test_regulacion.py`

## Criterio «Regulación» del índice experto

Séptimo criterio del simulador, con la misma regla que los demás: percentil nacional
de cada indicador y media de los indicadores con el mismo peso [C].

| Indicador | Mejor si | Origen | Base legal o fuente |
|---|---|---|---|
| `n_espacios_protegidos_10km` | menor | Gold (`dash_municipios`) | Ley 42/2007 de patrimonio natural; Ley 21/2013 de evaluación ambiental |
| `nudo_cercano_en_concurso` | No | Gold (REE) | Nudos saturados que van a concurso de capacidad: art. 20 quater del RD 1183/2020 |
| `via_rapida` | Sí | por comunidad, `VIA_RAPIDA_CCAA` [P] | Instrumentos autonómicos ya usados para CPD (tabla de abajo) |
| `restriccion_sequia` | No | por comunidad, `SEQUIA_CCAA` [P] | Cataluña: emergencia por sequía de 2024 y DL 4/2024 |

| Comunidad | Vía rápida |
|---|---|
| Aragón | PIGA (Plan o Proyecto de Interés General de Aragón), usado por AWS |
| Comunidad de Madrid | Aceleradora de Inversiones (proyectos de especial interés) |
| Castilla-La Mancha | Declaración de Interés Regional y PSI (caso de Meta en Talavera) |
| Extremadura | PREMIA (Ley 5/2022) |
| Cantabria | Proyecto Empresarial Estratégico con PSIR (Campus de Datos Altamira) |

Las demás comunidades **no tienen datos verificados**. Cuentan como «sin vía rápida»,
lo que no significa que tramitar sea más difícil, solo que no consta un instrumento.

El criterio solo está en el simulador. **La tabla común de resultados
(`src/resultados/contrato.py`) no cambia**: si un modelo la usa, `regulacion` queda sin
nota en esa tabla y el simulador la calcula con sus propios percentiles.

## Avisos del RD 1032/2026

Real Decreto de centros de proceso de datos (BOE 21-11-2026). La simulación devuelve
`avisos_regulatorios`, que la web y Streamlit muestran como **avisos, no como filtros**:

| Si el proyecto supera | Aviso |
|---|---|
| 500 kW | Informar al MITECO de la eficiencia |
| 1 MW | Declarar si sigue el Código de Conducta europeo |
| 10 MW | Requisitos de acceso a la red; además, aviso si el PUE > 1,25, el WUE > 0,1 L/kWh o la generación renovable pedida < 80 % (con casación horaria) |

La potencia que se compara es la eléctrica total (IT × PUE), salvo el umbral de 10 MW,
que salta con la IT o con la total. El texto del BOE no se ha leído artículo por
artículo. Por eso no se excluye ningún municipio hasta confirmar el ámbito.

## Limitaciones

- La vía rápida y la sequía son de comunidad entera: no distinguen municipios.
- La sequía de Cataluña es de 2024; si se levanta del todo, hay que quitarla de
  `SEQUIA_CCAA`.
- Espacios protegidos: el número no mide la superficie ni el tipo de protección.
