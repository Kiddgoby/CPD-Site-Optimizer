# Comprobaciones de la fórmula de viabilidad

Generado con `python -m src.models.comprobar_viabilidad`. Nada de lo que se compara aquí
(CPD que existen o están en cartera) se usó para puntuar.

## 1-2. CPD que existen y CPD en cartera

| | Fórmula | Ordenar por población |
|---|---|---|
| ROC-AUC, municipios con CPD operativo | 0.876 | 0.954 |
| ROC-AUC, municipios con CPD en cartera | 0.789 | 0.812 |

- Municipios con CPD operativo con nota ≥ 60: **95.2 %** (de todos los municipios: 40.1 %).
- MW en cartera que están en municipios con nota ≥ 60: **94.0 %**.
- Veredicto para el CPD de referencia (20 MW IT, aire):

| Grupo | viable | con condiciones | no viable |
|---|---|---|---|
| operativo | 65.5 % | 19.0 % | 15.5 % |
| cartera | 51.6 % | 22.6 % | 25.8 % |
| todos | 27.5 % | 38.9 % | 33.6 % |

## 3. Pesos al azar

200 pruebas cambiando cada peso entre la mitad y una vez y media:

- Correlación de Spearman con la fórmula original: media 0.981, mínima 0.935.
- De los 100 mejores municipios se mantienen de media 81.2 (mínimo 63).
- ROC-AUC con CPD operativo entre 0.816 y 0.902.

Los pesos importan poco: el resultado depende sobre todo de los datos, no de cómo se repartan los pesos.

## 4. Quitar cada bloque

| Sin el bloque | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 |
|---|---|---|---|
| (fórmula completa) | 0.876 | 0.789 | 94.0 |
| Energía | 0.871 | 0.764 | 94.0 |
| Agua | 0.9 | 0.773 | 88.7 |
| Refrigeración y clima | 0.891 | 0.805 | 92.8 |
| Conectividad | 0.853 | 0.799 | 94.0 |
| Riesgo natural | 0.878 | 0.781 | 94.1 |
| Suelo, coste y logística | 0.872 | 0.776 | 94.0 |
| Población, formación y empleo | 0.857 | 0.773 | 94.0 |
| Economía local | 0.866 | 0.782 | 94.0 |
| Patrón de los CPD existentes (CatBoost) | 0.831 | 0.779 | 99.3 |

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
| Aragón | 731 | 35.8 | 73.3 | 13 | 9.4 | 2986 | 2586 |
| Extremadura | 388 | 39.5 | 69.0 | 1 | 15.2 | 1034 | 1034 |
| Cataluña | 947 | 73.7 | 96.3 | 165 | 30.8 | 839 | 839 |
| Castilla-La Mancha | 919 | 34.7 | 73.1 | 4 | 16.3 | 732 | 692 |
| Comunidad de Madrid | 179 | 66.7 | 89.2 | 0 | 44.7 | 727 | 727 |
| Cantabria | 102 | 83.3 | 99.4 | 44 | 86.3 | 500 | 500 |
| Andalucía | 785 | 37.6 | 80.6 | 8 | 8.2 | 310 | 300 |
| Región de Murcia | 45 | 54.0 | 81.5 | 0 | 6.7 | 140 | 140 |
| Principado de Asturias | 78 | 51.8 | 94.6 | 9 | 38.5 | 100 | 100 |
| País Vasco | 252 | 90.9 | 99.4 | 126 | 97.6 | 80 | 80 |
| Castilla y León | 2251 | 41.7 | 79.9 | 61 | 21.2 | 6 | 6 |
| Comunitat Valenciana | 542 | 55.9 | 85.3 | 4 | 36.9 | 5 | 5 |
| Canarias | 88 | 56.6 | 80.8 | 0 | 45.5 | 0 | 0 |
| Ceuta | 1 | 76.5 | 76.5 | 0 | 0.0 | 0 | 0 |
| Comunidad Foral de Navarra | 272 | 68.9 | 90.7 | 14 | 45.2 | 0 | 0 |
| La Rioja | 174 | 61.0 | 92.5 | 15 | 53.4 | 0 | 0 |
| Illes Balears | 67 | 73.4 | 91.4 | 4 | 71.6 | 0 | 0 |
| Galicia | 313 | 65.8 | 94.0 | 32 | 55.6 | 0 | 0 |
| Melilla | 1 | 72.7 | 72.7 | 0 | 0.0 | 0 | 0 |

### Aragón

Aragón tiene 731 municipios, la mayoría pueblos muy pequeños y sin capacidad libre en la red
cercana, así que su nota **media** es baja. Pero la media de una comunidad no dice dónde poner un CPD:
lo que cuenta son sus mejores sitios. El corredor de Zaragoza saca notas entre las más altas de España
(el mejor municipio aragonés está en el puesto 73 de 8.135) y es donde se concentran
los proyectos en cartera.

| Mejores municipios de Aragón | Nota | Veredicto |
|---|---|---|
| Cuarte de Huerva | 99.1 | viable |
| Pinseque | 99.0 | viable |
| Utebo | 98.6 | viable |
| La Joyosa | 98.5 | viable |
| Zaragoza | 98.4 | viable con condiciones |
| María de Huerva | 97.6 | viable |
| Cadrete | 97.1 | viable |
| Sobradiel | 96.9 | viable con condiciones |
| Figueruelas | 96.5 | viable |
| La Puebla de Alfindén | 95.7 | viable |

| Municipios aragoneses con CPD o en cartera | Nota | Veredicto | MW en cartera |
|---|---|---|---|
| San Mateo de Gállego | 71.5 | viable | 886 |
| Calatorao | 85.8 | viable | 650 |
| Zaragoza | 98.4 | viable con condiciones | 400 |
| Villamayor de Gállego | 75.5 | viable | 350 |
| Villanueva de Gállego | 92.9 | viable | 300 |
| Escatrón | 54.4 | no viable | 300 |
| La Puebla de Híjar | 51.7 | no viable | 100 |
| Magallón | 63.2 | viable | 0 |
| Huesca/Uesca | 90.4 | no viable | 0 |
| El Burgo de Ebro | 93.5 | viable | 0 |

## 7. Sensibilidad a los pesos

Los pesos oficiales (`V.PESOS`) no se han ajustado a estos resultados: esto es un análisis de
sensibilidad. Los repartos alternativos se fijaron antes de calcularlos y no cambian la fórmula;
«regulación con bloque propio» es una hipótesis, no un cambio del modelo.

| Escenario | Pesos | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 | Aragón en top 100 / 200 / 500 |
|---|---|---|---|---|---|
| actual | pesos oficiales (V.PESOS) | 0.876 | 0.789 | 94.0 | 2 / 6 / 13 |
| energia_3_modelo_05 | energía 3, modelo 0,5 | 0.854 | 0.79 | 96.6 | 5 / 9 / 19 |
| clima_075 | clima 0,75 | 0.885 | 0.799 | 94.0 | 5 / 8 / 13 |
| combinado | clima 0,75, energía 3, modelo 0,5 | 0.866 | 0.804 | 99.3 | 6 / 13 / 18 |
| propuesta_externa | reparto propuesto desde fuera del equipo (modelo 0) | 0.801 | 0.747 | 80.0 | 9 / 16 / 27 |
| regulacion_bloque_propio | hipótesis: la puntuación regulatoria sale de «coste» y es un bloque propio de peso 1 (no es un cambio del modelo) | 0.888 | 0.822 | 98.1 | 14 / 21 / 32 |

Intervalo de confianza al 95 % del ROC-AUC de cartera con los pesos actuales: **0.731 - 0.845** (bootstrap, 1000 remuestreos, semilla 178). Con solo 31 municipios en cartera, diferencias de 0,01-0,02 entre escenarios son ruido.

Los 10 primeros (por nota bruta) en cada escenario:

| Escenario | Top 10 |
|---|---|
| actual | Derio, Santa Cruz de Bezana, Santander, Amorebieta-Etxano, El Astillero, Santurtzi, Leioa, Burgos, Lemoa, Villagonzalo Pedernales |
| energia_3_modelo_05 | Villagonzalo Pedernales, Burgos, Villalbilla de Burgos, El Astillero, Santa Cruz de Bezana, Derio, Amorebieta-Etxano, Torrelavega, Santander, Polanco |
| clima_075 | Derio, Santa Cruz de Bezana, Terrassa, Santander, El Astillero, Amorebieta-Etxano, Torrelavega, Polanco, Santurtzi, Leioa |
| combinado | El Astillero, Santa Cruz de Bezana, Villagonzalo Pedernales, Burgos, Torrelavega, Villalbilla de Burgos, Polanco, Santander, Derio, Amorebieta-Etxano |
| propuesta_externa | Burgos, San Mamés de Burgos, Villalbilla de Burgos, Buniel, Villagonzalo Pedernales, Albillos, Tardajos, Boecillo, Sotragero, Quintanilla Vivar |
| regulacion_bloque_propio | Cuarte de Huerva, Pinseque, Derio, Utebo, La Joyosa, Zaragoza, Santa Cruz de Bezana, Santander, Amorebieta-Etxano, El Astillero |

**Lectura.** Los pesos oficiales no se han ajustado a estos resultados; es un análisis de sensibilidad. El ROC-AUC de cartera de 5 de 5 escenarios alternativos cae dentro del intervalo de confianza del actual, así que el resultado es estable; el ROC-AUC con CPD operativos va de 0.801 a 0.888 y el escenario con menos MW en cartera con nota ≥ 60 es propuesta_externa (80.0 %). Aragón, con más peso a la energía, sube (6 → 9 en el top 200); con la regulación como bloque propio, sube (6 → 21 en el top 200); y con menos peso al clima, sube (6 → 8 en el top 200): es decir, baja cuanto más se prioriza el clima fresco. El escenario de regulación se apoya en la puntuación regulatoria de `data/reference/regulacion_ccaa.csv`, que hoy es provisional (criterio del equipo), así que no se adopta.
