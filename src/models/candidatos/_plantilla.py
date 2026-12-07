"""
Plantilla de candidatos. Cópiala como src/models/candidatos/<tu_nombre>.py y
rellénala; después: python -m src.models.comparar --autor <TuNombre>

No hace falta que hagas modelos de todas las tareas, ni de las mismas que los
demás. Cada tarea se compara contra sus referencias sin modelo aunque solo haya
un candidato.

Tareas que ya existen (python -m src.models.comparar --listar):
  temperatura, lluvia, calor_extremo, humedad, demanda  -> serie mensual
  precio                                                 -> serie diaria
  poblacion                                              -> panel (municipios x años)
  viabilidad                                             -> clasificación de municipios

Qué tiene que hacer tu función según el tipo de tarea:

  serie:  predecir(historia, horizonte) -> array de `horizonte` valores
          historia es una pd.Series con índice de fechas (frecuencia MS o D).
          Si pones un tercer parámetro (contexto), recibes:
            contexto["fechas_futuras"]  fechas que tienes que predecir
            contexto["serie"]("temperatura")  otra serie, cortada en la misma fecha
          (así puedes usar la temperatura para predecir la demanda sin hacer trampa).

  panel:  predecir(H, horizonte) -> array (filas x horizonte)
          H es un np.ndarray filas x años (cada fila un municipio).

  clasificacion: predecir(X_train, y_train, X_eval) -> una puntuación por fila de X_eval
          (cuanto más alta, más probable que tenga CPD). X son las variables de
          features_modelo.parquet sin las columnas con fuga (split.py).

Reglas: entrena SOLO con lo que recibes (la prueba se encarga de no darte el
futuro) y no leas la serie entera por tu cuenta, o la comparación deja de ser justa.
"""
import numpy as np

AUTOR = "TuNombre"


def mi_media_movil(historia, horizonte):
    """Ejemplo: media de los 6 últimos valores."""
    return np.full(horizonte, historia.to_numpy()[-6:].mean())


CANDIDATOS = [
    {"tarea": "demanda", "nombre": "media_movil_6", "predecir": mi_media_movil,
     "descripcion": "Media de los 6 últimos meses", "sin_modelo": True},
]

# Opcional: una tarea nueva que no exista todavía. Entra en la comparación con
# las mismas reglas (60/20/20 en orden) y con referencias por defecto.
# def cargar_mi_serie():
#     import pandas as pd
#     ...
#     return serie  # pd.Series con índice de fechas
#
# TAREAS = {
#     "mi_tarea": {"tipo": "serie", "cargar": cargar_mi_serie,
#                  "descripcion": "Qué es", "unidad": "kWh"},
# }
