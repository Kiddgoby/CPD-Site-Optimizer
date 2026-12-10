# Instalación, despliegue local y mantenimiento

## Instalación

Se ha usado Python 3.12. Hace falta Python 3.11 o superior, porque `requirements.txt` pide scikit-learn 1.8 o superior: con la 1.6 y la 1.7 las validaciones cruzadas salen distintas. En VS Code abre la raíz del repositorio y selecciona
el intérprete de `.venv`. Desde PowerShell ejecuta:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

En Linux o macOS usa `source .venv/bin/activate`. Para entrenar o evaluar el
candidato CatBoost instala también `requirements-catboost.txt`. Desde una
instalación sin datos, sigue las secciones Bronze, Silver y Gold del
[README](../README.md); las descargas pueden necesitar red, una clave AEMET
opcional y [ficheros manuales](01_origen_datos.md). Para una demo puedes
usar una copia coherente de los Parquet `dash_*.parquet` en `data/gold`.

## Despliegue local

```powershell
python -m src.arrancar
```

Abre la web en `http://127.0.0.1:8765` y el Dashboard en
`http://127.0.0.1:8501`. Desde la misma terminal, Ctrl+C detiene ambos. Si
los puertos están ocupados, usa `--puerto-web` y `--puerto-dashboard`.
`python -m src.arrancar --comprobar` publica los resultados, espera una
respuesta de ambos servicios y los detiene. La web y Streamlit escuchan
en la interfaz local. El mapa requiere conexión con su proveedor de teselas.

El arranque usa `ranking_municipios.parquet` cuando existe. En su ausencia
publica una referencia por población; el índice del escenario se calcula
siempre sobre los indicadores Gold. Con `--ranking ruta/al/ranking.parquet`
puedes usar una salida compatible de otra ejecución. Para habilitar la
serie de demanda de diez años, prepara su Parquet con
`python -m src.models.demanda_yixin --corte 2026-10` o usa
`--prevision-demanda ruta/a/la/prevision.parquet`.

## Mantenimiento y diagnóstico

1. Conserva una copia de la instantánea Gold utilizada en la demo. Actualiza
   Bronze y Silver según las instrucciones de cada fuente, reconstruye
   DuckDB y ejecuta `python -m src.warehouse.export_gold`.
2. Regenera las salidas de modelo que uses y reinicia ambos servicios para
   publicar el nuevo JSON. Comprueba los últimos periodos de REE y que Gold
   y el ranking contienen los mismos INE.
3. Si falta un Parquet, el comando indica qué vistas necesita. Si falla el
   mapa, revisa la conexión con el proveedor y consulta entretanto los
   indicadores de la ficha. Para los casos de aceptación, usa el
   [guion de demo](16_pruebas_demo.md).

El despliegue se ha probado en el entorno local del proyecto. La
instalación desde cero en otro equipo y un despliegue público quedan
pendientes de validación.
