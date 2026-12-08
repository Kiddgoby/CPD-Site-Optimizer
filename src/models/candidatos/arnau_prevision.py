"""
Candidatos de Arnau: los modelos de previsión F1-F5 de la rama arnau-modelos
(src/models/prevision.py), adaptados a la prueba común.

El modelo es el suyo: gradient boosting sobre el mes respecto a la media del
último año (en logaritmo) y previsión recursiva, con las mismas variables y los
mismos hiperparámetros que eligió en su validación cruzada (docs/modelo/
metricas_prevision.json de su rama). Cambia solo el protocolo, para que se mida
como los demás: la prueba reentrena con todo lo que recibe (60 % para
validar, 80 % para probar) en vez de usar siempre el modelo del 60 %, y no se
calculan las bandas p10-p90. La variante de la electricidad con el gas como
variable exterior no está: aquí va la propia.

F1 (demanda) entra en la tarea `demanda` que ya existe. F2-F5 son tareas nuevas
(precio_mensual, co2, gas, agua) que leen los ficheros de su ETL
(python -m src.etl.series_modelos, en su rama). Mientras esos ficheros no
existan, la prueba lo apunta como "sin datos" y sigue con el resto.

F6 (clima) en su rama se ajusta en los 150 puntos de NASA POWER a la vez. Aquí
se aplica la misma idea a la serie media de España, que es lo que miden las
tareas `temperatura` y `calor_extremo`: base = climatología de cada mes +
tendencia lineal anual (las dos con lo que recibe el modelo) y gradient
boosting sobre la anomalía respecto a esa base, recursivo. La base sola entra
también como referencia sin modelo (`climatologia_tendencia`), que es la que
usa su rama para decidir si el modelo compensa.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from config.settings import PROCESSED_DIR
from src.models.comparar import _refs_mensuales

AUTOR = "Arnau"
SEMILLA = 178
MIN_HISTORIA = 24
MARGEN_NIVEL = np.log(2)          # la previsión no sale del rango de la historia ×/÷ 2
CONFINAMIENTO = ("2020-03-01", "2020-05-01")


def _params(lr, hojas, minimo):
    return dict(learning_rate=lr, max_leaf_nodes=hojas, min_samples_leaf=minimo, l2_regularization=1.0, max_iter=300)


def _fila(L, t, mes, atip):
    """Variables del mes t con la historia en logaritmo L[0..t-1], todas relativas a la media del último año."""
    m = np.mean(L[t - 12:t])
    return [mes, L[t - 1] - m, L[t - 2] - m, L[t - 3] - m, L[t - 12] - m, L[t - 11] - m,
            m - np.mean(L[t - 24:t - 12]), atip]


def gradient_boosting(params, atipicos=None):
    def predecir(historia, h):
        if (historia <= 0).any():
            raise ValueError("hay valores <= 0, no se puede usar el logaritmo")
        if len(historia) < MIN_HISTORIA + 12:
            raise ValueError(f"historia demasiado corta ({len(historia)} meses)")
        idx = historia.index.append(pd.date_range(historia.index[-1], periods=h + 1, freq="MS")[1:])
        atip = (np.zeros(len(idx)) if not atipicos else ((idx >= atipicos[0]) & (idx <= atipicos[1])).astype(float))
        L = np.concatenate([np.log(historia.to_numpy(float)), np.full(h, np.nan)])
        n = len(historia)
        X = np.array([_fila(L, t, idx[t].month, atip[t]) for t in range(MIN_HISTORIA, n)], float)
        y = np.array([L[t] - np.mean(L[t - 12:t]) for t in range(MIN_HISTORIA, n)], float)
        modelo = HistGradientBoostingRegressor(random_state=SEMILLA, categorical_features=[0], **params).fit(X, y)
        piso, techo = L[:n].min() - MARGEN_NIVEL, L[:n].max() + MARGEN_NIVEL
        for t in range(n, n + h):
            r = float(np.clip(modelo.predict(np.array([_fila(L, t, idx[t].month, atip[t])]))[0], y.min(), y.max()))
            L[t] = np.clip(np.mean(L[t - 12:t]) + r, piso, techo)      # cada mes previsto alimenta al siguiente
        return np.exp(L[n:])
    return predecir


# ---------------------------------------------------------------- F6 clima
PARAMS_CLIMA = dict(learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40, l2_regularization=1.0,
                    max_iter=300)   # los que eligió su validación para temperatura y días de más de 35 °C


def _base_clima(historia, idx):
    """Climatología de cada mes + tendencia lineal de las medias anuales (años completos de la historia)."""
    meses = historia.index.month
    clim = historia.groupby(meses).mean().reindex(range(1, 13)).to_numpy()
    anual = historia.groupby(historia.index.year).agg(["mean", "size"])
    anual = anual[anual["size"] == 12]["mean"]
    t = anual.index.to_numpy(float)
    tc = t - t.mean()
    pendiente = float((anual.to_numpy() - anual.mean()) @ tc / (tc @ tc)) if len(t) > 2 else 0.0
    return clim[idx.month - 1] + pendiente * (idx.year.to_numpy() - t.mean())


def climatologia_tendencia(historia, h):
    idx = pd.date_range(historia.index[-1], periods=h + 1, freq="MS")[1:]
    return _base_clima(historia, idx)


def _fila_clima(A, t, mes, clim_mes):
    return [mes, clim_mes, A[t - 1], A[t - 2], A[t - 3], A[t - 12], np.mean(A[t - 12:t])]


def gradient_boosting_clima(params=PARAMS_CLIMA):
    def predecir(historia, h):
        idx = historia.index.append(pd.date_range(historia.index[-1], periods=h + 1, freq="MS")[1:])
        base = _base_clima(historia, idx)
        clim = historia.groupby(historia.index.month).mean().reindex(range(1, 13)).to_numpy()
        n = len(historia)
        A = np.concatenate([historia.to_numpy(float) - base[:n], np.full(h, np.nan)])
        X = np.array([_fila_clima(A, t, idx[t].month, clim[idx[t].month - 1]) for t in range(12, n)], float)
        y = A[12:n]
        modelo = HistGradientBoostingRegressor(random_state=SEMILLA, categorical_features=[0], **params).fit(X, y)
        for t in range(n, n + h):
            A[t] = modelo.predict(np.array([_fila_clima(A, t, idx[t].month, clim[idx[t].month - 1])]))[0]
        return base[n:] + A[n:]
    return predecir


def _serie_silver(fichero, columna, nombre):
    def cargar():
        d = pd.read_parquet(PROCESSED_DIR / fichero)
        s = d.assign(mes=pd.to_datetime(d["mes"])).set_index("mes")[columna].sort_index().asfreq("MS")
        s = s.interpolate(limit=2)
        if s.isna().any():
            raise ValueError(f"{fichero}: huecos de más de 2 meses")
        return s.rename(nombre)
    return cargar


def _tarea(nombre, fichero, columna, descripcion, unidad):
    return {"tipo": "serie", "cargar": _serie_silver(fichero, columna, nombre), "descripcion": descripcion,
            "unidad": unidad, "no_negativa": True, "referencias": _refs_mensuales()}


TAREAS = {
    "precio_mensual": _tarea("precio", "serie_precio_electricidad.parquet", "precio_eur_mwh",
                             "Precio medio mensual de la electricidad (mercado spot, REE)", "€/MWh"),
    "co2": _tarea("co2", "serie_co2_electricidad.parquet", "factor_kgco2_mwh",
                  "Emisiones de la generación eléctrica", "kg CO2/MWh"),
    "gas": _tarea("gas", "serie_gas.parquet", "precio_eur_mwh", "Precio del gas (MIBGAS-ES)", "€/MWh"),
    "agua": _tarea("agua", "serie_agua_ipc.parquet", "ipc_agua", "Precio del agua de red (IPC, 2021 = 100)", "índice"),
}

CANDIDATOS = [
    {"tarea": "demanda", "nombre": "gradient_boosting",
     "predecir": gradient_boosting(_params(0.1, 7, 10), CONFINAMIENTO),
     "descripcion": "Gradient boosting sobre el mes respecto a la media del último año, recursivo (F1)"},
    {"tarea": "precio_mensual", "nombre": "gradient_boosting", "predecir": gradient_boosting(_params(0.03, 15, 5)),
     "descripcion": "Gradient boosting recursivo (F2, sin el gas como variable exterior)"},
    {"tarea": "co2", "nombre": "gradient_boosting", "predecir": gradient_boosting(_params(0.1, 7, 10)),
     "descripcion": "Gradient boosting recursivo (F3)"},
    {"tarea": "gas", "nombre": "gradient_boosting", "predecir": gradient_boosting(_params(0.1, 15, 5)),
     "descripcion": "Gradient boosting recursivo (F5)"},
    {"tarea": "agua", "nombre": "gradient_boosting", "predecir": gradient_boosting(_params(0.1, 15, 5)),
     "descripcion": "Gradient boosting recursivo (F4)"},
]
for _t, _var in (("temperatura", "temperatura media"), ("calor_extremo", "días de más de 35 °C")):
    CANDIDATOS += [
        {"tarea": _t, "nombre": "gradient_boosting_clima", "predecir": gradient_boosting_clima(),
         "descripcion": f"Gradient boosting sobre la anomalía respecto a climatología + tendencia (F6, {_var})"},
        {"tarea": _t, "nombre": "climatologia_tendencia", "predecir": climatologia_tendencia, "sin_modelo": True,
         "descripcion": "Media de cada mes + tendencia lineal anual (la referencia de F6)"},
    ]
