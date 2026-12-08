# Vista de cliente

La vista calcula un escenario con los datos municipales publicados desde Gold. Elige un
ámbito, pulsa **Buscar ubicación** y cambia de municipio en la columna de
resultados. El [índice y el simulador](../../docs/08_indice_simulacion.md)
usan el mismo motor que Streamlit. El mapa centra el municipio y muestra los nudos eléctricos y CPD
a 50 km al llegar al apartado correspondiente. Pulsa un punto para consultar
el nombre y la capacidad del nudo o el estado del CPD. Las puntuaciones por criterio
quedan vacías si el modelo de origen solo proporciona un índice global.

## Puesta en marcha

Para iniciar juntos la web y el Dashboard, ejecuta `python -m src.arrancar`
desde la raíz. Para abrir solo la web:

```powershell
python -m src.warehouse.export_resultados
python -m src.web_cliente.servidor
```

Abre http://localhost:8765. El exportador requiere `dash_municipios.parquet`,
`dash_nudos.parquet`, `dash_cpd.parquet` y `ranking_municipios.parquet` en Gold.
Puedes pasar otro ranking con `--ranking ruta/al/ranking.parquet`. El mapa
requiere internet para las teselas. Sin token usa MapLibre y OpenFreeMap;
para usar Mapbox configura `js/config.local.js` con
`export default { mapboxToken: "pk.tu_token_publico" };`.

## Contrato de resultados v1

El exportador publica `datos/resultados.json`, que también lee la pestaña
**Recomendaciones** de Streamlit. Cada fila tiene el INE de cinco dígitos, nombre,
ubicación, puesto, índice 0–100, puntuaciones opcionales y hechos por criterio.
La raíz contiene la versión del contrato, el identificador del modelo, los
nombres y unidades de los indicadores, las capas del mapa y las previsiones
disponibles con su ámbito y unidad. Si solo se aporta una puntuación CatBoost,
se publica su percentil y se ordena por la puntuación original. Una previsión
nacional puede consultarse como contexto en todos los municipios. Los datos
que falten aparecen como «Sin dato». El marcador señala el centro municipal.

## Idioma y modo oscuro

- Botón **EN/ES** junto a «Describe tu proyecto». La web se escribe en español y, en inglés,
  `js/idioma.js` traduce el texto ya pintado (también el que llega del servidor) con el
  diccionario de `js/ingles.js`: frases exactas, frases con cifras (`PATRONES`) y trozos sueltos.
  Al cambiar de idioma se recarga la página y se vuelve al proyecto y al municipio que había abiertos.
  Si se añade un texto nuevo en español, hay que añadir su traducción en `js/ingles.js`.
- Botón **luna/sol**: modo oscuro. Los colores son variables CSS (`:root` y `:root[data-tema="oscuro"]`
  en `css/estilos.css`); el mapa cambia a un estilo oscuro. Si no se ha elegido, sigue al sistema.
- Las dos elecciones se guardan en el navegador (`localStorage`).
