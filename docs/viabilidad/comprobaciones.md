# Comprobaciones de la fórmula de viabilidad

Generado con `python -m src.models.comprobar_viabilidad`. Nada de lo que se compara aquí
(CPD que existen o están en cartera) se usó para puntuar.

## 1-2. CPD que existen y CPD en cartera

| | Fórmula | Ordenar por población |
|---|---|---|
| ROC-AUC, municipios con CPD operativo | 0.874 | 0.954 |
| ROC-AUC, municipios con CPD en cartera | 0.792 | 0.812 |

- Municipios con CPD operativo con nota ≥ 60: **95.2 %** (de todos los municipios: 40.1 %).
- MW en cartera que están en municipios con nota ≥ 60: **94.0 %**.
- Veredicto para el CPD de referencia (20 MW IT, aire):

| Grupo | viable | con condiciones | no viable |
|---|---|---|---|
| operativo | 65.5 % | 19.0 % | 15.5 % |
| cartera | 54.8 % | 19.4 % | 25.8 % |
| todos | 27.5 % | 38.9 % | 33.6 % |

## 3. Pesos al azar

200 pruebas cambiando cada peso entre la mitad y una vez y media:

- Correlación de Spearman con la fórmula original: media 0.982, mínima 0.938.
- De los 100 mejores municipios se mantienen de media 82.6 (mínimo 65).
- ROC-AUC con CPD operativo entre 0.813 y 0.901.

Los pesos importan poco: el resultado depende sobre todo de los datos, no de cómo se repartan los pesos.

## 4. Quitar cada bloque

| Sin el bloque | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 |
|---|---|---|---|
| (fórmula completa) | 0.874 | 0.792 | 94.0 |
| Energía | 0.868 | 0.769 | 94.0 |
| Agua | 0.899 | 0.778 | 91.4 |
| Refrigeración y clima | 0.889 | 0.81 | 92.8 |
| Conectividad | 0.85 | 0.802 | 94.0 |
| Riesgo natural | 0.876 | 0.784 | 94.1 |
| Suelo, coste y logística | 0.871 | 0.781 | 94.0 |
| Población, formación y empleo | 0.854 | 0.777 | 94.0 |
| Economía local | 0.863 | 0.786 | 94.0 |
| Patrón de los CPD existentes (CatBoost) | 0.828 | 0.778 | 99.3 |

## 5. Sentido de las variables

81 de 105 variables, orientadas como dice la fórmula, ya separan por sí solas los municipios con CPD (operativo o en cartera) mejor que el azar.
Variables que van al revés en los dos casos (ROC-AUC < 0,4):

- `dias_tmedia_menor_18_anual` (clima): 0.312 / 0.392
- `temp_media_30a_c` (clima): 0.273 / 0.376
- `temp_media_anual_c` (clima): 0.27 / 0.383
- `noches_tropicales_anual` (clima): 0.3 / 0.377

Que el clima o el riesgo natural «vayan al revés» es esperable: los CPD de hoy están en Madrid y
Barcelona por el mercado y la conectividad, no porque allí haga fresco. La fórmula mantiene el sentido
físico (menos calor es mejor para refrigerar) en vez de copiar dónde se ha construido.

## 6. Por comunidad autónoma

| Comunidad | Municipios | Nota media | Nota del 10 % mejor | En el top 500 | % viable | MW en cartera | MW en cartera con nota ≥ 60 |
|---|---|---|---|---|---|---|---|
| Aragón | 731 | 35.5 | 72.3 | 13 | 8.8 | 2986 | 2586 |
| Extremadura | 388 | 40.2 | 69.0 | 1 | 15.2 | 1034 | 1034 |
| Cataluña | 947 | 74.8 | 96.4 | 171 | 31.0 | 839 | 839 |
| Castilla-La Mancha | 919 | 32.9 | 70.5 | 2 | 15.5 | 732 | 692 |
| Comunidad de Madrid | 179 | 67.4 | 89.1 | 0 | 45.3 | 727 | 727 |
| Cantabria | 102 | 84.2 | 99.4 | 47 | 86.3 | 500 | 500 |
| Andalucía | 785 | 36.6 | 79.7 | 5 | 7.6 | 310 | 300 |
| Región de Murcia | 45 | 53.8 | 80.9 | 0 | 6.7 | 140 | 140 |
| Principado de Asturias | 78 | 51.3 | 94.3 | 9 | 37.2 | 100 | 100 |
| País Vasco | 252 | 90.5 | 99.3 | 123 | 98.0 | 80 | 80 |
| Castilla y León | 2251 | 42.1 | 80.1 | 60 | 21.8 | 6 | 6 |
| Comunitat Valenciana | 542 | 55.2 | 85.0 | 3 | 35.6 | 5 | 5 |
| Canarias | 88 | 56.5 | 80.3 | 0 | 45.5 | 0 | 0 |
| Ceuta | 1 | 75.4 | 75.4 | 0 | 0.0 | 0 | 0 |
| Comunidad Foral de Navarra | 272 | 69.8 | 91.1 | 14 | 46.3 | 0 | 0 |
| La Rioja | 174 | 62.1 | 92.3 | 15 | 55.2 | 0 | 0 |
| Illes Balears | 67 | 72.9 | 90.9 | 4 | 71.6 | 0 | 0 |
| Galicia | 313 | 67.2 | 94.2 | 33 | 56.9 | 0 | 0 |
| Melilla | 1 | 71.8 | 71.8 | 0 | 0.0 | 0 | 0 |

### Aragón

Aragón tiene 731 municipios, la mayoría pueblos muy pequeños y sin capacidad libre en la red
cercana, así que su nota **media** es baja. Pero la media de una comunidad no dice dónde poner un CPD:
lo que cuenta son sus mejores sitios. El corredor de Zaragoza saca notas entre las más altas de España
(el mejor municipio aragonés está en el puesto 82 de 8.135) y es donde se concentran
los proyectos en cartera.

| Mejores municipios de Aragón | Nota | Veredicto |
|---|---|---|
| Cuarte de Huerva | 99.0 | viable |
| Pinseque | 98.8 | viable |
| Utebo | 98.4 | viable |
| La Joyosa | 98.3 | viable |
| Zaragoza | 98.2 | viable con condiciones |
| Cadrete | 97.5 | viable |
| María de Huerva | 97.1 | viable |
| Sobradiel | 96.7 | viable con condiciones |
| Figueruelas | 96.5 | viable |
| La Puebla de Alfindén | 96.1 | viable |

| Municipios aragoneses con CPD o en cartera | Nota | Veredicto | MW en cartera |
|---|---|---|---|
| San Mateo de Gállego | 74.1 | viable | 886 |
| Calatorao | 85.7 | viable | 650 |
| Zaragoza | 98.2 | viable con condiciones | 400 |
| Villamayor de Gállego | 79.7 | viable | 350 |
| Villanueva de Gállego | 92.4 | viable | 300 |
| Escatrón | 55.1 | no viable | 300 |
| La Puebla de Híjar | 51.0 | no viable | 100 |
| Magallón | 63.7 | viable | 0 |
| Huesca/Uesca | 90.1 | no viable | 0 |
| El Burgo de Ebro | 94.5 | viable | 0 |

## 7. Sensibilidad a los pesos

Los pesos oficiales (`V.PESOS`) no se han ajustado a estos resultados: esto es un análisis de
sensibilidad. Los repartos alternativos se fijaron antes de calcularlos y no cambian la fórmula;
«regulación con bloque propio» es una hipótesis, no un cambio del modelo.

| Escenario | Pesos | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 | Aragón en top 100 / 200 / 500 |
|---|---|---|---|---|---|
| actual | pesos oficiales (V.PESOS) | 0.874 | 0.792 | 94.0 | 2 / 5 / 13 |
| energia_3_modelo_05 | energía 3, modelo 0,5 | 0.852 | 0.792 | 96.6 | 4 / 8 / 19 |
| clima_075 | clima 0,75 | 0.883 | 0.803 | 94.0 | 5 / 7 / 14 |
| combinado | clima 0,75, energía 3, modelo 0,5 | 0.864 | 0.805 | 99.3 | 6 / 12 / 18 |
| propuesta_externa | reparto propuesto desde fuera del equipo (modelo 0) | 0.801 | 0.75 | 80.0 | 7 / 15 / 26 |
| regulacion_bloque_propio | hipótesis: la puntuación regulatoria sale de «coste» y es un bloque propio de peso 1 (no es un cambio del modelo) | 0.868 | 0.814 | 98.0 | 8 / 13 / 24 |

Intervalo de confianza al 95 % del ROC-AUC de cartera con los pesos actuales: **0.736 - 0.847** (bootstrap, 1000 remuestreos, semilla 178). Con solo 31 municipios en cartera, diferencias de 0,01-0,02 entre escenarios son ruido.

Los 10 primeros (por nota bruta) en cada escenario:

| Escenario | Top 10 |
|---|---|
| actual | Derio, Santa Cruz de Bezana, Santander, El Astillero, Amorebieta-Etxano, Torrelavega, Polanco, Santurtzi, Terrassa, Leioa |
| energia_3_modelo_05 | El Astillero, Villagonzalo Pedernales, Burgos, Santa Cruz de Bezana, Villalbilla de Burgos, Torrelavega, Santander, Polanco, Derio, Amorebieta-Etxano |
| clima_075 | Santa Cruz de Bezana, Santander, El Astillero, Derio, Terrassa, Torrelavega, Polanco, Piélagos, Amorebieta-Etxano, Viladecavalls |
| combinado | El Astillero, Santa Cruz de Bezana, Torrelavega, Polanco, Santander, Villagonzalo Pedernales, Burgos, Villalbilla de Burgos, Piélagos, Derio |
| propuesta_externa | Burgos, San Mamés de Burgos, Villalbilla de Burgos, Buniel, Villagonzalo Pedernales, Albillos, Tardajos, Boecillo, Sotragero, Quintanilla Vivar |
| regulacion_bloque_propio | Santa Cruz de Bezana, Santander, El Astillero, Torrelavega, Polanco, Piélagos, Camargo, Miengo, Medio Cudeyo, Terrassa |

**Lectura.** Los pesos oficiales no se han ajustado a estos resultados; es un análisis de sensibilidad. El ROC-AUC de cartera de 5 de 5 escenarios alternativos cae dentro del intervalo de confianza del actual, así que el resultado es estable; el ROC-AUC con CPD operativos va de 0.801 a 0.883 y el escenario con menos MW en cartera con nota ≥ 60 es propuesta_externa (80.0 %). Aragón, con más peso a la energía, sube (5 → 8 en el top 200); con la regulación como bloque propio, sube (5 → 13 en el top 200); y con menos peso al clima, sube (5 → 7 en el top 200): es decir, baja cuanto más se prioriza el clima fresco. La puntuación regulatoria ya sale de la rúbrica con fuentes oficiales (docs/viabilidad/rubrica_regulacion.md); darle un bloque propio cambiaría la estructura de la fórmula, así que se queda como hipótesis y no se adopta.
