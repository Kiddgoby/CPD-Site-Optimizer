# Índice territorial y simulación de proyectos

En la web elige la potencia IT, eficiencia, carga media, refrigeración,
prioridad y ámbito. En Streamlit abre **Recomendaciones** y pulsa **Calcular
escenario**. Se pueden consultar los descartes y comparar dos municipios.

## Ordenación

1. Cada indicador se expresa como percentil favorable entre municipios de
   España con dato, con empates promediados. La energía premia la capacidad
   cercana y la generación sin emisiones. Agua, clima, conectividad, riesgo
   y coste usan los indicadores definidos en `src/models/escenarios.py`.
2. El criterio es la media de sus indicadores. Si falta uno queda sin nota.
   El índice suma las contribuciones de los criterios disponibles. Los pesos
   son iguales en el modo equilibrado y el criterio prioritario cuenta el
   doble. Se reescalan los pesos disponibles y se muestra su cobertura.
3. En el ámbito elegido solo reciben puesto los municipios con capacidad
   histórica suficiente en un nudo a ≤ 50 km, con el mínimo de generación
   sin emisiones solicitado y con algún criterio evaluable. El INE resuelve
   empates. La generación sin emisiones se mide en la comunidad autónoma.
4. El índice y el puesto de referencia se muestran por separado. El índice
   experto no aplica la penalización del clasificador original por saturación.
   Ambos son herramientas de cribado territorial.

## Cálculos y procedencia

- Potencia eléctrica máxima (MW) = potencia IT × PUE.
- Energía anual (MWh) = potencia máxima × carga media × 8.760 h.
- Agua anual (m³) = energía IT (MWh) × WUE (L/kWh IT). Los valores de WUE
  0,2 (aire), 1,8 (evaporativa) y 0,1 (líquida) son supuestos de la beta.
- Electricidad anual (€) = energía anual × precio (€/MWh). Por defecto se
  usa el precio spot de REE ponderado por horas de hasta los doce últimos
  meses completos disponibles.
- Emisiones anuales (t) = energía anual × factor de generación de la
  comunidad (kg CO₂/MWh) ÷ 1.000, con la estimación histórica de Gold.
- Obra y suelo son estimaciones orientativas con los supuestos de la beta
  (7–12 M€/MW según el tipo, 1.500 m²/MW y valor tasado territorial). No hay
  estimación de financiación, ingresos ni retorno.

El exportador incorpora de forma opcional `prevision_precio_electricidad.parquet`
y `prevision_factor_emision.parquet` de Gold, en el formato común por comunidad
de [previsiones por comunidad](19_previsiones_por_comunidad.md). Cada municipio
usa la previsión de su comunidad; si no hay, la de España, y si tampoco, el
histórico. Se requieren doce meses consecutivos y válidos. La demanda nacional
de diez años se muestra por separado en GWh/mes.

## Casos de prueba

- **Burgos (09059) y Salamanca (37274)**. A 20 MW IT y PUE 1,3, la potencia
  máxima es 26 MW y los márgenes de Gold son +440 y +27 MW. A 50 MW IT,
  Salamanca queda en −12 MW y sin puesto. Selecciona Castilla y León para
  encontrarlos en el selector de comparación.
- **Refrigeración**. A 20 MW IT, 75 % de carga y PUE 1,3, la energía anual
  es 170.820 MWh. El agua pasa de 26.280 a 236.520 m³/año al elegir
  evaporativa en lugar de aire, con los mismos supuestos eléctricos.
- **Fuentes**. Comprueba que cada factor indica su procedencia y que la
  ausencia de una previsión anual válida activa el histórico correspondiente.

La [comparación con CatBoost](comparacion/indice_catboost.md) mide cuántos
proyectos en cartera aparecen entre los 50 primeros municipios con el
mismo filtro territorial de la aplicación.
