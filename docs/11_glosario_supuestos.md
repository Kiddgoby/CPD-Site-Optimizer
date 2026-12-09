# Glosario de términos y supuestos

**Rama:** `arnau-textos-claros` · **Textos de la web:** `src/web_cliente/js/textos.js` ·
**Valores:** `src/models/supuestos.py` y `src/models/escenarios.py`

La web pone primero el nombre en lenguaje llano y, entre paréntesis, el término
técnico. Este documento recoge qué es cada cosa y cada supuesto del simulador.
Si cambia un valor, hay que cambiarlo en los tres sitios.

Fiabilidad: **[P]** fuente oficial o primaria · **[S]** fuente secundaria ·
**[D]** calculado a partir de fuentes · **[C]** convención del proyecto, sin fuente.

## Términos del formulario

| En la web | Término técnico | Qué es |
|---|---|---|
| Potencia de los equipos informáticos | potencia IT (MW) | Electricidad que usan a la vez los servidores, sin refrigeración. 1 MW = 1.000 kW |
| Electricidad extra del edificio | PUE | Electricidad total del edificio ÷ electricidad de los servidores. 1,3 = un 30 % extra |
| Uso medio de los servidores | carga IT media anual (%) | Parte de la potencia máxima que se usa de media en el año |
| Electricidad limpia mínima | generación sin emisiones (%) | Filtro: descarta comunidades donde la electricidad sin CO₂ no llega a ese % |
| Cómo se enfrían los servidores | refrigeración | Aire exterior (0,2 L/kWh), evaporativa (1,8 L/kWh) o líquida (0,1 L/kWh) |
| Fiabilidad del centro | nivel Tier (I a IV) | Tiempo máximo parado al año y equipos de reserva |
| Armarios de servidores | racks | Armarios donde se montan los servidores |
| Tiempo de respuesta máximo | latencia (ms) | Ida y vuelta hasta el punto de intercambio de internet (IX) |

## Supuestos de coste, inversión y retorno

| Supuesto | Qué es | Incluye | No incluye | Valor | Fuente | Fiab. |
|---|---|---|---|---|---|---|
| Obra (construcción) | Coste de construir por MW de servidores | Edificio, instalación eléctrica y refrigeración | Servidores, suelo | Edge 12, empresa 10, colocation 8,5, hiperescala 7 M€/MW | Colocation calibrado con Turner & Townsend 2025 (10,0 US$/W en Madrid ≈ 8,5 M€/MW) [D]; los demás escalan por tamaño [C]; referencia: ~10 $/W en Madrid (Turner & Townsend 2025) | [C] |
| Suelo | Terreno que hay que comprar | Compra: superficie construida (o 1.500 m² por MW) × precio del suelo industrial = 10 % del valor tasado de la vivienda | Alquiler del terreno (no se contempla), urbanización | Según municipio | Valor tasado de la vivienda (MIVAU; media provincial en municipios de menos de 25.000 habitantes); proporción industrial/vivienda de 10 municipios de Madrid (El Debate, 18-06-2026) | [D] |
| Nivel Tier | Multiplica la obra | Equipos de reserva | Efecto en el PUE o en la plantilla | ×0,50 / ×0,54 / ×1,00 / ×1,09 | Uptime vía 365 Data Centers | [D] |
| Electricidad | Factura anual | Toda la del centro a precio de mercado + peajes y cargos de empresa (27,68 €/MWh) | La que dan las placas o molinos propios (se resta) | Según precio | REE (mercado) y Eurostat nrg_pc_205 (diferencia empresa) | [P]/[D] |
| Agua | Agua de la refrigeración | Precio medio del agua de la comunidad | Tarifa industrial (no hay oficial) | Según comunidad | INE ESSA 2022 y 2024 | [P] |
| Personal | Sueldos de la plantilla | Técnicos, seguridad y mantenimiento, 24 h; sueldos de la comunidad + cotizaciones | Servicios externos | 39.000 a 72.000 € por persona y año | INE EAES 2024 | [P]/[C] |
| Mantenimiento | Reparaciones y revisiones al año | 2-4 % de la obra: edificio, electricidad y refrigeración | Personal, servidores, suelo | 2-4 % al año | Regla del sector | [C] |
| Margen de seguridad | Extra sobre el máximo de cada gasto | Todas las partidas | — | 10 % | Decisión del grupo | [C] |
| Alquiler cobrado a los clientes | **Ingreso**: lo que pagan los clientes por kW al mes | Espacio, refrigeración y conexión | La electricidad de los servidores (se cobra aparte) | Colocation 110-160 €/kW·mes; edge 300-500 | Voltarione 2026 (Madrid), CBRE 2026 (Europa) | [S] baja |
| Potencia alquilada | Parte de la potencia de los servidores que se alquila (ocupación) | — | No son personas ni metros | 70-95 % | Sin fuente | [C] |
| Electricidad cobrada aparte | Los clientes pagan la electricidad de sus servidores | Electricidad de los servidores | — | Caso malo: solo la parte IT; caso bueno: toda | Práctica del sector | [C] |
| Vida útil | Años que funciona la instalación | — | — | 10-15 años | Barroso y Hölzle 2009 | [P] |
| Tasa de descuento | Cuánto menos vale el dinero futuro | — | — | 6-10 % | CNMC 2026-2031 y Damodaran 2026 | [D] |

## Supuestos de impacto y diseño

| Supuesto | Valor | Fuente | Fiab. |
|---|---|---|---|
| Agua de las casas por persona y día | 79 a 186 L según comunidad (España 128) | INE ESSA 2024 | [P] |
| Demanda eléctrica del municipio | Demanda de la comunidad repartida por habitantes | REE + padrón | [D] |
| Placas solares | 1.171 a 1.723 kWh por kWp al año (ciudad más cercana de 12) | PVGIS v5.3 | [P] |
| Molinos de viento | 20-22 % de su potencia máxima de media | REE y AEE 2024-2025 | [D] |
| Velocidad en la fibra y rodeo del cable | 200 km por ms; rodeo de 1,2 a 2 veces | CommScope; convención | [S]/[C] |

Más detalle: [coste operativo](20_coste_operativo.md) · [retorno](21_retorno_inversion.md) ·
[impacto local](22_impacto_local.md) · [entradas avanzadas](23_entradas_simulador.md) ·
[riesgo regulatorio](24_riesgo_regulatorio.md).
