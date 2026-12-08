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
| Burgos (09059) | colocation | 232 M€ | 4,2 a 32,7 M€ | no se recupera a 7,1 años |
| Madrid (28079) | colocation | 333 M€ | 3,6 a 32,6 M€ | no se recupera a 10,2 años |
| Burgos (09059) | edge, 1 MW | 15 M€ | 1,4 a 5,3 M€ | no se recupera a 2,9 años |

## Límites

- **El suelo pesa mucho en la inversión.** El simulador de la beta valora el
  suelo con el valor tasado de la **vivienda** (`valor_tasado_eur_m2`) × 1.500 m²
  por MW. El suelo industrial suele ser bastante más barato, así que en ciudades
  caras como Madrid la inversión y el retorno salen peor de lo real. Mejorarlo
  requiere un dato de precio de suelo industrial que no tenemos en Gold.
- La inversión por MW (`CAPEX_MW`) es un supuesto de la beta sin fuente;
  Turner & Townsend 2025 da 10,0 US$/W para Madrid.
- No hay inflación, impuestos ni financiación. Es una herramienta para comparar
  municipios con las mismas reglas, no un plan de negocio.

## Presupuesto mínimo

La inversión inicial de un municipio es `MW × (obra por MW según tipo × factor del Tier + 1.500 m² × precio del suelo)`
(`inversion()` en `src/models/escenarios.py`). Con eso se calculan dos mínimos:

- **El CPD más barato que se puede hacer** (`cpd_mas_barato()`): 1 MW (el mínimo del formulario), Tier I, el tipo con la
  obra más barata y el municipio con el suelo más barato de España. Se publica en `resultados.json` como
  `presupuesto_minimo`. Si el usuario pone menos, la web no busca y dice «El presupuesto mínimo es X».
- **El mínimo para el proyecto del usuario** (`presupuesto_minimo()`): su potencia, tipo y Tier en el municipio con el
  suelo más barato (dentro del ámbito, si lo hay). La respuesta del escenario lo trae en `presupuesto` junto con si llega
  (`suficiente`) y en cuántos municipios alcanza (`alcanza`). En la ficha de cada municipio se avisa si la inversión allí
  pasa del presupuesto.

Con los datos actuales el CPD más barato cuesta unos 4,5 M€ (Villarrobledo, 665 €/m²) y un colocation de 40 MW Tier III
necesita al menos unos 380 M€; por eso el formulario empieza en 450 M€.
