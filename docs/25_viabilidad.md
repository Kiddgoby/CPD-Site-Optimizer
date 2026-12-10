# 25 · Fórmula de viabilidad

El proyecto descargó datos de 26 fuentes porque cada una puede hacer un sitio
mejor o peor para un CPD. Esta fórmula decide si un CPD es **viable**,
**viable con condiciones** o **no viable** en cada municipio, con la misma regla
para todos y usando casi todos esos datos.

Código: `src/models/viabilidad.py` · Pruebas: `tests/test_viabilidad.py` ·
Tabla completa de variables y fuentes: [viabilidad/variables.md](viabilidad/variables.md).

## Por qué una fórmula y no solo un modelo

No existe un dato de «aquí sería viable un CPD». Lo único medible es dónde hay
CPD hoy, y eso premia las ciudades grandes: ordenar por población es casi
imposible de batir con ese dato (ver la [elección de modelos](comparacion/eleccion_modelos.md)).
Por eso la decisión es una regla explícita, como el índice de pobreza que se
vio en clase, y el modelo de ML entra como una parte más de la nota.

## Las tres capas

1. **Condiciones eliminatorias.** Si falla una, el resultado es *no viable*:
   - la red no tiene capacidad: MW libres en el mejor nudo a ≤ 50 km por
     debajo de la potencia del CPD (potencia IT × PUE);
   - refrigeración por agua en un sitio con estrés hídrico extremo (Aqueduct
     ≥ 4 de 5).

   La inundación no descarta: el dato mide 4 × 4 km alrededor del núcleo, no
   todo el término municipal. Si la mitad de esa zona es inundable cada 100
   años, el municipio queda *con condiciones*: hay que buscar parcela fuera de
   la zona inundable. Es el caso de Zaragoza.
2. **Nota global (0-100).** Cada variable se pasa a percentil orientado, así
   que 100 es siempre lo mejor. La nota de un bloque es la media de sus
   variables. La nota global es la media ponderada de los bloques, pasada otra
   vez a percentil: un 80 quiere decir «mejor que el 80 % de los municipios».

   **Empates y desempate.** La nota global es un percentil relativo a los
   8.135 municipios, no una probabilidad de éxito. Se redondea a un decimal y,
   como es un percentil, arriba hay empates técnicos: varios municipios tienen
   100,0. Antes el orden entre ellos lo decidía el código INE, por eso El
   Astillero (39008) salía siempre el primero. Ahora el ranking (web de cliente,
   dashboard y tabla de resultados) ordena por veredicto, después por nota global
   y, cuando empata, por la nota bruta (la media ponderada antes de pasarla a
   percentil, sin redondear). El INE solo decide si también coincide la nota
   bruta. Es un cambio del orden, no de la fórmula: no se han tocado pesos,
   umbrales ni veredictos, y el redondeo de la nota global sigue igual. Con el
   proyecto por defecto de la web, el primero pasa a ser Derio (Bizkaia).

   **Las dos cifras de la ficha.** La ficha de cada municipio en la web enseña
   dos números: la nota global, que es la posición relativa («mejor que el X %
   de los municipios»), y debajo, más pequeña, la «puntuación según nuestro
   criterio», que es la nota bruta redondeada a entero (media ponderada de los 9
   bloques sin pasar a percentil). La bruta no es un «% de viabilidad» ni una
   probabilidad, y ningún municipio se acerca a 100 porque ninguno es el mejor
   en todo a la vez.
3. **Economía.** El simulador calcula el VAN del proyecto concreto (inversión,
   suelo, electricidad, agua, personal, ingresos). Si es negativo incluso en el
   escenario optimista, el resultado es *no viable*. El escenario pesimista sale
   negativo en casi todos los municipios, así que no decide: se da como aviso.

**Veredicto:**

- **No viable:** falla una eliminatoria, o el VAN optimista es negativo.
- **Viable:** nota global de 60 o más y ningún bloque por debajo de 25.
- **Viable con condiciones:** en cualquier otro caso, diciendo qué falla, por
  ejemplo «agua flojo (nota 12)».

## Bloques y pesos

| Bloque | Peso | Variables | Ejemplos |
|---|---|---|---|
| Energía | 2 | 14 | MW libres a 25 y 50 km, distancia a nudos, subestaciones, centrales, % sin emisiones, CO2 |
| Agua | 1,5 | 13 | estrés hídrico, sequías (SPI-12), aridez, lluvia, embalses, ríos |
| Refrigeración y clima | 1,5 | 15 | días aptos para enfriar con aire, calor extremo, noches tropicales, humedad, viento, calentamiento |
| Conectividad | 1,5 | 11 | fibra, 1 Gbps, 5G, 4G, punto neutro, cables submarinos |
| Riesgo natural | 1 | 16 | inundación, sismicidad, norma sísmica, incendios, bomberos |
| Suelo, coste y logística | 1 | 10 | valor del suelo, pendiente, suelo industrial, espacios protegidos, autopista, aeropuerto, puerto, regulación |
| Población, formación y empleo | 1 | 16 | población, crecimiento, estudios, universidades, paro, envejecimiento, movilidad |
| Economía local | 0,5 | 10 | renta, empresas, empresas TIC e industria |
| Patrón de los CPD existentes | 1 | 107 (CatBoost) | puntuación fuera de muestra del CatBoost con movilidad |

La energía pesa el doble porque sin red no hay CPD. Agua, clima y conectividad
pesan 1,5 porque son lo que más mueve el coste de operar. Los pesos son una
decisión del equipo y están en `PESOS`. No se han ajustado para que salgan
mejor en la comprobación: eso sería sobreajustar la fórmula a los CPD de hoy.

**105 variables** entran en la nota, más la puntuación del CatBoost, que usa
las 107 de su tabla. Las variables de identificación (código INE, coordenadas, años de los
datos) se enseñan pero no puntúan. Las de CPD existentes y en cartera tampoco
puntúan, porque son lo que se usa para comprobar la fórmula. Todas las fuentes
descargadas tienen algún papel; las de precios (REE, MIBGAS, Eurostat, IPC del
agua) entran por el simulador y las previsiones.

## Comprobación con los CPD reales

Nada de lo siguiente se usó para puntuar. Para el CPD de referencia (20 MW IT,
PUE 1,3, 26 MW, refrigeración por aire):

| | Municipios con CPD operativo (84) | Con CPD en cartera y sin operativo (31) | Todos (8.135) |
|---|---|---|---|
| Con nota global ≥ 60 | 95 % | 81 % | 40 % |
| Nota global mediana | 92 | 80 | 50 |
| ROC-AUC de la nota global | 0,88 | 0,79 | — |
| Veredicto «viable» | 66 % | 52 % | 28 % |
| Veredicto «no viable» | 15 % (por falta de red) | 26 % | 34 % |

Los municipios donde ya hay CPD sacan notas mucho más altas que el resto. Los
que tienen un CPD operativo y salen *no viables* es porque su nudo eléctrico ya
no tiene capacidad libre. Eso es justo lo que le pasaría hoy a un proyecto
nuevo allí.

Ordenar por población tiene una ROC-AUC mayor (0,95) porque los CPD de hoy
están en las grandes ciudades. La fórmula no busca copiar eso, sino puntuar si
un sitio es adecuado. Por eso el clima y el riesgo natural restan en Madrid o
Barcelona aunque allí haya muchos CPD.

Las comprobaciones completas están en
[viabilidad/comprobaciones.md](viabilidad/comprobaciones.md)
(`python -m src.models.comprobar_viabilidad`):

- **Pesos al azar.** En 200 pruebas cambiando cada peso entre la mitad y una
  vez y media, la correlación con la fórmula original no baja de 0,94.
- **Bloques.** Quitar cualquier bloque cambia poco el resultado. El que más
  pesa en la comprobación es el CatBoost.
- **Proyectos nuevos.** El 93 % de los MW en cartera están en municipios con
  nota de 60 o más.
- **Aragón.** Es la comunidad con más MW en cartera (2.986). Su nota media es
  baja porque tiene 731 municipios, casi todos pueblos pequeños sin red libre
  cerca. El corredor de Zaragoza (Cuarte de Huerva, Pinseque, Utebo, La
  Joyosa, Zaragoza…) saca notas de 96 a 99. De sus 2.986 MW en cartera, 2.586
  están en municipios con nota de 60 o más.

## Cómo se usa

```powershell
python -m src.models.viabilidad          # notas, veredicto de referencia y tabla de la web
python -m src.models.viabilidad --documentar   # regenera docs/viabilidad/variables.md
python -m src.arrancar                   # la web usa resultados_municipio.parquet
```

Salidas en `data/gold/`:

- `viabilidad_municipios.parquet`: nota de cada bloque, nota global,
  fortaleza, debilidad, datos que faltan, veredicto para el CPD de referencia,
  motivos y avisos.
- `resultados_municipio.parquet`: la [tabla común](17_tabla_resultados.md) que
  leen la web y el dashboard, con `fuente = formula_viabilidad`. El índice es la
  nota global y `nota_<criterio>` las notas de los seis criterios del contrato.

**En el simulador** (`/api/escenario`), cada municipio trae ahora un campo
`viabilidad` calculado con el proyecto que ha elegido el usuario:

```json
"viabilidad": {"veredicto": "viable con condiciones",
               "motivos": ["agua flojo (nota 12)"],
               "avisos": ["en el escenario pesimista el VAN es negativo (-214 M€)"],
               "nota_global": 94.2}
```

La web puede pintar el veredicto con su color y listar motivos y avisos.

## Corrección de la puntuación regulatoria (2026-12-10)

Hasta ahora la puntuación regulatoria de cada comunidad (1-5, dentro del bloque «Suelo, coste y
logística») era provisional, por criterio del equipo, y se apoyaba sobre todo en noticias sobre
las alegaciones al real decreto estatal. Se ha sustituido por una **rúbrica fija**
(`docs/viabilidad/rubrica_regulacion.md`), escrita y guardada en el repositorio antes de buscar
las fuentes y de recalcular. La rúbrica es la misma para las 19 comunidades y solo acepta fuentes
oficiales (BOE, boletines autonómicos y webs de los gobiernos regionales). Parte de 3 y suma un
punto por cada uno de estos criterios: instrumento de aceleración ya aplicado a un CPD, plazo
máximo de ese instrumento de 6 meses o menos, incentivo fiscal autonómico y norma o plan propio de
centros de datos. Resta uno si hay restricciones de agua o una moratoria. Lo que no se pudo
verificar cuenta como 0. El real decreto estatal (RD 1032/2026, BOE-A-2026-24439) se aplica igual
en todas las comunidades, así que no puntúa.

| Comunidad | Antes | Ahora | Por qué (fuente en `regulacion_ccaa.csv`) |
|---|---|---|---|
| Aragón | 5 | 5 | Interés autonómico (DL 1/2008) aplicado a campus de CPD; 3 meses |
| Cantabria | 3 | 5 | Proyecto Empresarial Estratégico (Ley 2/2025) para el campus Altamira; 3 meses (art. 21.6) |
| Comunidad de Madrid | 4 | 5 | Aceleradora de Inversiones (Decreto 15/2023) con proyectos de CPD; 30 días hábiles |
| Extremadura | 4 | 5 | PREMIA (Decreto 151/2025, Data Riocaya); 6 meses |
| Andalucía | 4 | 4 | Interés estratégico (DL 4/2019) para el CPD del PTA de Málaga; sin plazo en meses |
| Galicia | 3 | 4 | Proyecto Industrial Estratégico (DOG 16/2/2026, Curtis); plazo de un año |
| Navarra | 3 | 4 | Inversión de interés foral para el CPD del Gobierno (pequeño: la rúbrica no distingue tamaño) |
| Cataluña | 3 | 4 | Marco estratégico propio de centros de datos (Acord GOV/64/2025) |
| Castilla-La Mancha | 4 | 3 | Ningún criterio verificado: las alegaciones al real decreto no puntúan |
| Resto (10) | 3 | 3 | Ningún criterio verificado |

Es una **corrección de datos, no un ajuste de pesos**. No se han tocado `V.PESOS`, los umbrales
(60 y 25) ni las reglas del veredicto, y el cambio no se ha hecho para que suba ninguna comunidad:
Aragón ya tenía la nota máxima y se queda igual. La puntuación también es una variable del
CatBoost (bloque «modelo»), así que se reconstruyeron el almacén, la limpieza y la fórmula.
Antes y después, en el mismo entorno:

| | Antes | Después |
|---|---|---|
| ROC-AUC con CPD operativos | 0,876 | 0,874 |
| ROC-AUC con CPD en cartera (31 municipios) | 0,789 | 0,792 |
| MW en cartera en municipios con nota ≥ 60 | 94,0 % | 94,0 % |
| Viable / con condiciones / no viable | 2.237 / 3.164 / 2.734 | 2.238 / 3.163 / 2.734 |
| Municipios de Aragón en el top 100 / 200 / 500 | 2 / 6 / 13 | 2 / 5 / 13 |

Las diferencias en el ROC-AUC están dentro del ruido (intervalo de confianza al 95 % del ROC-AUC de
cartera: unas 0,06 a cada lado), así que el cambio se conserva. En el top 10 entran Torrelavega,
Polanco y Terrassa, y salen Burgos, Lemoa y Villagonzalo Pedernales; Derio sigue el primero.

## Limitaciones

- La economía usa el valor tasado de la vivienda como precio del suelo. En
  Madrid eso encarece tanto la obra que el VAN optimista sale negativo, y por
  eso Madrid sale *no viable* para el CPD de referencia. Con un precio de suelo
  industrial real cambiaría.
- Los umbrales (60 de nota, 25 por bloque, estrés hídrico 4, 50 % inundable) y
  los pesos son decisiones del equipo, justificadas arriba. Cambiarlos solo
  exige tocar las constantes del principio del fichero.
- La comprobación es retrospectiva: dice que la fórmula valora bien los sitios
  donde ya se ha construido, no garantiza dónde se construirá.
- La rúbrica regulatoria no distingue el tamaño ni el promotor del CPD al que se
  aplicó el instrumento de aceleración. Navarra suma el criterio A porque declaró
  de interés foral el centro de proceso de datos del propio Gobierno (200-400 kW),
  que no es un CPD comercial. No se ha cambiado: la rúbrica se fijó antes de ver
  los resultados y cambiarla ahora sería ajustarla. El efecto es pequeño: con
  Navarra en 3 en vez de 4, el ROC-AUC sigue en 0,874 (operativos) y pasa de
  0,792 a 0,793 (cartera), y solo 3 de sus 272 municipios cruzan la nota 60.
- La puntuación regulatoria solo recoge lo que se pudo comprobar en fuentes
  oficiales. Las comunidades sin nada verificado se quedan en 3, que no quiere
  decir que tramitar allí sea más difícil. Algunas webs oficiales no se pudieron
  abrir (La Rioja, notas de prensa de la Generalitat).


## Preguntas que nos pueden hacer

**¿Por qué el top 10 sale de Cantabria y País Vasco y no de Aragón o Madrid?** La nota global es un percentil:
dice qué parte de los municipios queda por debajo. Por encima de 98 todos son excelentes y el orden entre ellos
lo deciden diferencias pequeñas. Media de las notas por bloque:

| Bloque | Cantabria (El Astillero, Santander, Bezana) | Aragón (Zaragoza, Cuarte, Pinseque, Utebo) | Madrid (Madrid, Alcobendas, Getafe, S. Fernando) |
|---|---|---|---|
| Energía | 69,4 | 73,4 | 53,2 |
| Refrigeración y clima | 57,7 | 40,0 | 33,4 |
| Agua | 67,0 | 65,1 | 38,4 |
| Conectividad | 76,0 | 62,6 | 69,5 |
| Riesgo natural | 59,5 | 55,2 | 57,2 |
| Suelo, coste y logística | 72,4 | 68,2 | 60,0 |
| Población, formación y empleo | 75,9 | 80,8 | 80,8 |
| Economía local | 80,7 | 77,4 | 83,0 |
| Patrón de los CPD existentes | 97,3 | 94,6 | 99,4 |
| **Nota global** | **100** | **98,6** | **88,6** |

Aragón gana en energía, pero Cantabria tiene un clima más fresco (enfriar cuesta menos), mejor conectividad y,
desde la corrección regulatoria (las dos comunidades tienen ahora un 5), también algo más de nota en suelo y coste.
Las cifras de la tabla son de la fórmula con la regulación verificada. La fórmula no se ha tocado para que salga una comunidad concreta: Aragón queda en el 1-2 % mejor de
España y el corredor de Zaragoza concentra 2.586 de los 2.986 MW de cartera con nota ≥ 60. Zaragoza capital sale
«con condiciones» porque el 79 % del entorno del núcleo es inundable (Ebro): hay que buscar parcela fuera.

**¿Por qué el caso malo del retorno siempre pierde dinero?** Ver `docs/21_retorno_inversion.md`: junta lo peor de
cada supuesto a la vez. Es un aviso de riesgo, no un descarte.

**¿Por qué Madrid salía «no viable»?** Porque el suelo se valoraba con el precio de la vivienda. Ahora se usa el
suelo industrial estimado (10 % del valor de la vivienda, calibrado con precios publicados de 10 municipios de
Madrid) y Madrid sale viable para el proyecto por defecto.
