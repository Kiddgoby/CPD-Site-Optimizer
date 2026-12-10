# Riesgo regulatorio

**Rama:** `arnau-riesgo-regulatorio` · **Código:** `src/models/regulacion.py`, criterio
`regulacion` en `src/models/escenarios.py` (`REGLAS`), vía rápida de `data/reference/regulacion_ccaa.csv` (criterio A de la rúbrica),
`SEQUIA_CCAA` y `RD_CPD` en `src/models/supuestos.py` · **Pruebas:** `tests/test_regulacion.py`

## Criterio «Regulación» del índice experto

Séptimo criterio del simulador, con la misma regla que los demás: percentil nacional
de cada indicador y media de los indicadores con el mismo peso [C].

| Indicador | Mejor si | Origen | Base legal o fuente |
|---|---|---|---|
| `n_espacios_protegidos_10km` | menor | Gold (`dash_municipios`) | Ley 42/2007 de patrimonio natural; Ley 21/2013 de evaluación ambiental |
| `nudo_cercano_en_concurso` | No | Gold (REE) | Nudos saturados que van a concurso de capacidad: art. 20 quater del RD 1183/2020 |
| `via_rapida` | Sí | por comunidad, criterio A de `regulacion_ccaa.csv` | Instrumentos autonómicos ya usados para CPD (tabla de abajo) |
| `restriccion_sequia` | No | por comunidad, `SEQUIA_CCAA` [P] | Cataluña: emergencia por sequía de 2024 y DL 4/2024 |

La vía rápida sigue el criterio A de la rúbrica regulatoria
(`docs/viabilidad/rubrica_regulacion.md`): un instrumento autonómico de aceleración que una
publicación oficial ya ha aplicado a un CPD. Sale de la columna `criterio_a_instrumento_aplicado`
de `data/reference/regulacion_ccaa.csv` (`regulacion.via_rapida_ccaa`), el mismo dato que la
puntuación regulatoria de la fórmula, así que no pueden contradecirse.

| Comunidad | Vía rápida |
|---|---|
| Andalucía | Interés estratégico (DL 4/2019): CPD de la extensión del PTA de Málaga |
| Aragón | Interés autonómico / PIGA (DL 1/2008): campus de centros de datos |
| Cantabria | Proyecto Empresarial Estratégico (Ley 2/2025): campus Altamira |
| Comunidad de Madrid | Aceleradora de Inversiones (Decreto 15/2023): proyectos de CPD |
| Comunidad Foral de Navarra | Inversión de interés foral (LF 15/2009): CPD del propio Gobierno |
| Extremadura | PREMIA (Ley 5/2022): Data Riocaya |
| Galicia | Proyecto Industrial Estratégico (DL 1/2015): CPD de Curtis |

Castilla-La Mancha ya no cuenta: declaró de interés regional el campus de Meta como Proyecto
de Singular Interés, pero esa declaración no da tramitación preferente. Las demás comunidades
**no tienen datos verificados** y cuentan como «sin vía rápida»,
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
