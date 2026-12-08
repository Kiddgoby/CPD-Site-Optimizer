# Guion de pruebas y demostración

Prepara el entorno con el [manual de despliegue](14_instalacion_despliegue.md)
y usa la misma instantánea Gold durante toda la grabación.

| Caso | Acciones en la demo | Resultado esperado |
| --- | --- | --- |
| Arranque | Ejecuta `python -m src.arrancar` y abre ambas direcciones. | Web y Dashboard listos. La web permite enviar un proyecto y Streamlit abre Recomendaciones. |
| Municipio real | Elige Castilla y León, 20 MW IT, 75 % de carga y PUE 1,3. Cambia de Burgos (09059) a Salamanca (37274). | Cambian el centro en el mapa y los indicadores de la ficha. La potencia máxima es 26 MW y los márgenes de la instantánea son +440 y +27 MW. |
| Capacidad insuficiente | Sube a 50 MW IT, actualiza y vuelve a elegir Salamanca. | Potencia máxima 65 MW, margen −12 MW y sin puesto en el escenario. |
| Prioridad y refrigeración | Cambia de prioridad de energía a agua y luego de aire a evaporativa. | Se duplica el peso previsto de agua. Con 20 MW IT y los parámetros anteriores el uso anual de agua pasa de 26.280 a 236.520 m³, y la energía se queda en 170.820 MWh. |
| Respaldo histórico | Abre la simulación con el Gold de la demo, sin tablas de previsión de precio o emisiones. | El cálculo muestra precio spot histórico y el factor territorial histórico de Gold. |
| Contexto nacional | Publica el Parquet de previsión nacional y abre su panel en Recomendaciones. | Se ven 120 meses de previsión en GWh/mes. El margen sigue expresado en MW. |

## Evidencias previas a la grabación

- El exportador se probó con 8.135 municipios y los dos rankings locales.
- Se comprobó el caso Burgos/Salamanca con el API y el respaldo histórico.
  Los tests de escenario cubren cambios de prioridad, valores ausentes y
  el uso de una previsión anual seguida de respaldo histórico.
- Se comprobó el arranque conjunto y el cambio de municipio en Chrome con
  MapLibre. En Streamlit se compararon los dos municipios a 50 MW y se abrió
  el panel de previsión.
- La [prueba común](comparacion/evaluacion_yixin.md) publica los resultados
  de los candidatos y referencias en los mismos bloques.

La grabación final se realiza después de fijar la instantánea y probar el
mapa desde el equipo que se utilizará para presentar.
