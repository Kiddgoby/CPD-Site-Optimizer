# 11 · Los modelos de previsión, explicados para el equipo

> Para decidir en equipo si nos quedamos con estos modelos. Lectura de unos 15 minutos.
> Detalle técnico y todas las métricas en [10_modelos_prevision.md](10_modelos_prevision.md); plan original en [09_plan_modelos.md](09_plan_modelos.md).
> Código de colores de todos los gráficos: **azul = dato real**, **rojo = lo que ha predicho el modelo**, **gris discontinuo = referencia sin modelo**.

## 0. Resumen en un minuto

El simulador necesita saber cómo serán los próximos 10 años: cuánto costará la luz, el gas y el agua, cuánto CO₂ tendrá cada MWh y qué tiempo hará en cada zona (para saber si los servidores se calentarán). Como eso no lo publica nadie hasta 2036, hemos entrenado **seis previsiones con la misma tecnología** (gradient boosting) y las hemos examinado con datos que **nunca habían visto**.

| Previsión | Error en el examen final | ¿Se puede predecir? | Por qué, en una frase |
|---|---|---|---|
| F1 · Demanda eléctrica | **3,9 %** | ✅ Sí | Es la suma de millones de consumidores con hábitos estables: se repite cada año. |
| F4 · Precio del agua | **6,2 %** | ✅ Sí, a corto plazo | Es una tarifa regulada: cambia una vez al año y a escalones, no hay un mercado que la mueva. |
| F6 · Clima mensual | **1,3-1,6 ºC** | ✅ Sí (el rango) | Es física: el ciclo de las estaciones se repite y el calentamiento es lento. |
| F3 · CO₂ por MWh | **24-30 %** | ⚠️ Regular | Depende de cuánto llueva, haga viento o sol cada año y de qué centrales se cierren. |
| F2 · Precio de la luz | **~51 %** | ❌ No con fiabilidad | Su precio lo marca casi siempre la central de gas: hereda todo lo que le pase al gas. |
| F5 · Precio del gas | **~53 %** | ❌ No con fiabilidad | España lo importa casi todo; depende de la geopolítica, de los inviernos y de la demanda mundial. |

**Conclusión:** el modelo no está mal hecho. Donde la realidad sigue un patrón, acierta. Donde la realidad depende de cosas que no están en los datos del pasado (una guerra, un corte de suministro, un invierno muy frío), **ningún modelo** puede acertar la cifra exacta, y lo honesto es dar un **rango** y escenarios. Eso es lo que hace: además del valor más probable, da una **banda donde cae el dato real 8 de cada 10 veces**.

## 1. Qué tecnología se ha usado

### 1.1 Gradient boosting (scikit-learn)

Las seis previsiones usan el mismo algoritmo: **`HistGradientBoostingRegressor`** de la librería scikit-learn (Python). Es el mismo «cerebro» que el clasificador de viabilidad (M1), que usa la versión para clasificar.

**Qué es, sin tecnicismos:**

- La pieza básica es un **árbol de decisión**: una cadena de preguntas de sí o no que acaba en un número. Por ejemplo: *¿es julio? → sí → ¿el mes pasado estuvo por encima de la media del año? → sí → predigo +6 %.*
- Un árbol solo es poco preciso. **Gradient boosting junta 300 árboles pequeños, uno detrás de otro**:
  1. El primer árbol hace una predicción tosca.
  2. Se mira cuánto se ha equivocado en cada mes (el error que queda).
  3. El segundo árbol no intenta predecir el dato, sino **ese error**, para corregirlo.
  4. El tercero corrige lo que aún falla después de los dos primeros, y así hasta 300.
  5. La predicción final es la suma de todos.

![Cómo aprende gradient boosting](img/prevision/como_aprende_gradient_boosting.png)

*Con 1 árbol el modelo solo sabe la media (error 4,4 %); con 300 sigue casi cada subida y bajada (0,5 %). Ojo: ese 0,5 % es sobre los datos con los que aprende. Lo que importa es el error con datos nuevos (apartado 3), que siempre es mayor.*

**Lo que NO hace:** no clona modelos ni copia «pesos» de unos a otros para quedarse con los mejores (eso se parece a un algoritmo genético, que es otra familia). Tampoco es una red neuronal: no tiene pesos ni neuronas, tiene árboles con preguntas.

### 1.2 Por qué esta tecnología

- Funciona bien con pocos datos y tablas (aquí hay entre 131 y 298 meses por serie).
- Admite huecos en los datos sin rellenarlos.
- Con un ajuste (`loss="quantile"`) da también **el rango probable** (percentiles 10 y 90), sin cambiar de tecnología.
- Es la misma para todo el proyecto: un solo motor, `src/models/prevision.py`, y si se mejora, mejoran las seis previsiones.

**Su punto débil:** un árbol no sabe inventarse valores que nunca ha visto (no extrapola). Por eso no se le pide «el precio de 2030», sino **cuánto se separa cada mes de la media del último año**, y el precio se reconstruye después. En el clima se le pide **cuánto se separa el mes de lo normal** en ese punto (la «anomalía»).

### 1.3 Qué «ve» el modelo para predecir un mes

| Dato de entrada | Ejemplo para predecir julio de 2025 |
|---|---|
| Qué mes es | julio |
| Los 3 meses anteriores, comparados con la media del último año | abril, mayo y junio de 2025 |
| El mismo mes del año anterior | julio de 2024 |
| Si la media del último año sube o baja respecto al año anterior | tendencia |
| Si es un mes raro conocido | COVID (marzo-junio de 2020), solo en demanda |
| En la luz, además, cómo se mueve el gas | se probó con y sin; se queda si mejora |
| En el clima: latitud, longitud, altitud y clima normal de ese punto | Sevilla, 30 m |

## 2. Cómo se ha entrenado, paso a paso

### 2.1 El reparto 60 / 20 / 20

Los datos se cortan **por orden de tiempo, nunca al azar**: si se mezclaran, el modelo «vería el futuro» y el examen no valdría nada.

![Reparto de los datos](img/prevision/particion_60_20_20.png)

- **Entrenamiento (60 %, los meses más antiguos):** lo único que el modelo usa para aprender.
- **Validación (20 %):** examen de práctica. Sirve para decidir si el modelo vale la pena y para ajustar la banda de incertidumbre.
- **Prueba (20 %, los meses más recientes):** el examen final. Se hace **una sola vez**, al final, y no se cambia nada después de ver la nota.

### 2.2 Los siete pasos

![Flujo del entrenamiento](img/prevision/flujo_entrenamiento.png)

1. **Repartir** los datos como arriba.
2. **Elegir los ajustes** (hiperparámetros): velocidad de aprendizaje (0,03 o 0,1), tamaño de cada árbol (7 o 15 hojas) y mínimo de meses por hoja (5 o 10). Son 8 combinaciones. Cada una se prueba **dentro del 60 %**: se entrena con los primeros años, se predicen los 12 meses siguientes y se repite en 3 cortes. Gana la que menos falla.
3. **Entrenar** el modelo elegido con todo el 60 %: los 300 árboles del apartado 1.1.
4. **Validar:** desde el último mes de entrenamiento, el modelo predice los ~30 meses de validación **de una tirada, sin ver ninguno**. Se compara con una **referencia sin modelo** (repetir lo del año anterior, o la media de cada mes en los últimos 3 años). **Regla del equipo (de la fase 5 de Marc): el modelo solo se usa si falla al menos un 5 % menos que la referencia.** Si no, la aplicación usa la referencia, que es más simple.
5. **Calibrar la banda:** se ajusta el margen p10-p90 para que en validación contenga al dato real el 80 % de las veces.
6. **Examen final:** se predice la prueba con **el mismo modelo del 60 %** (los meses de validación solo se le enseñan como «historia reciente», no para reentrenar). Se apunta el error y ya no se toca nada.
7. **Prever hasta 2036** con su banda.

### 2.3 ¿Y cómo predice muchos meses seguidos? Previsión recursiva

El modelo solo sabe predecir **el mes siguiente**. Para predecir 10 años, predice un mes, **lo da por bueno** y lo usa como dato para predecir el siguiente, y así sucesivamente.

![Previsión recursiva](img/prevision/prevision_recursiva.png)

Consecuencia: **el error se acumula**. Por eso todas las previsiones aciertan más en el primer año que en el tercero (en la demanda: 2,5 % de error el primer año, 4,6 % el segundo y 7,8 % el tercero), y por eso la banda se abre con el tiempo.

## 3. Resultados, serie por serie

Primero, todas las series en la misma escala (2019 = 100). Este gráfico explica casi todo lo demás:

![Comparación de la volatilidad](img/prevision/volatilidad_comparada.png)

La demanda y el agua apenas se mueven. El CO₂ baja a escalones. **La luz y el gas se dispararon en 2021-2023**: el gas llegó a valer unas 9 veces su media de 2019 y la luz unas 6. Un modelo que aprende del pasado (2014-2021) nunca había visto nada parecido.

### F1 · Demanda eléctrica ✅

![Demanda eléctrica](img/prevision/serie_F1_demanda.png)

- **Qué se ve:** azul, rojo y gris casi se pisan. Error en la prueba: modelo 4,5 %, referencia 3,9 %.
- **Por qué es fácil:** la demanda nacional es la suma de millones de hogares, empresas e industrias. Sus hábitos cambian despacio y el patrón se repite cada año: más consumo en invierno (calefacción) y en verano (aire acondicionado). La población y la actividad económica cambian poco de un año a otro. El único golpe fuerte fue la COVID (abril de 2020: −17 %).
- **Qué usa la app:** la referencia («repetir el año anterior»), porque el modelo no la mejoró en validación. No es un fracaso: significa que la demanda es tan regular que no hace falta nada más complejo.
- **Ojo:** la serie no incluye la ola de nuevos CPD. Ese escenario se suma aparte (ver la fase 5 de Marc).

### F4 · Precio del agua ✅ (con una advertencia)

![Precio del agua](img/prevision/serie_F4_agua.png)

- **Qué se ve:** el precio sube a escalones. Error en la prueba: modelo 6,2 %, referencia 7,1 %. **Es la única serie donde la app usa el modelo.**
- **Por qué es predecible:** no es un mercado. La tarifa la aprueba cada ayuntamiento o empresa gestora, normalmente una vez al año, y se mueve poco. Además, el agua es un recurso local: lo que pasa fuera de España le afecta poco y de forma indirecta (a través de la energía y la inflación).
- **La advertencia:** el modelo «ganó» en una validación (2017-2021) en la que el precio casi no se movió. Ni el modelo ni la referencia vieron venir las subidas de 2022-2026 (la línea roja se queda plana en la prueba). La banda, calibrada en ese periodo tranquilo, es demasiado estrecha: solo contuvo el 3 % de los meses de prueba. La previsión hacia 2036 (+5 % al año) hay que leerla como una tendencia, no como una cifra segura.

### F3 · CO₂ por MWh ⚠️

![CO₂ por MWh](img/prevision/serie_F3_co2.png)

- **Qué se ve:** una bajada fuerte en 2019-2020 y, después, subidas y bajadas de un año a otro. Error en la prueba: modelo 24 %, referencia 29,5 %.
- **Por qué es regular:** el CO₂ de cada MWh depende de qué centrales funcionan cada mes. Si llueve, sopla viento o hay mucho sol, entra más renovable y baja; si no, se quema más gas. El tiempo de cada año no se puede predecir con años de antelación. Además hubo un cambio de nivel: el cierre de la mayoría de las centrales de carbón en 2019-2020.
- **Qué usa la app:** la referencia (media de cada mes en 3 años), porque en validación el modelo no la mejoró un 5 %. En la prueba el modelo habría acertado más, pero **la decisión no se cambia después de ver el examen**: hacerlo sería hacer trampa.

### F2 · Precio de la luz ❌

![Precio de la luz](img/prevision/serie_F2_precio_electricidad.png)

- **Qué se ve:** en validación (2021-2024), la línea roja se dispara y se queda plana arriba. El modelo aprendió la subida de 2021 y la continuó; una salvaguarda lo frenó en el doble del máximo conocido. En la prueba, ninguno de los dos métodos sigue bien al dato real. Error: ~51 % el modelo, ~53 % la referencia.
- **Por qué es difícil (las razones correctas):**
  1. **Cómo se fija el precio.** En el mercado eléctrico (OMIE) cada hora se ordenan las ofertas de las centrales de la más barata a la más cara, y **la última que hace falta para cubrir la demanda marca el precio para todas**. Muchas horas esa última es una central de ciclo combinado, que quema gas. Por eso **el precio de la luz sigue al del gas**.
  2. **El tiempo de cada mes.** Un mes con mucho viento, sol y lluvia hunde el precio (abril de 2024: unos 14 €/MWh de media) y uno sin ellos lo dispara.
  3. **Decisiones políticas.** Por ejemplo, el «tope ibérico» al precio del gas para generar electricidad (de junio de 2022 a diciembre de 2023) cambió de golpe la relación entre el gas y la luz.
- **Qué usa la app:** la referencia, con una banda muy ancha. Esa anchura es el resultado correcto: dice que nadie sabe cuánto costará la luz en 2030.

### F5 · Precio del gas ❌

![Precio del gas](img/prevision/serie_F5_gas.png)

- **Qué se ve:** de unos 15 €/MWh en 2019 a unos 147 en septiembre de 2022. En validación, la línea roja se queda arriba mientras el precio real se hunde: el modelo esperaba que el gas siguiera caro y bajó. Error en la prueba: ~55 % el modelo, ~53 % la referencia.
- **Por qué es difícil (las razones correctas):**
  1. **España importa casi todo su gas:** por gasoducto desde Argelia y en barco (gas natural licuado) desde Estados Unidos, Rusia, Nigeria y otros países. El precio lo marcan los mercados internacionales, no la situación de aquí.
  2. **Geopolítica.** Rusia recortó el gas a Europa en 2021-2022 y en febrero de 2022 invadió Ucrania: Europa tuvo que buscar gas en otros sitios y el precio se multiplicó. Tu intuición de que las guerras encarecen la energía es correcta, como pasa con el petróleo y la gasolina, pero no es la única causa.
  3. **Otros factores que tampoco están en los datos del pasado:** lo frío que sea el invierno, lo llenos que estén los almacenes europeos y lo que compren otros países (Asia compite por los mismos barcos).
- **Qué usa la app:** la referencia, con una banda muy ancha, igual que la luz.

### Qué significa «el modelo pierde contra la referencia»

No es un error ni un modelo «tonto». Es la pregunta correcta: *¿esta IA aporta algo frente a no usar IA?* En la demanda y el clima la respuesta es «no hace falta»; en la luz y el gas, «nadie puede, ni con IA ni sin ella». Comparar siempre con una referencia y decirlo con honestidad es lo que se pide en el máster: un modelo que «gana» porque se ha retocado mirando el examen no vale.

## 4. Clima y refrigeración (F6)

### 4.1 El clima de cada mes en 150 puntos

![Clima real frente a previsto](img/prevision/clima_real_frente_a_previsto.png)

- **Datos:** 30 años de clima diario de la NASA (1996-2025) en 150 puntos de España. Se calcula por mes: temperatura media, máxima, bulbo húmedo (lo que limita la refrigeración por agua) y días por encima de 35 ºC.
- **Cómo se predice:** clima normal del punto en ese mes + tendencia de calentamiento del punto + la desviación que predice el modelo.
- **Resultado en la prueba (2020-2025, los años más calurosos de la serie):** error medio de 1,3 ºC en la temperatura media y de 1,6 ºC en la máxima. **La banda alta (año caluroso) avisó del 95 % de los 1.614 casos de punto y mes que superaron los 35 ºC.** De cada 10 avisos, 7 fueron reales.
- **Por qué funciona:** el clima es física: las estaciones se repiten y el calentamiento es lento (en los datos de entrenamiento, la máxima subía unos 0,3 ºC por década). Lo que no se puede saber con años de antelación es si un julio concreto tendrá una ola de calor. Por eso se da el **rango** y se decide con la banda alta, el año caluroso.
- **Qué usa la app:** para el valor central, la referencia (clima normal + tendencia), porque el modelo no la mejoró. Para la banda del año caluroso, el modelo.

### 4.2 El calendario de refrigeración («de tal mes a tal mes»)

Sobre la previsión del clima se aplican reglas de la norma ASHRAE (temperatura máxima del aire que entra a los servidores: 32 ºC):

| Modo | Cuándo es seguro | Gasto |
|---|---|---|
| **Aire exterior** | si la máxima del mes en un año caluroso queda por debajo de 30 ºC | el más barato (PUE ≈ 1,15) |
| **Adiabática** (aire enfriado con agua) | si el bulbo húmedo máximo queda por debajo de 28 ºC | intermedio (PUE ≈ 1,25), gasta agua |
| **Enfriadoras** | siempre (por debajo de 43 ºC) | el más caro (PUE ≈ 1,5) |

Cada mes se recomienda **el modo más barato que es seguro incluso en un año caluroso**:

![Calendario de refrigeración](img/prevision/calendario_refrigeracion.png)

Por ejemplo, en Sevilla: aire exterior de noviembre a marzo y adiabática de abril a octubre. Barcelona, A Coruña y Las Palmas pueden usar aire exterior todo el año. En ningún punto hacen falta enfriadoras, porque el aire caliente del sur es seco y el enfriamiento con agua basta.

## 5. Lo que hay que tener en cuenta de la IA

1. **Una previsión es una probabilidad, no una certeza.** Por eso se da un valor central y una banda donde el dato real cae 8 de cada 10 veces (percentiles 10 y 90). Se ha comprobado en el examen: en la demanda, el CO₂ y el clima la banda acierta entre un 67 % y un 78 % de las veces (algo por debajo del 80 %). En el agua es demasiado estrecha y en la luz y el gas, muy ancha.
2. **Nunca dejar que el modelo vea el futuro.** Cortes por orden de tiempo, y el examen final se hace una vez.
3. **Comparar siempre con algo simple.** Si la IA no mejora a «repetir el año anterior», se usa lo simple.
4. **Más lejos es menos fiable:** el error se acumula mes a mes (previsión recursiva).
5. **El pasado no avisa de lo que nunca ha pasado.** Una guerra o un cambio de ley rompen cualquier modelo entrenado con datos anteriores.
6. **Pocos datos:** entre 131 y 298 meses por serie. Con un modelo entrenado solo con el 60 %, aprende de entre 79 y 179 meses.
7. **Hay que volver a entrenar y comparar** cada vez que lleguen datos nuevos, y quedarse con el modelo nuevo solo si no empeora.

## 6. Propuestas para decidir hoy

| Tema | Propuesta | Por qué |
|---|---|---|
| Demanda, agua, CO₂ y clima | Usar lo que hay | Error bajo o razonable, comprobado con datos no vistos |
| Calendario de refrigeración | Usarlo en el simulador | Responde a «de qué mes a qué mes» y avisa del 95 % de los meses de más de 35 ºC |
| Luz y gas | Mostrar **escenarios** (bajo, central, alto) en lugar de una cifra, o tomar los primeros años de los **mercados de futuros** (OMIP para la luz, MIBGAS para el gas) | Nadie los predice bien. Los futuros son la expectativa del mercado, la que usan las empresas para presupuestar |
| Agua | Avisar de que la banda se queda corta | Se calibró en un periodo sin subidas |
| Modelos de otros compañeros | Compararlos con la misma tabla: error en la prueba frente a la referencia, con la partición 60/20/20 por tiempo | Así se elige con el mismo criterio. La fase 5 de Marc ([08_forecasting.md](08_forecasting.md)) ya usa la misma partición y las mismas métricas. Una diferencia: Marc reentrena con el 80 % antes del examen; aquí se examina el modelo del 60 % |

## 7. Cómo reproducirlo

```bash
python -m src.etl.series_modelos       # prepara las series (precio, CO2, gas, agua, clima)
python -m src.models.prevision         # entrena, examina y prevé (~1,5 min)
python -m src.models.graficos_prevision  # regenera los gráficos de este documento
```

| Archivo | Qué es |
|---|---|
| `src/models/prevision.py` | El motor de las seis previsiones |
| `src/models/graficos_prevision.py` | Los gráficos de este documento |
| `data/gold/prevision_series.parquet` | Real, validación, prueba y previsión de F1-F5 |
| `data/gold/prevision_clima_puntos.parquet` | Clima previsto por punto hasta 2036 |
| `data/gold/calendario_refrigeracion.parquet` | Modo recomendado por punto y mes |
| `docs/modelo/metricas_prevision.json` | Todas las métricas |

## Anexo · El clasificador de viabilidad (M1)

M1 usa la misma tecnología (gradient boosting, versión para clasificar) para ordenar los 8.135 municipios según lo que se parecen a los que ya tienen un CPD. Se ha afinado solo con el 60 % de los municipios (validación cruzada agrupada por provincia) y se ha quedado con 30 variables. En el examen final consigue una **PR-AUC de 0,62**, frente a 0,45 de ordenar por población: de los 17 municipios con CPD del examen, 14 están entre los 50 primeros del ranking. Detalle en [07_modelo_viabilidad.md](07_modelo_viabilidad.md).

## Glosario

- **Gradient boosting:** muchos árboles de decisión pequeños, cada uno corrigiendo el error de los anteriores.
- **Hiperparámetros:** ajustes del modelo que no aprende solo (tamaño de los árboles, velocidad de aprendizaje).
- **Referencia sin modelo:** una regla simple (por ejemplo, «igual que el año pasado») que la IA tiene que mejorar para que valga la pena.
- **MAPE:** error medio en porcentaje. Un 4 % quiere decir que, de media, la predicción se aleja un 4 % del dato real.
- **Percentil 10 y 90 (p10 y p90):** la banda donde cae el dato real 8 de cada 10 veces. El p90 es el escenario alto (año caluroso, precio caro).
- **PR-AUC:** nota de un clasificador cuando los positivos son muy pocos. 1 es perfecto; el azar está cerca de 0.
