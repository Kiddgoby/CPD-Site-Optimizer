# Coste operativo como horquilla

**Rama:** `arnau-coste-operativo` · **Código:** `src/models/costes.py`, supuestos en
`src/models/supuestos.py` · **Pruebas:** `tests/test_costes.py`

## Por qué una horquilla y no una cifra

El simulador no da un coste exacto: da un **mínimo y un máximo**. Si el CPD acaba
costando 1.000 € más que una cifra cerrada, la recomendación queda en mal lugar.
Con una horquilla, el coste real debería quedar dentro. Al máximo de cada partida
se le suma un **margen de seguridad** (`MARGEN_MAXIMO`, ahora 10 %; el grupo
decide si 5 % o 10 %).

## Partidas (€/año)

| Partida | Cálculo | Mínimo | Máximo |
|---|---|---|---|
| Electricidad | energía anual × (precio de mercado + peajes y cargos) | año más barato | año más caro + margen |
| Agua | m³ al año × precio del agua de la comunidad | precio bajo | precio alto + margen |
| Personal | plantilla × coste por persona × índice salarial de la comunidad | ratio y coste bajos | ratio y coste altos + margen |
| Mantenimiento | % anual de la inversión en obra (sin suelo) | 2 % | 4 % + margen |

- **Precio de la electricidad:** se toman como candidatos el precio que usa el
  simulador (previsión de 12 meses de la comunidad o histórico) y el precio
  medio de cada uno de los últimos años completos de REE. El mínimo es el más
  bajo y el máximo el más alto. A los dos se les suman 27,68 €/MWh de peajes,
  cargos e impuestos sin IVA que paga una empresa de este tamaño (Eurostat
  `nrg_pc_205`, banda de 70-150 GWh/año, 2024-S2 a 2026-S1, frente al spot de
  REE). La banda p10-p90 mensual de la previsión **no** se usa: sumada mes a
  mes daba de 2 a 65 M€ para 20 MW, una horquilla inútil.
- **Plantilla:** personas por MW IT con un mínimo por turnos 24×7 (un puesto
  24×7 son unas 5 personas). Hiperescala 0,15-0,30 por MW; el resto 0,30-1,20.

## Supuestos y fuentes

| Supuesto | Valor | Fuente |
|---|---|---|
| Agua, €/m³ por comunidad | mín. y máx. de 2022 y 2024 (p. ej. Madrid 1,74-1,80; Cataluña 2,72-2,98) | [P] INE, Estadística sobre el suministro y saneamiento del agua ([2024](https://www.ine.es/dyngs/Prensa/es/ESSA2024.htm), [2022](https://www.ine.es/dyngs/Prensa/es/ESSA2022.htm)). Es el coste medio de todos los usuarios: no hay tarifa industrial oficial |
| Personas por MW IT | 0,15-0,30 hiperescala; 0,30-1,20 resto | [S] Hamm Institute 2025; USC citado por [Chmura 2025](https://www.chmura.com/blog/the-real-bottleneck-for-data-centers-isnt-power-its-people); Verdant/techUK 2026 |
| Mínimo de plantilla | edge 5, empresa y colocation 10, hiperescala 15 | [D] 8.760 h ÷ ~1.800 h por persona ≈ 5 por puesto 24×7; puestos por tipo [C] |
| Coste por persona | 39.000-72.000 €/año | [D] INE [EAES 2024](https://www.ine.es/dyngs/Prensa/es/EAES2024.htm) (técnicos 34.917 €, técnicos científicos 45.514 €) × 1,3065 de cotizaciones de 2026 |
| Índice salarial | 0,85 (Extremadura) a 1,19 (País Vasco) | [D] INE EAES 2024, ganancia media por comunidad ÷ 29.540 € |
| Mantenimiento | 2-4 % de la obra al año | [S] regla práctica, coherente con Barroso y Hölzle (2009): 240-960 $/kW·año de opex sin electricidad |
| Peajes y cargos de empresa | +27,68 €/MWh | [D] [Eurostat nrg_pc_205](https://ec.europa.eu/eurostat/databrowser/view/nrg_pc_205/default/table) menos spot de REE |
| Margen de seguridad | 10 % sobre el máximo | [C] decisión del grupo |

[P] oficial · [S] secundaria · [D] cálculo propio con fuente · [C] convención del proyecto.

## Ejemplo (Madrid, 75 % de carga, PUE 1,3, aire)

| Proyecto | Electricidad | Personal | Mantenimiento | Total |
|---|---|---|---|---|
| Edge 1 MW | 0,85-1,11 M€ | 0,23-0,46 M€ | 0,24-0,53 M€ | 1,3-2,1 M€ |
| Colocation 20 MW | 17,0-22,1 M€ | 0,45-2,21 M€ | 3,4-7,5 M€ | 20,9-31,9 M€ |
| Hiperescala 200 MW | 170-221 M€ | 1,4-5,5 M€ | 28-62 M€ | 200-289 M€ |

La electricidad es casi todo el coste: por eso la previsión de precio es la
parte que más mueve el resultado.

## Límites

- El agua usa el coste medio de todos los usuarios, no una tarifa industrial.
- No incluye seguros, licencias de software, telecomunicaciones ni impuestos
  locales (IBI, IAE).
- La inversión en obra (`CAPEX_MW` en `escenarios.py`) es un supuesto de la
  beta sin fuente; Turner & Townsend 2025 da 10,0 US$/W para Madrid.
