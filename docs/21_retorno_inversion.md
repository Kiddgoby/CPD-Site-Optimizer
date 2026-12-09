# Retorno de la inversión

**Rama:** `arnau-roi` · **Código:** `src/models/roi.py`, supuestos en `src/models/supuestos.py`
· **Pruebas:** `tests/test_roi.py`

## Qué calcula

Para cada municipio, dos escenarios con las mismas reglas, en euros constantes:

| | Pesimista | Optimista |
|---|---|---|
| Renta por kW IT y mes | mínima del tipo de CPD | máxima |
| Ocupación vendida | 70 % | 95 % |
| Coste operativo | máximo de la horquilla (con el margen de seguridad) | mínimo |
| Electricidad refacturada al cliente | solo la parte IT (factura ÷ PUE) | toda la factura |
| Vida útil | 10 años | 15 años |
| Tasa de descuento | 10 % | 6 % |

Flujo de caja: año 0 = −inversión (obra y suelo del simulador); años 1..N =
renta + electricidad refacturada − coste operativo. De ahí salen el **VAN**, la
**TIR**, el **plazo de recuperación** y el **ROI** = (flujos netos − inversión) ÷ inversión.
La web enseña el flujo anual como horquilla y el VAN, la TIR y la recuperación
de los dos escenarios.

## Supuestos y fuentes

| Supuesto | Valor | Fuente |
|---|---|---|
| Renta, €/kW IT·mes | colocation 110-160; hiperescala 110-145; empresa 110-160 (ahorro frente a alquilar); edge 300-500 | [S, soporte bajo] Madrid 130-160 (Voltarione 2026, sin metodología); [CBRE, mayo 2026](https://www.cbre.com/press-releases/data-centre-capacity-pricing-in-europe-set-for-double-digit-growth-amid-supply-constraints): 145 €/kW para 20 MW o más en Frankfurt, Ámsterdam, París y Dublín; no hay índice mayorista para España ([Coloprice](https://coloprice.com/data-centers/spain/)) |
| La renta no incluye la energía, que se refactura | pesimista IT, optimista total | [C] práctica habitual del mercado mayorista; no confirmada en las notas de prensa de CBRE |
| Ocupación vendida | 70-95 % | [C] sin fuente publicada |
| Vida útil | 10-15 años | [P] Barroso y Hölzle (2009); la tabla fiscal española (Ley 27/2014, art. 12) admite hasta 20 años para instalaciones |
| Tasa de descuento | 6-10 % | [D] entre la retribución de redes de la [CNMC 2026-2031](https://www.cnmc.es/prensa/circulares-retribucion-electrica-20251222) (6,58 %) y el coste de capital de servicios informáticos de [Damodaran](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/wacc.html) (7,83 %) más una prima; no hay WACC publicado para CPD en España |

## Ejemplos (20 MW IT, 75 % de carga, PUE 1,3, aire)

| Municipio | Tipo | Inversión | Flujo anual | Recuperación |
|---|---|---|---|---|
| Burgos (09059) | colocation | 176 M€ | 4,6 a 32,7 M€ | no se recupera a 5,4 años |
| Madrid (28079) | colocation | 186 M€ | 4,0 a 32,6 M€ | no se recupera a 5,7 años |
| Burgos (09059) | edge, 1 MW | 12 M€ | 1,4 a 5,3 M€ | 8,8 a 2,3 años |

## Límites

- **Suelo industrial estimado.** No hay precio oficial de suelo industrial por municipio; solo el valor
  tasado de la vivienda (MIVAU). Se usa el 10 % de ese valor (`SUELO_INDUSTRIAL_FRACCION`): en 10 municipios
  de Madrid con precio industrial publicado (El Debate, 18-06-2026: Coslada 500 €/m², Getafe 350, Alcalá
  225-250, Valdemoro por debajo de 200…) el industrial vale entre el 7 y el 15 % de la vivienda (mediana 9 %).
  Antes se usaba el valor de la vivienda entero y Madrid salía «no viable» por un suelo 10 veces más caro
  de lo real.
- La inversión por MW (`CAPEX_MW`) es un supuesto de la beta sin fuente;
  Turner & Townsend 2025 da 10,0 US$/W para Madrid.
- No hay inflación, impuestos ni financiación. Es una herramienta para comparar
  municipios con las mismas reglas, no un plan de negocio.
- **El caso malo casi nunca recupera la inversión, y es a propósito.** Junta a la vez lo peor de cada
  supuesto: renta mínima (110 €/kW al mes), solo el 70 % de la potencia alquilada, el coste operativo
  máximo con su margen del 10 %, solo la parte IT de la luz refacturada, 10 años de vida y descuento del
  10 %. Para un colocation de 40 MW deja unos 9 M€ al año frente a ~350 M€ de inversión: el VAN sale
  negativo en todos los municipios. Por eso es un **aviso** («en el escenario pesimista el VAN es
  negativo») y no descarta: lo que descarta es que el VAN sea negativo **incluso en el caso bueno**.
  Sirve para enseñar el riesgo: si todo sale mal a la vez, el proyecto pierde dinero.

## Presupuesto mínimo

La inversión inicial de un municipio es `MW × obra por MW según tipo × factor del Tier + suelo comprado × precio del
suelo industrial` (`inversion()` en `src/models/escenarios.py`). El suelo comprado es la superficie construida que
indique el usuario o, si no, 1.500 m² por MW. Con eso se calculan dos mínimos:

- **El CPD más barato que se puede hacer** (`cpd_mas_barato()`): el CPD más pequeño de cada tipo (ver `MW_TIPO`:
  como poco 1 MW, el mínimo del formulario; un hiperescala no baja de 40 MW (DatacenterDynamics)), Tier I y el municipio con el suelo más
  barato de España; se queda con el tipo más barato. Se publica en `resultados.json` como `presupuesto_minimo`. Si el
  usuario pone menos, la web no busca y dice «El presupuesto mínimo es X».
- **El mínimo para el proyecto del usuario** (`presupuesto_minimo()`): su potencia, tipo, Tier y superficie en el
  municipio con el suelo más barato (dentro del ámbito, si lo hay). La respuesta del escenario lo trae en
  `presupuesto` junto con si llega (`suficiente`) y en cuántos municipios alcanza (`alcanza`). En la ficha de cada
  municipio se avisa si la inversión allí pasa del presupuesto.

Por qué hay tamaño mínimo por tipo: la obra por MW de cada tipo ya supone su tamaño típico (un hiperescala sale a
7 M€/MW porque se construye a 100 MW o más). Sin límite, un «hiperescala de 1 MW» saldría más barato que cualquier
CPD real. Los rangos (`MW_TIPO` en `supuestos.py`, [S] DC BLOX y DatacenterDynamics con margen [D]) son: edge 0,1-10 MW, empresa 0,5-50, colocation 1-300,
hiperescala 40-2.000.

Con los datos actuales el CPD más barato es un colocation de 1 MW Tier I en Villarrobledo (suelo industrial estimado
de 67 €/m²): unos 4,4 M€. Un colocation de 40 MW Tier III necesita al menos unos 344 M€; el formulario empieza en
450 M€, que llega en casi todos los municipios.
