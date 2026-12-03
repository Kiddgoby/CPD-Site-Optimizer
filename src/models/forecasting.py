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

Salidas:
- data/gold/forecast_temperatura_mensual.parquet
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

SALIDA_TEMP = WAREHOUSE_DIR / "forecast_temperatura_mensual.parquet"
SALIDA_CLIMA_MUN = WAREHOUSE_DIR / "forecast_clima_municipio.parquet"
SALIDA_PRECIO = WAREHOUSE_DIR / "forecast_precio.parquet"
SALIDA_DEMANDA = WAREHOUSE_DIR / "forecast_demanda_mensual.parquet"
SALIDA_DEMANDA_CCAA = WAREHOUSE_DIR / "forecast_demanda_ccaa.parquet"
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


def _redondear(df: pd.DataFrame, d: int) -> pd.DataFrame:
    return df.round({c: d for c in df.select_dtypes("number").columns})


# ------------------------------------------------------------------ métricas y partición
def metricas(y, yhat) -> dict:
    """MAE, MSE, RMSE, MAPE (%) y R² de una predicción."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    e = y - yhat
    mse = float(np.mean(e ** 2))
    no_cero = np.abs(y) > 1e-9
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return {"mae": float(np.mean(np.abs(e))), "mse": mse, "rmse": float(np.sqrt(mse)),
            "mape": float(100 * np.mean(np.abs(e[no_cero] / y[no_cero]))) if no_cero.any() else float("nan"),
            "r2": float(1 - np.sum(e ** 2) / ss_tot) if ss_tot > 0 else float("nan")}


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
def serie_temperatura(clima: pd.DataFrame) -> pd.Series:
    s = clima.groupby("mes")["temp_media_c"].mean()
    s.index = pd.DatetimeIndex(pd.to_datetime(s.index), freq="MS")
    return s.rename("temp_media_c")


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
    fig, axes = plt.subplots(1, len(evs), figsize=(4 * len(evs), 3.6))
    for ax, (titulo, ev) in zip(np.atleast_1d(axes), evs.items()):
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


def clima_por_municipio(clima: pd.DataFrame, metodo: Metodo, geo: pd.DataFrame) -> pd.DataFrame:
    """Calentamiento previsto en cada punto y días de free cooling que se pierden (sin otro modelo)."""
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
    lat_m, lon_m = np.radians(geo["lat"].to_numpy())[:, None], np.radians(geo["lon"].to_numpy())[:, None]
    lat_p, lon_p = np.radians(puntos["lat"].to_numpy())[None, :], np.radians(puntos["lon"].to_numpy())[None, :]
    a = np.sin((lat_p - lat_m) / 2) ** 2 + np.cos(lat_m) * np.cos(lat_p) * np.sin((lon_p - lon_m) / 2) ** 2
    cerca = np.argmin(2 * 6371 * np.arcsin(np.sqrt(a)), axis=1)
    out = pd.concat([geo[["ine"]].reset_index(drop=True), puntos.iloc[cerca].drop(columns=["lat", "lon"])
                     .reset_index(drop=True)], axis=1)
    out["pct_free_cooling_actual"] = 100 * out["dias_free_cooling_actual"] / 365
    out["pct_free_cooling_proyectado"] = 100 * out["dias_free_cooling_proyectados"] / 365
    return out.round(3)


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


def informe(res: dict, ccaa: pd.DataFrame, mun: pd.DataFrame, esc_precio: pd.DataFrame) -> str:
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
    L += ["", "![Escenario por comunidad](img/forecasting/demanda_ccaa.png)", "",
          "## 5. Comparación de métodos", "", "![Métodos](img/forecasting/metodos.png)", "",
          "## 6. Limitaciones", "",
          "- La banda de las proyecciones (±1,96 × RMSE de prueba) supone que el error no crece con el horizonte: "
          "a 10 años es optimista.",
          "- La temperatura es la de la rejilla de NASA POWER (reanálisis), no la de estaciones; sirve para comparar "
          "zonas y tendencias, no para el valor exacto de un municipio.",
          "- El escenario de CPD depende de dos supuestos (factor de carga y años de entrada) y de que la potencia "
          "anunciada se construya entera.",
          "- Por comunidad solo hay demanda de 2021 a 2025 y los primeros años tienen saltos (Galicia); se usa el peso "
          "medio de 2023-2025.",
          "", "Salidas en `data/gold/`: `forecast_temperatura_mensual`, `forecast_clima_municipio`, "
          "`forecast_precio`, `forecast_demanda_mensual` y `forecast_demanda_ccaa` (Parquet)."]
    return "\n".join(L) + "\n"


def _limpiar(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if not k.startswith("_")}


# ------------------------------------------------------------------ run
@logged_etl("forecasting", "gold", [CLIMA, PRECIO, DEMANDA, DEMANDA_CCAA],
            [SALIDA_TEMP, SALIDA_CLIMA_MUN, SALIDA_PRECIO, SALIDA_DEMANDA, SALIDA_DEMANDA_CCAA])
def run() -> dict:
    for ruta in (CLIMA, PRECIO):
        if not ruta.exists():
            raise FileNotFoundError(f"Falta {ruta}: ejecuta antes python -m src.etl.series_temporales")
    clima = pd.read_parquet(CLIMA)
    clima["mes"] = pd.to_datetime(clima["mes"])

    ev_t, tabla_t, proy_t, metodo_t = parte_temperatura(clima)
    hist_t = serie_temperatura(clima)
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"]).assign(ine=lambda g: g["ine"].astype(str))
    mun = clima_por_municipio(clima, metodo_t, geo)
    log.info("Temperatura: elegido %s; prueba RMSE %.3f °C", metodo_t.nombre, ev_t["prueba"][metodo_t.nombre]["rmse"])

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
    }

    write_parquet_atomic(tabla_t, SALIDA_TEMP)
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
    figura_metodos({"Temperatura": ev_t, "Precio": ev_p, "Demanda": ev_d}, FIGURAS / "metodos.png")
    figura_ccaa(ccaa[ccaa["mw_cpd_cartera"] > 0], FIGURAS / "demanda_ccaa.png")

    METRICAS.parent.mkdir(parents=True, exist_ok=True)
    METRICAS.write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    INFORME.write_text(informe(res, ccaa, mun, esc_p), encoding="utf-8")
    return res


if __name__ == "__main__":
    run()
