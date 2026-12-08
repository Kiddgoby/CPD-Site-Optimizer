# Comprobaciones de la fórmula de viabilidad

Generado con `python -m src.models.comprobar_viabilidad`. Nada de lo que se compara aquí
(CPD que existen o están en cartera) se usó para puntuar.

## 1-2. CPD que existen y CPD en cartera

| | Fórmula | Ordenar por población |
|---|---|---|
| ROC-AUC, municipios con CPD operativo | 0.876 | 0.954 |
| ROC-AUC, municipios con CPD en cartera | 0.789 | 0.812 |

- Municipios con CPD operativo con nota ≥ 60: **95.2 %** (de todos los municipios: 40.1 %).
- MW en cartera que están en municipios con nota ≥ 60: **92.6 %**.
- Veredicto para el CPD de referencia (20 MW IT, aire):

| Grupo | viable | con condiciones | no viable |
|---|---|---|---|
| operativo | 65.5 % | 19.0 % | 15.5 % |
| cartera | 51.6 % | 22.6 % | 25.8 % |
| todos | 27.5 % | 38.8 % | 33.6 % |

## 3. Pesos al azar

200 pruebas cambiando cada peso entre la mitad y una vez y media:

- Correlación de Spearman con la fórmula original: media 0.982, mínima 0.937.
- De los 100 mejores municipios se mantienen de media 81.0 (mínimo 61).
- ROC-AUC con CPD operativo entre 0.815 y 0.902.

Los pesos importan poco: el resultado depende sobre todo de los datos, no de cómo se repartan los pesos.

## 4. Quitar cada bloque

| Sin el bloque | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 |
|---|---|---|---|
| (fórmula completa) | 0.876 | 0.789 | 92.6 |
| Energía | 0.871 | 0.763 | 92.6 |
| Agua | 0.9 | 0.773 | 91.4 |
| Refrigeración y clima | 0.891 | 0.805 | 92.8 |
| Conectividad | 0.853 | 0.8 | 94.0 |
| Riesgo natural | 0.878 | 0.781 | 94.1 |
| Suelo, coste y logística | 0.871 | 0.776 | 92.6 |
| Población, formación y empleo | 0.856 | 0.772 | 92.6 |
| Economía local | 0.865 | 0.782 | 92.6 |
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
| Aragón | 731 | 35.3 | 71.4 | 14 | 8.6 | 2986 | 2586 |
| Extremadura | 388 | 42.1 | 71.2 | 1 | 19.3 | 1034 | 1034 |
| Cataluña | 947 | 73.5 | 96.3 | 163 | 30.6 | 839 | 839 |
| Castilla-La Mancha | 919 | 33.5 | 71.0 | 4 | 14.8 | 732 | 692 |
| Comunidad de Madrid | 179 | 66.8 | 89.1 | 0 | 43.6 | 727 | 727 |
| Cantabria | 102 | 83.5 | 99.4 | 47 | 85.3 | 500 | 500 |
| Andalucía | 785 | 36.7 | 79.4 | 6 | 7.6 | 310 | 300 |
| Región de Murcia | 45 | 54.1 | 81.3 | 0 | 6.7 | 140 | 140 |
| Principado de Asturias | 78 | 51.8 | 94.6 | 9 | 38.5 | 100 | 0 |
| País Vasco | 252 | 90.8 | 99.4 | 121 | 98.0 | 80 | 80 |
| Castilla y León | 2251 | 42.4 | 80.5 | 68 | 22.0 | 6 | 6 |
| Comunitat Valenciana | 542 | 55.6 | 85.1 | 3 | 36.7 | 5 | 5 |
| Canarias | 88 | 55.9 | 80.5 | 0 | 42.0 | 0 | 0 |
| Ceuta | 1 | 73.1 | 73.1 | 0 | 0.0 | 0 | 0 |
| Comunidad Foral de Navarra | 272 | 69.4 | 90.6 | 14 | 46.3 | 0 | 0 |
| La Rioja | 174 | 61.2 | 92.9 | 15 | 54.0 | 0 | 0 |
| Illes Balears | 67 | 73.7 | 91.5 | 4 | 70.1 | 0 | 0 |
| Galicia | 313 | 65.9 | 93.8 | 31 | 55.3 | 0 | 0 |
| Melilla | 1 | 72.6 | 72.6 | 0 | 0.0 | 0 | 0 |

### Aragón

Aragón tiene 731 municipios, la mayoría pueblos muy pequeños y sin capacidad libre en la red
cercana, así que su nota **media** es baja. Pero la media de una comunidad no dice dónde poner un CPD:
lo que cuenta son sus mejores sitios. El corredor de Zaragoza saca notas entre las más altas de España
(el mejor municipio aragonés está en el puesto 68 de 8.135) y es donde se concentran
los proyectos en cartera.

| Mejores municipios de Aragón | Nota | Veredicto |
|---|---|---|
| Cuarte de Huerva | 99.2 | viable |
| Pinseque | 98.9 | viable |
| Utebo | 98.4 | viable |
| La Joyosa | 98.3 | viable |
| Zaragoza | 98.3 | viable con condiciones |
| Cadrete | 97.9 | viable |
| María de Huerva | 97.4 | viable |
| Sobradiel | 96.8 | viable con condiciones |
| Figueruelas | 96.8 | viable |
| La Puebla de Alfindén | 96.3 | viable |

| Municipios aragoneses con CPD o en cartera | Nota | Veredicto | MW en cartera |
|---|---|---|---|
| San Mateo de Gállego | 71.9 | viable | 886 |
| Calatorao | 83.4 | viable | 650 |
| Zaragoza | 98.3 | viable con condiciones | 400 |
| Villamayor de Gállego | 77.8 | viable | 350 |
| Villanueva de Gállego | 94.3 | viable | 300 |
| Escatrón | 55.4 | no viable | 300 |
| La Puebla de Híjar | 47.2 | no viable | 100 |
| Magallón | 62.4 | viable | 0 |
| Huesca/Uesca | 90.3 | no viable | 0 |
| El Burgo de Ebro | 93.5 | viable | 0 |
