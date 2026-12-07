"""
Candidatos de Arnau: el clasificador de viabilidad de la fase 4
(src/models/clasificador.py) con la interfaz de la prueba común. Va una
configuración por familia, la que su búsqueda eligió en validación; la
referencia "ordenar por población" ya la pone la prueba.
"""
from sklearn.base import clone

from src.models import clasificador

AUTOR = "Arnau"

ELEGIDOS = {                       # familia -> hiperparámetros elegidos en validación (docs/07_modelo_viabilidad.md)
    "logistica": {"C": 0.01},
    "random_forest": {"min_samples_leaf": 10, "max_depth": None},
    "gradient_boosting": {"learning_rate": 0.1, "min_samples_leaf": 50},
}
DESCRIPCION = {
    "logistica": "Regresión logística con pesos de clase (C = 0,01)",
    "random_forest": "Random Forest de 500 árboles con pesos de clase (hoja mínima 10)",
    "gradient_boosting": "Gradient boosting con pesos de clase (ritmo 0,1, hoja mínima 50)",
}


def _modelo(familia):
    def puntuar(X_train, y_train, X_eval):
        pipe = next(p for f, h, p in clasificador.candidatos() if f == familia and h == ELEGIDOS[familia])
        return clasificador.prob(clone(pipe).fit(X_train, y_train), X_eval)
    return puntuar


CANDIDATOS = [{"tarea": "viabilidad", "nombre": f, "predecir": _modelo(f), "descripcion": DESCRIPCION[f]}
              for f in ELEGIDOS]
