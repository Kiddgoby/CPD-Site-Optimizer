"""
Fase 5: forecasting de temperatura, precio de la electricidad y demanda eléctrica.

Regla del proyecto: si algo se puede hacer sin modelo, no se hace modelo.
Para cada serie se comparan referencias SIN modelo (repetir el año o la semana
anterior, la media de cada mes...) con modelos de series temporales, y un
modelo solo se usa si en validación mejora el RMSE de la mejor referencia en
al menos un MEJORA_MINIMA (5 %). Si no, se usa la referencia.

Partición temporal 60/20/20 (sin barajar: el futuro nunca entra en el
entrenamiento):
- 60 % más antiguo: entrenamiento.
- 20 % siguiente: validación (aquí se elige el método).
- 20 % más reciente: prueba (se mira UNA vez, con el método ya elegido y
  reentrenado con entrenamiento + validación).
Cada bloque se predice entero de una vez (horizonte = longitud del bloque),
porque lo que interesa al proyecto es el largo plazo, no el día siguiente.

Métricas (las de la clase de forecasting): MAE, MSE, RMSE, MAPE y R².

Series:
1. Temperatura media mensual de España (media de los 150 puntos de NASA
   POWER, 1996-2025). Proyección 2026-2035 y, punto a punto, el
   calentamiento previsto y los días de free cooling que se pierden
   (municipio -> punto más cercano).
2. Precio medio diario de la electricidad (spot, REE, desde 2024). Con tres
   años de datos no se puede proyectar a 10 años con un modelo: se da la
   previsión de los próximos 12 meses y, para 2027-2035, escenarios sin modelo
   (percentiles del precio mensual observado).
3. Demanda eléctrica mensual de España (REE, desde 2014). Proyección a 10
   años y escenario con los CPD en cartera (planificados y en construcción)
   funcionando, total y por comunidad.
4. Lluvia, días de calor extremo (máxima > 35 ºC) y humedad media mensual de
   España, igual que la temperatura, con su valor anual proyectado por municipio.
5. Población de cada municipio (8.135 series anuales, 2015-2025): 60/20/20 en
   años (7/2/2) y proyección a 2035. Métodos sin modelo (último valor,
   crecimiento medio) frente a tendencias por municipio y una regresión común.

Salidas:
- data/gold/forecast_clima_mensual.parquet (temperatura, lluvia, calor y humedad)
- data/gold/forecast_poblacion_municipio.parquet
- data/gold/forecast_clima_municipio.parquet
- data/gold/forecast_precio.parquet
- data/gold/forecast_demanda_mensual.parquet
- data/gold/forecast_demanda_ccaa.parquet
- docs/forecasting/metricas.json, docs/08_forecasting.md y docs/img/forecasting/*.png

Uso: python -m src.models.forecasting
"""
from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from config.settings import PROCESSED_DIR, ROOT_DIR, WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CLIMA = PROCESSED_DIR / "clima_mensual_puntos.parquet"
PRECIO = PROCESSED_DIR / "precio_diario.parquet"
DEMANDA = PROCESSED_DIR / "ree_demanda_mensual.parquet"
DEMANDA_CCAA = PROCESSED_DIR / "ree_ccaa_anual.parquet"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
FEATURES = WAREHOUSE_DIR / "features.parquet"

POBLACION = PROCESSED_DIR / "municipio_poblacion_serie.parquet"

SALIDA_CLIMA = WAREHOUSE_DIR / "forecast_clima_mensual.parquet"
SALIDA_CLIMA_MUN = WAREHOUSE_DIR / "forecast_clima_municipio.parquet"
SALIDA_PRECIO = WAREHOUSE_DIR / "forecast_precio.parquet"
SALIDA_DEMANDA = WAREHOUSE_DIR / "forecast_demanda_mensual.parquet"
SALIDA_DEMANDA_CCAA = WAREHOUSE_DIR / "forecast_demanda_ccaa.parquet"
SALIDA_POBLACION = WAREHOUSE_DIR / "forecast_poblacion_municipio.parquet"
METRICAS = ROOT_DIR / "docs" / "forecasting" / "metricas.json"
INFORME = ROOT_DIR / "docs" / "08_forecasting.md"
FIGURAS = ROOT_DIR / "docs" / "img" / "forecasting"

REPARTO = (0.6, 0.2, 0.2)
MEJORA_MINIMA = 0.05          # un modelo tiene que bajar el RMSE de la referencia al menos un 5 %
ANIOS_PROYECCION = 10
FACTOR_CARGA_CPD = 0.7        # supuesto: un CPD consume de media el 70 % de su potencia
RAMPA_CPD = (2027, 2031)      # supuesto: la cartera entra en servicio poco a poco entre estos años
TIPO_PRECIO = "spot"
CONFINAMIENTO = ("2020-03-01", "2020-05-01")  # meses atípicos de demanda
# Variables de clima que se pronostican además de la temperatura:
# columna -> (título, unidad, cómo se resume el año por municipio, no puede ser negativa)
CLIMA_EXTRA = {
    "precipitacion_mm": ("Lluvia mensual de España", "mm", "sum", True),
    "dias_calor_extremo": ("Días de calor extremo (máxima > 35 °C) al mes", "días", "sum", True),
    "humedad_media_pct": ("Humedad relativa media mensual", "%", "mean", False),
}
AMORTIGUACION = 0.8           # tendencia amortiguada de la población (cada año pesa un 80 % del anterior)


def _redondear(df: pd.DataFrame, d: int) -> pd.DataFrame:
    return df.round({c: d for c in df.select_dtypes("number").columns})


# ------------------------------------------------------------------ métricas y partición
def metricas(y, yhat) -> dict:
    """MAE, MSE, RMSE, MAPE (%) y R² de una predicción, y el sesgo (error medio, predicho - real)."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    e = y - yhat
    mse = float(np.mean(e ** 2))
    no_cero = np.abs(y) > 1e-9
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return {"mae": float(np.mean(np.abs(e))), "mse": mse, "rmse": float(np.sqrt(mse)),
            "mape": float(100 * np.mean(np.abs(e[no_cero] / y[no_cero]))) if no_cero.any() else float("nan"),
            "r2": float(1 - np.sum(e ** 2) / ss_tot) if ss_tot > 0 else float("nan"),
            "sesgo": float(np.mean(-e))}


def particion_temporal(n: int, reparto=REPARTO) -> tuple[slice, slice, slice]:
    """Índices de entrenamiento, validación y prueba, en orden temporal (60/20/20)."""
    if n < 10:
        raise DataValidationError(f"Serie demasiado corta para 60/20/20: {n} puntos")
    n_train = int(round(reparto[0] * n))
    n_val = int(round(reparto[1] * n))
    return slice(0, n_train), slice(n_train, n_train + n_val), slice(n_train + n_val, n)


# ------------------------------------------------------------------ métodos
@dataclass
class Metodo:
    nombre: str
    sin_modelo: bool
    predecir: Callable[[pd.Series, int], np.ndarray]   # (historia, horizonte) -> predicción
    descripcion: str


def _fechas_futuras(s: pd.Series, h: int) -> pd.DatetimeIndex:
    return pd.date_range(s.index[-1], periods=h + 1, freq=s.index.freq or pd.infer_freq(s.index))[1:]


def ingenuo_estacional(m: int) -> Callable:
    def f(s: pd.Series, h: int) -> np.ndarray:
        ultimo = s.to_numpy()[-m:]
        return np.resize(ultimo, h)          # repite el último ciclo
    return f


def media_estacional(m: int, ciclos: int | None = None) -> Callable:
    """Media de cada posición del ciclo (cada mes, cada día de la semana)."""
    def f(s: pd.Series, h: int) -> np.ndarray:
        v = s.to_numpy()
        pos = np.arange(len(v)) % m
        if ciclos:
            v, pos = v[-ciclos * m:], pos[-ciclos * m:]
        medias = pd.Series(v).groupby(pos).mean()
        fut = (np.arange(len(s), len(s) + h)) % m
        return medias.reindex(fut).to_numpy()
    return f


def media_movil(ventana: int) -> Callable:
    def f(s: pd.Series, h: int) -> np.ndarray:
        return np.full(h, s.to_numpy()[-ventana:].mean())
    return f


def _calendario(idx: pd.DatetimeIndex, semanal: bool) -> pd.DataFrame:
    x = pd.DataFrame(index=idx)
    for k in range(2, 13):
        x[f"m{k}"] = (idx.month == k).astype(float)
    if semanal:
        for k in range(1, 7):
            x[f"d{k}"] = (idx.dayofweek == k).astype(float)
    return x


def regresion_tendencia(semanal: bool = False, atipicos: tuple[str, str] | None = None) -> Callable:
    """Regresión lineal: tendencia + mes (+ día de la semana) (+ marca de meses atípicos)."""
    def f(s: pd.Series, h: int) -> np.ndarray:
        fut = _fechas_futuras(s, h)
        idx = s.index.append(fut)
        x = _calendario(idx, semanal)
        x["t"] = np.arange(len(idx), dtype=float)
        if atipicos:
            x["atipico"] = ((idx >= atipicos[0]) & (idx <= atipicos[1])).astype(float)
        n = len(s)
        reg = LinearRegression().fit(x.iloc[:n], s.to_numpy())
        return reg.predict(x.iloc[n:])
    return f


def holt_winters(m: int) -> Callable:
    def f(s: pd.Series, h: int) -> np.ndarray:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = ExponentialSmoothing(s.to_numpy(), trend="add", damped_trend=True, seasonal="add",
                                       seasonal_periods=m, initialization_method="estimated").fit()
        return fit.forecast(h)
    return f


def sarima(m: int) -> Callable:
    """SARIMA (0,1,1)(0,1,1)m, el modelo 'airline' clásico."""
    def f(s: pd.Series, h: int) -> np.ndarray:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = SARIMAX(s.to_numpy(), order=(0, 1, 1), seasonal_order=(0, 1, 1, m)).fit(disp=False)
        return fit.forecast(h)
    return f


# ------------------------------------------------------------------ evaluación
def elegir(filas: list[dict]) -> dict:
    """Mejor referencia sin modelo frente a mejor modelo, con la regla de MEJORA_MINIMA."""
    refs = [f for f in filas if f["sin_modelo"]]
    mods = [f for f in filas if not f["sin_modelo"]]
    ref = min(refs, key=lambda f: f["val"]["rmse"])
    if not mods:
        return {"elegido": ref["metodo"], "referencia": ref["metodo"], "mejora_pct": 0.0, "es_modelo": False}
    mod = min(mods, key=lambda f: f["val"]["rmse"])
    mejora = 1 - mod["val"]["rmse"] / ref["val"]["rmse"]
    usa_modelo = mejora >= MEJORA_MINIMA
    return {"elegido": mod["metodo"] if usa_modelo else ref["metodo"], "referencia": ref["metodo"],
            "mejor_modelo": mod["metodo"], "mejora_pct": round(100 * mejora, 2), "es_modelo": usa_modelo}


def evaluar(s: pd.Series, metodos: list[Metodo]) -> dict:
    """Entrena en el 60 %, elige en el 20 % de validación y prueba una vez en el último 20 %."""
    tr, va, te = particion_temporal(len(s))
    entrenamiento, validacion, prueba = s.iloc[tr], s.iloc[va], s.iloc[te]
    filas, pred_val = [], {}
    for m in metodos:
        p = m.predecir(entrenamiento, len(validacion))
        pred_val[m.nombre] = p
        filas.append({"metodo": m.nombre, "sin_modelo": m.sin_modelo, "descripcion": m.descripcion,
                      "val": metricas(validacion, p)})
    eleccion = elegir(filas)
    por_nombre = {m.nombre: m for m in metodos}
    hasta_val = s.iloc[: va.stop]
    pred_test = {}
    for nombre in {eleccion["elegido"], eleccion["referencia"]}:
        pred_test[nombre] = por_nombre[nombre].predecir(hasta_val, len(prueba))
    prueba_met = {n: metricas(prueba, p) for n, p in pred_test.items()}
    return {
        "bloques": {b: {"desde": str(x.index[0].date()), "hasta": str(x.index[-1].date()), "n": len(x)}
                    for b, x in (("entrenamiento", entrenamiento), ("validacion", validacion), ("prueba", prueba))},
        "candidatos": filas, "eleccion": eleccion, "prueba": prueba_met,
        "_pred_val": pd.DataFrame(pred_val, index=validacion.index),
        "_pred_test": pd.DataFrame(pred_test, index=prueba.index),
    }


def proyectar(s: pd.Series, metodo: Metodo, h: int, rmse_prueba: float) -> pd.DataFrame:
    """Proyección con el método elegido, entrenado con toda la serie, y banda de ±1,96·RMSE de prueba."""
    p = metodo.predecir(s, h)
    fut = _fechas_futuras(s, h)
    return pd.DataFrame({"fecha": fut, "prediccion": p, "inferior": p - 1.96 * rmse_prueba,
                         "superior": p + 1.96 * rmse_prueba})


# ------------------------------------------------------------------ series
def serie_clima(clima: pd.DataFrame, col: str = "temp_media_c") -> pd.Series:
    """Media mensual de los puntos de la rejilla (España)."""
    s = clima.groupby("mes")[col].mean()
    s.index = pd.DatetimeIndex(pd.to_datetime(s.index), freq="MS")
    return s.rename(col)


def serie_temperatura(clima: pd.DataFrame) -> pd.Series:
    return serie_clima(clima, "temp_media_c")


def no_negativos(metodos: list[Metodo]) -> list[Metodo]:
    """Recorta a 0 las predicciones de variables que no pueden ser negativas (lluvia, días)."""
    return [Metodo(m.nombre, m.sin_modelo, lambda s, h, f=m.predecir: np.clip(f(s, h), 0, None), m.descripcion)
            for m in metodos]


def metodos_mensuales(atipicos=None) -> list[Metodo]:
    return [
        Metodo("ingenuo_estacional", True, ingenuo_estacional(12), "Repite los 12 últimos meses"),
        Metodo("media_mensual", True, media_estacional(12), "Media histórica de cada mes"),
        Metodo("media_mensual_3a", True, media_estacional(12, ciclos=3), "Media de cada mes en los 3 últimos años"),
        Metodo("regresion_tendencia", False, regresion_tendencia(atipicos=atipicos),
               "Regresión lineal: tendencia + mes" + (" + meses atípicos" if atipicos else "")),
        Metodo("holt_winters", False, holt_winters(12), "Holt-Winters aditivo con tendencia amortiguada"),
        Metodo("sarima", False, sarima(12), "SARIMA (0,1,1)(0,1,1)12"),
    ]


def metodos_diarios() -> list[Metodo]:
    return [
        Metodo("ultimo_valor", True, media_movil(1), "El precio del último día"),
        Metodo("media_30_dias", True, media_movil(30), "Media de los últimos 30 días"),
        Metodo("ingenuo_semanal", True, ingenuo_estacional(7), "Repite la última semana"),
        Metodo("media_historica", True, media_movil(10 ** 6), "Media de todo el histórico"),
        Metodo("regresion_calendario", False, regresion_tendencia(semanal=True),
               "Regresión lineal: tendencia + mes + día de la semana"),
        Metodo("holt_winters_semanal", False, holt_winters(7), "Holt-Winters semanal con tendencia amortiguada"),
    ]


def cargar_demanda() -> pd.Series:
    d = pd.read_parquet(DEMANDA)
    s = d.assign(mes=pd.to_datetime(d["mes"])).set_index("mes")["demanda_mwh"].sort_index() / 1e3  # GWh
    s = quitar_mes_incompleto(s)
    s.index = pd.DatetimeIndex(s.index, freq="MS")
    return s.rename("demanda_gwh")


def quitar_mes_incompleto(s: pd.Series, umbral: float = 0.8) -> pd.Series:
    """Quita el último mes si es mucho menor que el mismo mes de años anteriores (mes en curso)."""
    ultimo = s.index[-1]
    mismos = s[(s.index.month == ultimo.month) & (s.index < ultimo)]
    if len(mismos) and s.iloc[-1] < umbral * mismos.min():
        log.info("Demanda: %s incompleto (%.0f GWh), se quita", ultimo.date(), s.iloc[-1])
        return s.iloc[:-1]
    return s


def cargar_precio() -> pd.Series:
    p = pd.read_parquet(PRECIO)
    p = p[p["tipo"] == TIPO_PRECIO].assign(fecha=lambda d: pd.to_datetime(d["fecha"]))
    s = p.set_index("fecha")["precio_medio"].sort_index()
    completo = pd.date_range(s.index.min(), s.index.max(), freq="D")
    huecos = len(completo) - len(s)
    s = s.reindex(completo).interpolate(limit=3)
    if s.isna().any():
        raise DataValidationError(f"precio_diario: {int(s.isna().sum())} días sin precio en huecos largos")
    if huecos:
        log.info("Precio: %d días sin dato rellenados por interpolación", huecos)
    s.index = pd.DatetimeIndex(s.index, freq="D")
    return s.rename("precio_eur_mwh")


# ------------------------------------------------------------------ figuras
def figura_serie(s: pd.Series, ev: dict, proy: pd.DataFrame | None, titulo: str, unidad: str, ruta,
                 desde: str | None = None) -> None:
    fig, ax = plt.subplots(figsize=(9, 4))
    hist = s if desde is None else s[s.index >= desde]
    ax.plot(hist.index, hist.to_numpy(), color="#333", lw=1, label="real")
    for nombre, colr in zip(ev["_pred_test"].columns, ("#d62828", "#2a6f97")):
        ax.plot(ev["_pred_test"].index, ev["_pred_test"][nombre], color=colr, lw=1.2, label=f"prueba: {nombre}")
    b = ev["bloques"]
    for bloque, col in (("validacion", "#fde68a"), ("prueba", "#fecaca")):
        ax.axvspan(pd.Timestamp(b[bloque]["desde"]), pd.Timestamp(b[bloque]["hasta"]), color=col, alpha=0.4,
                   label=bloque)
    if proy is not None:
        ax.plot(proy["fecha"], proy["prediccion"], color="#2a9d8f", lw=1.2, label="proyección")
        ax.fill_between(proy["fecha"], proy["inferior"], proy["superior"], color="#2a9d8f", alpha=0.15)
    ax.set_title(titulo)
    ax.set_ylabel(unidad)
    ax.legend(fontsize=7, ncol=3, loc="upper left")
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def figura_metodos(evs: dict, ruta) -> None:
    cols = min(4, len(evs))
    filas_fig = int(np.ceil(len(evs) / cols))
    fig, axes = plt.subplots(filas_fig, cols, figsize=(4.2 * cols, 3.4 * filas_fig))
    axes = np.atleast_1d(axes).ravel()
    for ax in axes[len(evs):]:
        ax.axis("off")
    for ax, (titulo, ev) in zip(axes, evs.items()):
        filas = sorted(ev["candidatos"], key=lambda f: f["val"]["rmse"])
        nombres = [f["metodo"] for f in filas]
        ax.barh(nombres[::-1], [f["val"]["rmse"] for f in filas][::-1],
                color=["#9ca3af" if f["sin_modelo"] else "#2a6f97" for f in filas][::-1])
        ax.set_title(f"{titulo}\nRMSE en validación (gris: sin modelo)", fontsize=9)
        ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def figura_ccaa(ccaa: pd.DataFrame, ruta) -> None:
    d = ccaa.sort_values("aumento_escenario_pct")
    fig, ax = plt.subplots(figsize=(7, 5.5))
    ax.barh(d["ccaa"], d["aumento_escenario_pct"], color="#d62828")
    ax.set_xlabel("% más de demanda eléctrica con la cartera de CPD en servicio")
    ax.set_title(f"Demanda de {RAMPA_CPD[1]}: escenario con CPD frente a la proyección base")
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def figura_poblacion(totales: pd.DataFrame, ruta) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for tipo, col in (("real", "#333"), ("proyeccion", "#2a9d8f")):
        d = totales[totales["tipo"] == tipo]
        ax.plot(d["anio"], d["poblacion"] / 1e6, marker="o", ms=3, color=col, label=tipo)
    ax.set_ylabel("millones de habitantes")
    ax.set_title("Población de los municipios (suma) y proyección")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


# ------------------------------------------------------------------ partes
def parte_temperatura(clima: pd.DataFrame) -> tuple[dict, pd.DataFrame, pd.DataFrame, Metodo]:
    s = serie_temperatura(clima)
    metodos = metodos_mensuales()
    ev = evaluar(s, metodos)
    metodo = {m.nombre: m for m in metodos}[ev["eleccion"]["elegido"]]
    rmse = ev["prueba"][metodo.nombre]["rmse"]
    proy = proyectar(s, metodo, 12 * ANIOS_PROYECCION, rmse)
    tabla = pd.concat([
        pd.DataFrame({"fecha": s.index, "temp_media_c": s.to_numpy(), "tipo": "real"}),
        proy.rename(columns={"prediccion": "temp_media_c"}).assign(tipo="proyeccion"),
    ], ignore_index=True).pipe(_redondear, 3)
    return ev, tabla, proy, metodo


def parte_clima(clima: pd.DataFrame, col: str) -> tuple[dict, pd.Series, pd.DataFrame, Metodo]:
    """Una variable de clima: evaluación 60/20/20 y proyección a 10 años."""
    s = serie_clima(clima, col)
    metodos = metodos_mensuales()
    if CLIMA_EXTRA.get(col, (None, None, None, False))[3]:
        metodos = no_negativos(metodos)
    ev = evaluar(s, metodos)
    metodo = {m.nombre: m for m in metodos}[ev["eleccion"]["elegido"]]
    proy = proyectar(s, metodo, 12 * ANIOS_PROYECCION, ev["prueba"][metodo.nombre]["rmse"])
    if CLIMA_EXTRA.get(col, (None, None, None, False))[3]:
        proy[["prediccion", "inferior"]] = proy[["prediccion", "inferior"]].clip(lower=0)
    return ev, s, proy, metodo


def proyeccion_puntos(clima: pd.DataFrame, col: str, metodo: Metodo, resumen: str) -> pd.DataFrame:
    """Valor anual actual (últimos 10 años) y proyectado (10 próximos) de una variable en cada punto."""
    filas = []
    for (lat, lon), d in clima.groupby(["lat", "lon"]):
        s = d.set_index(pd.DatetimeIndex(pd.to_datetime(d["mes"])))[col].asfreq("MS").interpolate(limit=2)
        if s.isna().any() or len(s) < 120:
            continue
        p = pd.Series(metodo.predecir(s, 12 * ANIOS_PROYECCION))
        ultimos = s.iloc[-12 * ANIOS_PROYECCION:]
        anual = (lambda v: v.sum() / ANIOS_PROYECCION) if resumen == "sum" else (lambda v: v.mean())
        filas.append({"lat": lat, "lon": lon, f"{col}_actual": float(anual(ultimos)),
                      f"{col}_proyectado": float(anual(p))})
    return pd.DataFrame(filas)


def clima_por_municipio(clima: pd.DataFrame, metodo: Metodo, geo: pd.DataFrame,
                        extra: dict[str, Metodo] | None = None) -> pd.DataFrame:
    """Calentamiento previsto en cada punto y días de free cooling que se pierden (sin otro modelo).
    Con `extra` añade el valor anual actual y proyectado de otras variables (lluvia, calor, humedad)."""
    filas = []
    for (lat, lon), d in clima.groupby(["lat", "lon"]):
        s = d.set_index(pd.DatetimeIndex(pd.to_datetime(d["mes"])))["temp_media_c"].asfreq("MS")
        if s.isna().any():
            s = s.interpolate(limit=2)
        if s.isna().any() or len(s) < 120:
            continue
        p = metodo.predecir(s, 12 * ANIOS_PROYECCION)
        ultimos = s.iloc[-12 * ANIOS_PROYECCION:]
        delta = float(np.mean(p) - ultimos.mean())
        anios = ultimos.index.year.nunique()
        dias = {k: d[f"dias_free_cooling_mas_{k}c" if k else "dias_free_cooling"].iloc[-12 * ANIOS_PROYECCION:].sum()
                / anios for k in (0, 1, 2, 3)}
        # días con free cooling si sube delta ºC: interpolación lineal entre 0, 1, 2 y 3 ºC
        futuro = float(np.interp(max(delta, 0), [0, 1, 2, 3], [dias[0], dias[1], dias[2], dias[3]]))
        filas.append({"lat": lat, "lon": lon, "temp_media_actual_c": ultimos.mean(),
                      "temp_media_proyectada_c": float(np.mean(p)), "calentamiento_c": delta,
                      "dias_free_cooling_actual": dias[0], "dias_free_cooling_proyectados": futuro})
    puntos = pd.DataFrame(filas)
    for col, m in (extra or {}).items():
        puntos = puntos.merge(proyeccion_puntos(clima, col, m, CLIMA_EXTRA[col][2]), on=["lat", "lon"], how="left")
    lat_m, lon_m = np.radians(geo["lat"].to_numpy())[:, None], np.radians(geo["lon"].to_numpy())[:, None]
    lat_p, lon_p = np.radians(puntos["lat"].to_numpy())[None, :], np.radians(puntos["lon"].to_numpy())[None, :]
    a = np.sin((lat_p - lat_m) / 2) ** 2 + np.cos(lat_m) * np.cos(lat_p) * np.sin((lon_p - lon_m) / 2) ** 2
    cerca = np.argmin(2 * 6371 * np.arcsin(np.sqrt(a)), axis=1)
    out = pd.concat([geo[["ine"]].reset_index(drop=True), puntos.iloc[cerca].drop(columns=["lat", "lon"])
                     .reset_index(drop=True)], axis=1)
    out["pct_free_cooling_actual"] = 100 * out["dias_free_cooling_actual"] / 365
    out["pct_free_cooling_proyectado"] = 100 * out["dias_free_cooling_proyectados"] / 365
    return out.round(3)


# ------------------------------------------------------------------ población (8.135 series anuales)
@dataclass
class MetodoPanel:
    nombre: str
    sin_modelo: bool
    predecir: Callable[[np.ndarray, int], np.ndarray]   # (historia [municipios x años], horizonte) -> [m x h]
    descripcion: str


def _cagr(H: np.ndarray, anios: int) -> np.ndarray:
    ini, fin = H[:, -anios - 1], H[:, -1]
    g = np.where(ini > 0, (fin / np.where(ini > 0, ini, 1)) ** (1 / anios), 1.0)
    return np.nan_to_num(g, nan=1.0, posinf=1.0)


def pob_ultimo(H, h):
    return np.repeat(H[:, -1:], h, axis=1)


def pob_crecimiento(anios: int | None):
    def f(H, h):
        g = _cagr(H, (H.shape[1] - 1) if anios is None else anios)
        return H[:, -1:] * g[:, None] ** np.arange(1, h + 1)[None, :]
    return f


def _pendiente(H: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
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
    g = np.diff(L, axis=1)                                 # crecimientos anuales (log)
    if g.shape[1] < 4:
        return pob_ultimo(H, h)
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


def metodos_poblacion() -> list[MetodoPanel]:
    return [
        MetodoPanel("ultimo_valor", True, pob_ultimo, "La población del último año"),
        MetodoPanel("crecimiento_medio", True, pob_crecimiento(None), "Crecimiento anual medio de todo el histórico"),
        MetodoPanel("crecimiento_3a", True, pob_crecimiento(3), "Crecimiento anual medio de los 3 últimos años"),
        MetodoPanel("tendencia_lineal", False, pob_tendencia_lineal, "Recta por mínimos cuadrados en cada municipio"),
        MetodoPanel("tendencia_amortiguada", False, pob_tendencia_amortiguada,
                    f"Pendiente de los 5 últimos años, amortiguada (φ = {AMORTIGUACION})"),
        MetodoPanel("regresion_global", False, pob_regresion_global,
                    "Regresión común a todos los municipios: crecimiento según los 3 años anteriores"),
    ]


def cargar_poblacion() -> pd.DataFrame:
    p = pd.read_parquet(POBLACION)
    w = p.pivot_table(index="ine", columns="anio", values="poblacion").astype(float)
    w = w.interpolate(axis=1, limit_area="inside").bfill(axis=1, limit=2)
    fuera = int(w.isna().any(axis=1).sum())
    if fuera:
        log.info("Población: %d municipios sin serie completa se quedan fuera del forecasting", fuera)
    w = w.dropna()
    w.index = w.index.astype(str)
    return w


def evaluar_panel(P: pd.DataFrame, metodos: list[MetodoPanel]) -> dict:
    """60/20/20 en años: se entrena con los primeros, se valida con los siguientes y se prueba con los últimos."""
    anios = list(P.columns)
    tr, va, te = particion_temporal(len(anios))
    H = P.to_numpy()
    filas, por_nombre = [], {m.nombre: m for m in metodos}
    for m in metodos:
        pred = m.predecir(H[:, tr], va.stop - va.start)
        filas.append({"metodo": m.nombre, "sin_modelo": m.sin_modelo, "descripcion": m.descripcion,
                      "val": metricas(H[:, va].ravel(), pred.ravel())})
    eleccion = elegir(filas)
    prueba = {}
    for n in {eleccion["elegido"], eleccion["referencia"]}:
        pred = por_nombre[n].predecir(H[:, : va.stop], te.stop - te.start)
        prueba[n] = metricas(H[:, te].ravel(), pred.ravel())
        prueba[n]["total_real"] = float(H[:, te].sum(axis=0)[-1])
        prueba[n]["total_predicho"] = float(pred.sum(axis=0)[-1])
    return {"bloques": {b: {"desde": str(anios[x][0]), "hasta": str(anios[x][-1]), "n": len(anios[x])}
                        for b, x in (("entrenamiento", tr), ("validacion", va), ("prueba", te))},
            "municipios": int(len(P)), "candidatos": filas, "eleccion": eleccion, "prueba": prueba}


def parte_poblacion() -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    P = cargar_poblacion()
    metodos = metodos_poblacion()
    ev = evaluar_panel(P, metodos)
    metodo = {m.nombre: m for m in metodos}[ev["eleccion"]["elegido"]]
    fut = metodo.predecir(P.to_numpy(), ANIOS_PROYECCION)
    ultimo = int(P.columns[-1])
    anios_fut = list(range(ultimo + 1, ultimo + ANIOS_PROYECCION + 1))
    F = pd.DataFrame(fut, index=P.index, columns=anios_fut)
    out = pd.DataFrame({"ine": P.index, f"poblacion_{ultimo}": P[ultimo].to_numpy(),
                        f"poblacion_{ultimo + 5}": F[ultimo + 5].to_numpy(),
                        f"poblacion_{anios_fut[-1]}": F[anios_fut[-1]].to_numpy()})
    out["variacion_pct"] = 100 * (out[f"poblacion_{anios_fut[-1]}"] / out[f"poblacion_{ultimo}"].replace(0, np.nan) - 1)
    out["metodo"] = metodo.nombre
    totales = pd.DataFrame({"anio": list(P.columns) + anios_fut,
                            "poblacion": list(P.sum().to_numpy()) + list(F.sum().to_numpy()),
                            "tipo": ["real"] * P.shape[1] + ["proyeccion"] * len(anios_fut)})
    ev["totales"] = {int(a): round(float(v)) for a, v in zip(totales["anio"], totales["poblacion"])}
    return ev, out.round(2), totales


def parte_precio() -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    s = cargar_precio()
    metodos = metodos_diarios()
    ev = evaluar(s, metodos)
    metodo = {m.nombre: m for m in metodos}[ev["eleccion"]["elegido"]]
    proy = proyectar(s, metodo, 365, ev["prueba"][metodo.nombre]["rmse"])
    mensual = s.resample("MS").mean()
    q = mensual.quantile([0.1, 0.5, 0.9])
    escenarios = pd.DataFrame({"anio": range(proy["fecha"].dt.year.max() + 1,
                                              proy["fecha"].dt.year.max() + ANIOS_PROYECCION),
                               "precio_bajo": q[0.1], "precio_medio": q[0.5], "precio_alto": q[0.9]})
    tabla = pd.concat([
        pd.DataFrame({"fecha": s.index, "precio_eur_mwh": s.to_numpy(), "tipo": "real"}),
        proy.rename(columns={"prediccion": "precio_eur_mwh"}).assign(tipo="prevision_12_meses"),
    ], ignore_index=True).pipe(_redondear, 3)
    return ev, tabla, escenarios.round(2)


def parte_demanda() -> tuple[dict, pd.DataFrame, pd.DataFrame, dict]:
    s = cargar_demanda()
    metodos = metodos_mensuales(atipicos=CONFINAMIENTO)
    ev = evaluar(s, metodos)
    metodo = {m.nombre: m for m in metodos}[ev["eleccion"]["elegido"]]
    h = (pd.Timestamp(f"{s.index[-1].year + ANIOS_PROYECCION}-12-01").to_period("M")
         - s.index[-1].to_period("M")).n
    proy = proyectar(s, metodo, h, ev["prueba"][metodo.nombre]["rmse"])

    # escenario: CPD en cartera entrando en servicio entre RAMPA_CPD[0] y RAMPA_CPD[1]
    vista = pd.read_parquet(FEATURES, columns=["ccaa", "mw_cpd_cartera", "mw_cpd_operativos"])
    mw_cartera = float(vista["mw_cpd_cartera"].sum())
    anio = proy["fecha"].dt.year
    rampa = ((anio - RAMPA_CPD[0] + 1) / (RAMPA_CPD[1] - RAMPA_CPD[0] + 1)).clip(0, 1)
    gwh_mes_cpd = mw_cartera * FACTOR_CARGA_CPD * proy["fecha"].dt.days_in_month * 24 / 1e3
    proy["escenario_cpd"] = proy["prediccion"] + rampa * gwh_mes_cpd
    tabla = pd.concat([
        pd.DataFrame({"fecha": s.index, "demanda_gwh": s.to_numpy(), "tipo": "real"}),
        proy.rename(columns={"prediccion": "demanda_gwh"}).assign(tipo="proyeccion"),
    ], ignore_index=True).pipe(_redondear, 2)

    # por comunidad: reparto de la proyección según su peso medio de 2023-2025
    c = pd.read_parquet(DEMANDA_CCAA)
    dem = c[c["grupo"] == "demanda"].pivot_table(index="ccaa", columns="anio", values="valor_mwh")
    ultimos = [a for a in dem.columns if a >= dem.columns.max() - 2]
    peso = dem[ultimos].div(dem[ultimos].sum()).mean(axis=1)
    anual = proy.groupby(anio)["prediccion"].sum()
    objetivo = RAMPA_CPD[1]
    cartera_ccaa = vista.groupby("ccaa")["mw_cpd_cartera"].sum()
    ccaa = pd.DataFrame({"ccaa": peso.index, "peso_demanda_pct": 100 * peso.to_numpy()})
    ccaa["demanda_base_gwh"] = peso.to_numpy() * anual.get(objetivo, np.nan)
    ccaa["mw_cpd_cartera"] = ccaa["ccaa"].map(cartera_ccaa).fillna(0)
    ccaa["demanda_cpd_gwh"] = ccaa["mw_cpd_cartera"] * FACTOR_CARGA_CPD * 8760 / 1e3
    ccaa["aumento_escenario_pct"] = 100 * ccaa["demanda_cpd_gwh"] / ccaa["demanda_base_gwh"]
    ccaa["anio"] = objetivo
    resumen = {
        "mw_cpd_cartera": round(mw_cartera, 1),
        "mw_cpd_operativos": round(float(vista["mw_cpd_operativos"].sum()), 1),
        "gwh_anuales_cartera": round(mw_cartera * FACTOR_CARGA_CPD * 8760 / 1e3, 0),
        "demanda_ultimo_anio_completo_gwh": round(float(s[s.index.year == s.index[-1].year - 1].sum()), 0)
        if (s.index.year == s.index[-1].year - 1).sum() == 12 else None,
        "anual_base_gwh": {int(a): round(float(v), 0) for a, v in anual.items()},
        "anual_escenario_gwh": {int(a): round(float(v), 0) for a, v in proy.groupby(anio)["escenario_cpd"].sum().items()},
    }
    return ev, tabla, ccaa.round(2).sort_values("aumento_escenario_pct", ascending=False), resumen


# ------------------------------------------------------------------ informe
def _f(v, d=2):
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _tabla_metodos(ev: dict, d: int) -> list[str]:
    lin = ["| método | sin modelo | MAE | MSE | RMSE | MAPE % | R² |", "|---|---|---|---|---|---|---|"]
    for f in sorted(ev["candidatos"], key=lambda f: f["val"]["rmse"]):
        v = f["val"]
        lin.append(f"| {f['metodo']} | {'sí' if f['sin_modelo'] else 'no'} | {_f(v['mae'], d)} | {_f(v['mse'], d)} | "
                   f"{_f(v['rmse'], d)} | {_f(v['mape'])} | {_f(v['r2'], 3)} |")
    return lin


def _tabla_prueba(ev: dict, d: int) -> list[str]:
    lin = ["| método | MAE | MSE | RMSE | MAPE % | R² |", "|---|---|---|---|---|---|"]
    for n, v in ev["prueba"].items():
        marca = " (elegido)" if n == ev["eleccion"]["elegido"] else " (referencia)"
        lin.append(f"| {n}{marca} | {_f(v['mae'], d)} | {_f(v['mse'], d)} | {_f(v['rmse'], d)} | "
                   f"{_f(v['mape'])} | {_f(v['r2'], 3)} |")
    return lin


def _decision(ev: dict) -> str:
    e = ev["eleccion"]
    if e["es_modelo"]:
        return (f"**Elegido: {e['elegido']}.** Baja el RMSE de validación un {_f(e['mejora_pct'], 1)} % respecto a la "
                f"mejor referencia sin modelo ({e['referencia']}), por encima del {int(MEJORA_MINIMA * 100)} % exigido.")
    if e["mejora_pct"] < 0:
        return (f"**Elegido: {e['elegido']} (sin modelo).** El mejor modelo ({e.get('mejor_modelo')}) lo hace un "
                f"{_f(-e['mejora_pct'], 1)} % peor que esta referencia en validación, así que no se usa ningún modelo.")
    return (f"**Elegido: {e['elegido']} (sin modelo).** El mejor modelo ({e.get('mejor_modelo')}) solo mejora la "
            f"referencia un {_f(e['mejora_pct'], 1)} % en validación, menos del {int(MEJORA_MINIMA * 100)} % exigido, "
            "así que no compensa usar un modelo.")


def _lectura_prueba(ev: dict) -> str:
    texto = _lectura_prueba_base(ev)
    m = ev["prueba"][ev["eleccion"]["elegido"]]
    if abs(m.get("sesgo", 0)) >= 0.3 * m["mae"] and m["mae"] > 0:
        lado = "por debajo" if m["sesgo"] < 0 else "por encima"
        texto = (texto + " " if texto else "") + (
            f"**Sesgo:** en prueba el método se queda {lado} de forma sistemática (error medio {_f(m['sesgo'])}). "
            f"La serie ha cambiado de nivel y el método no lo recoge, así que la proyección probablemente queda "
            f"{'baja' if m['sesgo'] < 0 else 'alta'}.")
    return texto


def _lectura_prueba_base(ev: dict) -> str:
    e = ev["eleccion"]
    if e["elegido"] == e["referencia"] or e["referencia"] not in ev["prueba"]:
        r2 = ev["prueba"][e["elegido"]]["r2"]
        return ("" if r2 >= 0 else f"El R² de prueba es negativo ({_f(r2, 2)}): en este periodo la serie se sale "
                "de todo lo visto antes y ningún método lo podía anticipar.")
    el, ref = ev["prueba"][e["elegido"]]["rmse"], ev["prueba"][e["referencia"]]["rmse"]
    if el <= ref:
        return f"En prueba se confirma: {e['elegido']} sigue por delante de {e['referencia']} (RMSE {_f(el)} frente a {_f(ref)})."
    return (f"**Ojo:** en prueba la referencia sin modelo ({e['referencia']}, RMSE {_f(ref)}) gana al modelo elegido "
            f"(RMSE {_f(el)}). La elección se hizo en validación y no se cambia mirando la prueba, pero indica que "
            "la ventaja del modelo no es estable.")


def _bloques(ev: dict) -> str:
    b = ev["bloques"]
    return ("Partición temporal 60/20/20: " + "; ".join(
        f"{k} {v['desde']} a {v['hasta']} ({v['n']})" for k, v in b.items()) + ".")


def _seccion_clima_extra(res: dict, mun: pd.DataFrame) -> list[str]:
    L = ["## 5. Lluvia, calor extremo y humedad", "",
         "Mismo método que la temperatura: media mensual de los 150 puntos, partición 60/20/20, referencias sin modelo "
         "frente a modelos y la regla del 5 %. La lluvia y los días de calor no pueden ser negativos, así que las "
         "predicciones se recortan a 0. Para cada municipio se da el valor anual de 2016-2025 y el proyectado para "
         "2026-2035 con el método elegido aplicado a su punto de la rejilla.", ""]
    nombres = {"precipitacion_mm": ("5.1", "Lluvia", "mm al año", 0), "dias_calor_extremo":
               ("5.2", "Días de calor extremo", "días al año", 1), "humedad_media_pct": ("5.3", "Humedad", "%", 1)}
    for col, ev in res["clima_extra"].items():
        num, titulo, unidad, d = nombres[col]
        pr = ev["proyeccion"]
        L += [f"### {num} {titulo}", "", _bloques(ev), "", f"Validación ({CLIMA_EXTRA[col][1]}):", "",
              *_tabla_metodos(ev, 2), "", _decision(ev), "", "Prueba (una sola vez):", "", *_tabla_prueba(ev, 2), "",
              _lectura_prueba(ev), "", f"![{titulo}](img/forecasting/{col}.png)", "",
              f"**España:** {_f(pr['anual_2016_2025'], d)} {unidad} en 2016-2025 y {_f(pr['anual_2026_2035'], d)} "
              f"{unidad} proyectados para 2026-2035.", ""]
        if f"{col}_actual" in mun:
            dif = mun[f"{col}_proyectado"] - mun[f"{col}_actual"]
            L += [f"Por municipio, el cambio va de {_f(dif.min(), d)} a {_f(dif.max(), d)} {unidad} "
                  f"(media {_f(dif.mean(), d)}).", ""]
    return L


def _seccion_poblacion(ev: dict, pob: pd.DataFrame) -> list[str]:
    e = ev["eleccion"]
    col_ini = [c for c in pob.columns if c.startswith("poblacion_")][0]
    col_fin = [c for c in pob.columns if c.startswith("poblacion_")][-1]
    tot = ev["totales"]
    a0, a1 = int(col_ini.split("_")[1]), int(col_fin.split("_")[1])
    sube = pob.nlargest(5, "variacion_pct")
    lin = ["## 6. Población de cada municipio", "",
           f"{ev['municipios']} series anuales (una por municipio) de 2015 a 2025. Con 11 años, el 60/20/20 queda en "
           "7 años para entrenar, 2 para validar y 2 para la prueba. " + _bloques(ev) + " Las métricas se calculan "
           "sobre todos los municipios y años del bloque a la vez.", "",
           "Validación (habitantes):", "", *_tabla_metodos(ev, 1), "", _decision(ev), "",
           "Prueba (una sola vez, habitantes):", "", *_tabla_prueba(ev, 1), "", _lectura_prueba(ev), "",
           f"Ojo con el R²: sale casi 1 porque las diferencias de tamaño entre municipios (de unos pocos vecinos a "
           "Madrid) son enormes comparadas con el error. Por eso se mira sobre todo el MAE y el MAPE.", "",
           f"En la prueba, la suma de todos los municipios en {ev['bloques']['prueba']['hasta']} sale "
           f"{_f(ev['prueba'][e['elegido']]['total_predicho'] / 1e6, 2)} millones frente a "
           f"{_f(ev['prueba'][e['elegido']]['total_real'] / 1e6, 2)} reales: los métodos basados en la tendencia "
           "de cada municipio se quedan cortos cuando la población crece de golpe (inmigración de 2023-2025), así "
           "que la proyección a 2035 es prudente.", "",
           "![Población](img/forecasting/poblacion.png)", "",
           f"**Proyección con {e['elegido']}:** {_f(tot[a0] / 1e6, 2)} millones en {a0} y "
           f"{_f(tot[a1] / 1e6, 2)} millones en {a1} ({_f(100 * (tot[a1] / tot[a0] - 1), 1)} %). "
           f"Municipios que más crecen en porcentaje: " + ", ".join(
               f"{r['ine']} ({_f(r['variacion_pct'], 1)} %)" for _, r in sube.iterrows()) + ".", ""]
    return lin


def informe(res: dict, ccaa: pd.DataFrame, mun: pd.DataFrame, esc_precio: pd.DataFrame,
            pob: pd.DataFrame | None = None) -> str:
    t, p, d = res["temperatura"], res["precio"], res["demanda"]
    dr = d["resumen"]
    L = [
        "# 08 · Forecasting: temperatura, precio de la electricidad y demanda (fase 5)", "",
        f"Generado por `python -m src.models.forecasting` el {res['fecha']}. Métricas completas en "
        "[forecasting/metricas.json](forecasting/metricas.json). Las series salen de "
        "`python -m src.etl.series_temporales` (clima mensual y precio diario) y de la demanda de REE.", "",
        "## 1. Cómo se ha hecho", "",
        "- **Regla:** si algo se puede hacer sin modelo, no se hace modelo. Cada serie compite contra referencias "
        "sin modelo (repetir el último año o la última semana, la media de cada mes...). Un modelo solo se usa si "
        f"en validación baja el RMSE de la mejor referencia al menos un {int(MEJORA_MINIMA * 100)} %.",
        "- **Partición temporal 60/20/20**, sin barajar: el 60 % más antiguo para entrenar, el 20 % siguiente para "
        "validar (elegir el método) y el 20 % más reciente para la prueba final, que se mira una sola vez con el "
        "método reentrenado con entrenamiento + validación.",
        "- **Horizonte:** cada bloque se predice entero de una vez, porque al proyecto le interesa el largo plazo.",
        "- **Métricas:** MAE, MSE, RMSE, MAPE y R². El R² puede salir negativo: significa que el método lo hace peor "
        "que predecir la media del propio bloque. El MAPE no se usa para elegir porque se dispara con valores "
        "cercanos a cero (temperaturas de invierno, precios muy bajos).", "",
        "## 2. Temperatura media mensual de España", "",
        "Media de los 150 puntos de NASA POWER. " + _bloques(t), "",
        "Validación (°C):", "", *_tabla_metodos(t, 3), "", _decision(t), "",
        "Prueba (una sola vez, °C):", "", *_tabla_prueba(t, 3), "", _lectura_prueba(t), "",
        "![Temperatura](img/forecasting/temperatura.png)", "",
        f"**Proyección 2026-2035:** {_f(t['proyeccion']['media_2026_2035'])} °C de media frente a "
        f"{_f(t['proyeccion']['media_2016_2025'])} °C en 2016-2025 (+{_f(t['proyeccion']['calentamiento'], 2)} °C). "
        "Si el método elegido no tiene tendencia (una media de años recientes), la proyección no extrapola el "
        "calentamiento: solo recoge que los últimos años ya son más cálidos. Es una estimación prudente.", "",
        "**Por municipio (sin otro modelo):** el método elegido se aplica a cada punto de la rejilla y cada municipio "
        "toma el de su punto más cercano. Los días de free cooling (temperatura media < 18 °C) se pasan al futuro "
        "contando cuántos días del histórico seguirían por debajo de 18 °C con el calentamiento previsto "
        "(interpolando entre +1, +2 y +3 °C).", "",
        f"- Calentamiento medio de los municipios: {_f(mun['calentamiento_c'].mean())} °C "
        f"(de {_f(mun['calentamiento_c'].min())} a {_f(mun['calentamiento_c'].max())}).",
        f"- Free cooling medio: {_f(mun['pct_free_cooling_actual'].mean(), 1)} % del año ahora y "
        f"{_f(mun['pct_free_cooling_proyectado'].mean(), 1)} % en 2026-2035.", "",
        "## 3. Precio de la electricidad (spot, media diaria)", "",
        _bloques(p), "", "Validación (€/MWh):", "", *_tabla_metodos(p, 2), "", _decision(p), "",
        "Prueba (una sola vez, €/MWh):", "", *_tabla_prueba(p, 2), "", _lectura_prueba(p), "",
        "![Precio](img/forecasting/precio.png)", "",
        "**A 10 años no se hace modelo:** con tres años de precios (y una crisis energética reciente) cualquier "
        "proyección a 2035 sería inventada. Se dan escenarios sin modelo con los percentiles 10, 50 y 90 del "
        f"precio mensual observado: bajo {_f(esc_precio['precio_bajo'].iloc[0])}, medio "
        f"{_f(esc_precio['precio_medio'].iloc[0])} y alto {_f(esc_precio['precio_alto'].iloc[0])} €/MWh. "
        f"Para un CPD que consume 1 MW de media eso son {_f(esc_precio['precio_bajo'].iloc[0] * 8.76 / 1e3, 2)}, "
        f"{_f(esc_precio['precio_medio'].iloc[0] * 8.76 / 1e3, 2)} y {_f(esc_precio['precio_alto'].iloc[0] * 8.76 / 1e3, 2)} "
        "millones de euros al año de energía (sin peajes ni impuestos).", "",
        "## 4. Demanda eléctrica mensual de España", "",
        _bloques(d) + " El último mes se quita si está incompleto. La regresión marca como atípicos los meses del "
        "confinamiento de 2020.", "",
        "Validación (GWh):", "", *_tabla_metodos(d, 0), "", _decision(d), "",
        "Prueba (una sola vez, GWh):", "", *_tabla_prueba(d, 0), "", _lectura_prueba(d), "",
        "![Demanda](img/forecasting/demanda.png)", "",
        "**Escenario con los CPD en cartera.** Supuestos: los "
        f"{_f(dr['mw_cpd_cartera'], 0)} MW de CPD planificados o en construcción (frente a "
        f"{_f(dr['mw_cpd_operativos'], 0)} MW operativos) entran en servicio poco a poco entre {RAMPA_CPD[0]} y "
        f"{RAMPA_CPD[1]} y consumen de media el {int(FACTOR_CARGA_CPD * 100)} % de su potencia. Eso son unos "
        f"{_f(dr['gwh_anuales_cartera'], 0)} GWh al año.", "",
        "| año | base (GWh) | con CPD (GWh) | aumento |", "|---|---|---|---|",
    ]
    for a, base in dr["anual_base_gwh"].items():
        if a <= RAMPA_CPD[0] - 1 or a > RAMPA_CPD[1] + 4:
            continue
        e = dr["anual_escenario_gwh"][a]
        L.append(f"| {a} | {_f(base, 0)} | {_f(e, 0)} | {_f(100 * (e / base - 1), 1)} % |")
    L += ["", f"Por comunidad en {RAMPA_CPD[1]} (la proyección nacional se reparte según el peso de cada comunidad "
          "en 2023-2025 y se le suma su cartera):", "",
          "| comunidad | MW en cartera | demanda base (GWh) | demanda de los CPD (GWh) | aumento |",
          "|---|---|---|---|---|"]
    for _, r in ccaa[ccaa["mw_cpd_cartera"] > 0].iterrows():
        L.append(f"| {r['ccaa']} | {_f(r['mw_cpd_cartera'], 0)} | {_f(r['demanda_base_gwh'], 0)} | "
                 f"{_f(r['demanda_cpd_gwh'], 0)} | {_f(r['aumento_escenario_pct'], 1)} % |")
    L += ["", "![Escenario por comunidad](img/forecasting/demanda_ccaa.png)", ""]
    if res.get("clima_extra"):
        L += _seccion_clima_extra(res, mun)
    if pob is not None and res.get("poblacion"):
        L += _seccion_poblacion(res["poblacion"], pob)
    L += ["## 7. Comparación de métodos", "", "![Métodos](img/forecasting/metodos.png)", "",
          "## 8. Limitaciones", "",
          "- La banda de las proyecciones (±1,96 × RMSE de prueba) supone que el error no crece con el horizonte: "
          "a 10 años es optimista.",
          "- La temperatura es la de la rejilla de NASA POWER (reanálisis), no la de estaciones; sirve para comparar "
          "zonas y tendencias, no para el valor exacto de un municipio.",
          "- El escenario de CPD depende de dos supuestos (factor de carga y años de entrada) y de que la potencia "
          "anunciada se construya entera.",
          "- Por comunidad solo hay demanda de 2021 a 2025 y los primeros años tienen saltos (Galicia); se usa el peso "
          "medio de 2023-2025.",
          "- La población se proyecta con la tendencia de cada municipio; no tiene en cuenta saltos por "
          "migraciones ni las proyecciones oficiales del INE.",
          "", "Salidas en `data/gold/` (Parquet): `forecast_clima_mensual` (temperatura, lluvia, calor y humedad), "
          "`forecast_clima_municipio`, `forecast_precio`, `forecast_demanda_mensual`, `forecast_demanda_ccaa` y "
          "`forecast_poblacion_municipio`."]
    return "\n".join(L) + "\n"


def _anual(s: pd.Series, resumen: str) -> float:
    """Media anual de una serie mensual: suma de cada año (lluvia, días) o media (humedad)."""
    g = s.groupby(s.index.year)
    return float((g.sum() if resumen == "sum" else g.mean()).mean())


def _limpiar(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if not k.startswith("_")}


# ------------------------------------------------------------------ run
@logged_etl("forecasting", "gold", [CLIMA, PRECIO, DEMANDA, DEMANDA_CCAA, POBLACION],
            [SALIDA_CLIMA, SALIDA_CLIMA_MUN, SALIDA_PRECIO, SALIDA_DEMANDA, SALIDA_DEMANDA_CCAA, SALIDA_POBLACION])
def run() -> dict:
    for ruta in (CLIMA, PRECIO):
        if not ruta.exists():
            raise FileNotFoundError(f"Falta {ruta}: ejecuta antes python -m src.etl.series_temporales")
    clima = pd.read_parquet(CLIMA)
    clima["mes"] = pd.to_datetime(clima["mes"])

    ev_t, tabla_t, proy_t, metodo_t = parte_temperatura(clima)
    hist_t = serie_temperatura(clima)
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"]).assign(ine=lambda g: g["ine"].astype(str))
    log.info("Temperatura: elegido %s; prueba RMSE %.3f °C", metodo_t.nombre, ev_t["prueba"][metodo_t.nombre]["rmse"])
    extra = {}
    for col in CLIMA_EXTRA:
        if col in clima.columns:
            extra[col] = parte_clima(clima, col)
            log.info("%s: elegido %s; prueba RMSE %.3f", col, extra[col][3].nombre,
                     extra[col][0]["prueba"][extra[col][3].nombre]["rmse"])
    mun = clima_por_municipio(clima, metodo_t, geo, {c: v[3] for c, v in extra.items()})
    tabla_clima = [tabla_t.rename(columns={"temp_media_c": "valor"}).assign(variable="temp_media_c")]
    for col, (_, s_c, proy_c, _) in extra.items():
        tabla_clima += [pd.DataFrame({"fecha": s_c.index, "valor": s_c.to_numpy(), "tipo": "real", "variable": col}),
                        proy_c.rename(columns={"prediccion": "valor"}).assign(tipo="proyeccion", variable=col)]
    tabla_clima = pd.concat(tabla_clima, ignore_index=True).pipe(_redondear, 3)

    ev_pob, pob, totales_pob = parte_poblacion()
    log.info("Población: elegido %s; prueba MAPE %.2f %%", ev_pob["eleccion"]["elegido"],
             ev_pob["prueba"][ev_pob["eleccion"]["elegido"]]["mape"])

    ev_p, tabla_p, esc_p = parte_precio()
    log.info("Precio: elegido %s; prueba RMSE %.2f €/MWh", ev_p["eleccion"]["elegido"],
             ev_p["prueba"][ev_p["eleccion"]["elegido"]]["rmse"])

    ev_d, tabla_d, ccaa, resumen_d = parte_demanda()
    log.info("Demanda: elegido %s; prueba RMSE %.0f GWh", ev_d["eleccion"]["elegido"],
             ev_d["prueba"][ev_d["eleccion"]["elegido"]]["rmse"])

    res = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "regla": {"mejora_minima_rmse": MEJORA_MINIMA, "reparto": REPARTO},
        "temperatura": {**_limpiar(ev_t), "proyeccion": {
            "media_2016_2025": float(hist_t[hist_t.index.year >= 2016].mean()),
            "media_2026_2035": float(proy_t["prediccion"].mean()),
            "calentamiento": float(proy_t["prediccion"].mean() - hist_t[hist_t.index.year >= 2016].mean())}},
        "precio": {**_limpiar(ev_p), "escenarios_eur_mwh": esc_p.iloc[0][["precio_bajo", "precio_medio",
                                                                         "precio_alto"]].to_dict()},
        "demanda": {**_limpiar(ev_d), "resumen": resumen_d,
                    "supuestos": {"factor_carga_cpd": FACTOR_CARGA_CPD, "rampa": list(RAMPA_CPD)}},
        "clima_extra": {col: {**_limpiar(ev), "proyeccion": {
            "anual_2016_2025": _anual(s_c[s_c.index.year >= 2016], CLIMA_EXTRA[col][2]),
            "anual_2026_2035": _anual(proy_c.set_index("fecha")["prediccion"], CLIMA_EXTRA[col][2])}}
            for col, (ev, s_c, proy_c, _) in extra.items()},
        "poblacion": ev_pob,
    }

    write_parquet_atomic(tabla_clima, SALIDA_CLIMA)
    write_parquet_atomic(pob, SALIDA_POBLACION)
    write_parquet_atomic(mun, SALIDA_CLIMA_MUN)
    write_parquet_atomic(tabla_p.merge(esc_p.assign(tipo="escenario_anual"), how="outer"), SALIDA_PRECIO)
    write_parquet_atomic(tabla_d, SALIDA_DEMANDA)
    write_parquet_atomic(ccaa, SALIDA_DEMANDA_CCAA)

    FIGURAS.mkdir(parents=True, exist_ok=True)
    figura_serie(hist_t, ev_t, proy_t, "Temperatura media mensual de España", "°C", FIGURAS / "temperatura.png",
                 desde="2008-01-01")
    figura_serie(cargar_precio(), ev_p, None, "Precio spot medio diario", "€/MWh", FIGURAS / "precio.png")
    dem = cargar_demanda()
    proy_d = tabla_d[tabla_d["tipo"] == "proyeccion"].rename(columns={"demanda_gwh": "prediccion"})
    figura_serie(dem, ev_d, proy_d, "Demanda eléctrica mensual de España", "GWh", FIGURAS / "demanda.png")
    for col, (ev, s_c, proy_c, _) in extra.items():
        figura_serie(s_c, ev, proy_c, CLIMA_EXTRA[col][0], CLIMA_EXTRA[col][1], FIGURAS / f"{col}.png",
                     desde="2008-01-01")
    figura_poblacion(totales_pob, FIGURAS / "poblacion.png")
    figura_metodos({"Temperatura": ev_t, "Lluvia": extra["precipitacion_mm"][0],
                    "Calor extremo": extra["dias_calor_extremo"][0], "Humedad": extra["humedad_media_pct"][0],
                    "Precio": ev_p, "Demanda": ev_d, "Población": ev_pob}, FIGURAS / "metodos.png")
    figura_ccaa(ccaa[ccaa["mw_cpd_cartera"] > 0], FIGURAS / "demanda_ccaa.png")

    METRICAS.parent.mkdir(parents=True, exist_ok=True)
    METRICAS.write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    INFORME.write_text(informe(res, ccaa, mun, esc_p, pob), encoding="utf-8")
    return res


if __name__ == "__main__":
    run()
