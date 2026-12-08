"""Candidatos de Yixin con los mismos bloques que el resto del equipo."""
from src.models.demanda_yixin import sarima

AUTOR = "Yixin"


def catboost(X_train, y_train, X_eval):
    """Reentrena la configuración publicada con las variables de la prueba común."""
    from src.models.catboost_yixin import _ajustar, _puntuacion

    modelo = _ajustar(X_train, y_train, {"depth": 4, "auto_class_weights": None})
    return _puntuacion(modelo, X_eval)


CANDIDATOS = [
    {"tarea": "viabilidad", "nombre": "catboost", "predecir": catboost,
     "descripcion": "CatBoost de profundidad 4 y 400 iteraciones; usa las variables comunes."},
    {"tarea": "demanda", "nombre": "sarima_log", "predecir": sarima,
     "descripcion": "SARIMA (1,0,1)(0,1,1)[12] sobre el logaritmo de la demanda mensual."},
]
