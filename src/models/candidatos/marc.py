"""
Candidatos de Marc: los modelos del forecasting a 10 años (rama marc-forecasting),
escritos con la interfaz de la prueba común. Las referencias sin modelo
(media de cada mes, media de 30 días, crecimiento medio...) ya las pone la
prueba para todos, así que aquí solo van los modelos.
"""
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

AUTOR = "Marc"
CONFINAMIENTO = ("2020-03-01", "2020-05-01")   # meses atípicos de demanda
AMORTIGUACION = 0.8


def _futuras(s, h):
    return pd.date_range(s.index[-1], periods=h + 1, freq=s.index.freq or pd.infer_freq(s.index))[1:]


def regresion_tendencia(semanal=False, atipicos=None):
    """Regresión lineal: tendencia + mes (+ día de la semana) (+ marca de meses atípicos)."""
    def f(s, h):
        idx = s.index.append(_futuras(s, h))
        x = pd.DataFrame({f"m{k}": (idx.month == k).astype(float) for k in range(2, 13)}, index=idx)
        if semanal:
            for k in range(1, 7):
                x[f"d{k}"] = (idx.dayofweek == k).astype(float)
        x["t"] = np.arange(len(idx), dtype=float)
        if atipicos:
            x["atipico"] = ((idx >= atipicos[0]) & (idx <= atipicos[1])).astype(float)
        n = len(s)
        return LinearRegression().fit(x.iloc[:n], s.to_numpy()).predict(x.iloc[n:])
    return f


def holt_winters(m):
    def f(s, h):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = ExponentialSmoothing(s.to_numpy(), trend="add", damped_trend=True, seasonal="add",
                                       seasonal_periods=m, initialization_method="estimated").fit()
        return fit.forecast(h)
    return f


def sarima(m):
    """SARIMA (0,1,1)(0,1,1)m, el modelo 'airline'."""
    def f(s, h):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = SARIMAX(s.to_numpy(), order=(0, 1, 1), seasonal_order=(0, 1, 1, m)).fit(disp=False)
        return fit.forecast(h)
    return f


def _pendiente(H):
    t = np.arange(H.shape[1], dtype=float)
    tc = t - t.mean()
    b = (H - H.mean(axis=1, keepdims=True)) @ tc / (tc @ tc)
    return H.mean(axis=1) - b * t.mean(), b


def pob_tendencia_lineal(H, h):
    a, b = _pendiente(H)
    t = np.arange(H.shape[1], H.shape[1] + h, dtype=float)
    return np.clip(a[:, None] + b[:, None] * t[None, :], 0, None)


def pob_tendencia_amortiguada(H, h):
    _, b = _pendiente(H[:, -5:])
    pesos = np.cumsum(AMORTIGUACION ** np.arange(1, h + 1))
    return np.clip(H[:, -1:] + b[:, None] * pesos[None, :], 0, None)


def pob_regresion_global(H, h):
    """Un solo modelo para todos los municipios: crecimiento del año siguiente a partir de los 3 anteriores."""
    L = np.log(np.clip(H, 1, None))
    g = np.diff(L, axis=1)
    if g.shape[1] < 4:
        return np.repeat(H[:, -1:], h, axis=1)
    X = np.concatenate([g[:, k:k + 3] for k in range(g.shape[1] - 3)])
    y = np.concatenate([g[:, k + 3] for k in range(g.shape[1] - 3)])
    reg = LinearRegression().fit(X, y)
    ult, ventana, out = L[:, -1].copy(), g[:, -3:].copy(), []
    for _ in range(h):
        sig = reg.predict(ventana)
        ult = ult + sig
        out.append(np.exp(ult))
        ventana = np.column_stack([ventana[:, 1:], sig])
    return np.column_stack(out)


def _mensuales(tarea, atipicos=None):
    extra = " + meses atípicos (confinamiento)" if atipicos else ""
    return [
        {"tarea": tarea, "nombre": "regresion_tendencia", "predecir": regresion_tendencia(atipicos=atipicos),
         "descripcion": "Regresión lineal: tendencia + mes" + extra},
        {"tarea": tarea, "nombre": "holt_winters", "predecir": holt_winters(12),
         "descripcion": "Holt-Winters aditivo con tendencia amortiguada"},
        {"tarea": tarea, "nombre": "sarima", "predecir": sarima(12), "descripcion": "SARIMA (0,1,1)(0,1,1)12"},
    ]


CANDIDATOS = (
    _mensuales("temperatura") + _mensuales("lluvia") + _mensuales("calor_extremo") + _mensuales("humedad")
    + _mensuales("demanda", CONFINAMIENTO)
    + [
        {"tarea": "precio", "nombre": "regresion_calendario", "predecir": regresion_tendencia(semanal=True),
         "descripcion": "Regresión lineal: tendencia + mes + día de la semana"},
        {"tarea": "precio", "nombre": "holt_winters_semanal", "predecir": holt_winters(7),
         "descripcion": "Holt-Winters semanal con tendencia amortiguada"},
        {"tarea": "poblacion", "nombre": "tendencia_lineal", "predecir": pob_tendencia_lineal,
         "descripcion": "Recta por mínimos cuadrados en cada municipio"},
        {"tarea": "poblacion", "nombre": "tendencia_amortiguada", "predecir": pob_tendencia_amortiguada,
         "descripcion": f"Pendiente de los 5 últimos años, amortiguada (φ = {AMORTIGUACION})"},
        {"tarea": "poblacion", "nombre": "regresion_global", "predecir": pob_regresion_global,
         "descripcion": "Regresión común a todos los municipios: crecimiento según los 3 años anteriores"},
    ]
)
