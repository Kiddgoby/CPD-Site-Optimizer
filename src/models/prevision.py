"""
Modelos de previsión F1-F6 con un solo algoritmo: gradient boosting (HistGradientBoostingRegressor).

Plan en docs/09_plan_modelos.md. Complementa a src/models/forecasting.py (fase 5, de
Marc): reutiliza sus métricas, su partición 60/20/20 y sus referencias sin modelo, y
añade el modelo común del proyecto y las series que faltaban.

Series (una previsión mensual por serie):
- F1 demanda eléctrica de España (GWh, REE, 2014-)
- F2 precio de la electricidad, mercado spot (€/MWh, REE, 2014-)
- F3 emisiones de la generación eléctrica (kg CO2/MWh, REE, 2015-)
- F4 precio del agua de red (IPC, base 2021 = 100, INE, 2002-)
- F5 precio del gas, índice MIBGAS-ES (€/MWh, 2016-)
- F6 clima de cada mes en los 150 puntos de NASA POWER (1996-2025): temperatura
  media, máxima del mes, bulbo húmedo medio y máximo, y días con más de 35 ºC.

Reserva de datos 60/20/20, siempre por orden de tiempo:
- El modelo se ENTRENA SOLO con el 60 % más antiguo. Los hiperparámetros se
  eligen dentro de ese 60 % (validación cruzada temporal).
- El 20 % siguiente (validación) sirve para comparar con las referencias sin
  modelo y decidir qué usa la aplicación (regla del 5 % de forecasting.py).
- El último 20 % (prueba) se mira UNA vez. El modelo sigue siendo el entrenado
  con el 60 %: los meses de validación solo entran como historia (retardos), no
  para reentrenar.
- La previsión hasta 2036 también usa el modelo entrenado con el 60 % (con toda la
  historia como retardos). Con --reentrenar-todo se reentrena con el 100 % solo
  para la previsión final (las métricas no cambian).

Cómo evita el punto débil de los árboles (no extrapolan):
- F1-F5: se predice cada mes respecto a la media del último año, en logaritmo:
  r_t = log(y_t) - media(log y_{t-12..t-1}); el nivel se reconstruye sumando esa media.
  La previsión es recursiva: cada mes previsto alimenta los retardos del siguiente.
  Salvaguardas: la predicción de r no sale del rango visto en entrenamiento y el nivel
  no sale del rango de la historia ×/÷ 2 (sin ellas, el 60 % del precio, que acaba
  en plena subida de 2021, hacía crecer la previsión sin límite).
- F6: valor = climatología del punto y mes + tendencia lineal del punto (ambas
  ajustadas solo con el 60 %) + anomalía. Gradient boosting predice la anomalía.

Bandas p10-p90: modelos del mismo tipo con loss='quantile' (cuantiles 10 y 90) sobre el
camino central, calibrados en validación (conformalized quantile regression) para que
cubran el 80 %; la prueba dice si lo cumplen. La banda se centra en el método que usa
la aplicación (modelo o referencia). En F1-F5 se abre con la raíz del horizonte. En F6
el p90 es el año caluroso de cada mes: el que decide si los servidores pasan calor.

Salidas:
- data/gold/prevision_series.parquet: F1-F5 (real y previsión p10/p50/p90 hasta 2036,
  con la referencia sin modelo y el precio que pagaría una empresa).
- data/gold/prevision_clima_puntos.parquet: F6 por punto, mes y variable.
- data/gold/calendario_refrigeracion.parquet: reglas sobre F6 (riesgo de calor por
  modo de refrigeración y modo recomendado de cada mes) por punto de la rejilla.
- docs/modelo/metricas_prevision.json y docs/10_modelos_prevision.md.

Uso: python -m src.models.prevision [--reentrenar-todo]
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from config.settings import PROCESSED_DIR, ROOT_DIR, WAREHOUSE_DIR
from src.etl.common import write_parquet_atomic
from src.ingest.common import DataValidationError, log
from src.models.forecasting import (CONFINAMIENTO, MEJORA_MINIMA, cargar_demanda, ingenuo_estacional,
                                    media_estacional, metricas, particion_temporal)

SEMILLA = 178
ANIO_FIN = 2036
CUANTILES = (0.1, 0.9)
MIN_HISTORIA = 24            # las variables miran 24 meses atrás
MARGEN_NIVEL = np.log(2)     # la previsión no sale del rango de la historia ×/÷ 2
COBERTURA = 0.8              # p10-p90

SALIDA_SERIES = WAREHOUSE_DIR / "prevision_series.parquet"
SALIDA_CLIMA = WAREHOUSE_DIR / "prevision_clima_puntos.parquet"
SALIDA_CLIMA_PRUEBA = WAREHOUSE_DIR / "prevision_clima_prueba.parquet"   # real frente a previsto en la prueba
SALIDA_CALENDARIO = WAREHOUSE_DIR / "calendario_refrigeracion.parquet"
METRICAS = ROOT_DIR / "docs" / "modelo" / "metricas_prevision.json"
INFORME = ROOT_DIR / "docs" / "10_modelos_prevision.md"

# Rejilla pequeña de hiperparámetros: se elige dentro del 60 % de entrenamiento.
REJILLA = [dict(learning_rate=lr, max_leaf_nodes=hojas, min_samples_leaf=minimo,
                l2_regularization=1.0, max_iter=300)
           for lr in (0.03, 0.1) for hojas in (7, 15) for minimo in (5, 10)]
REJILLA_CLIMA = [dict(learning_rate=lr, max_leaf_nodes=hojas, min_samples_leaf=40,
                      l2_regularization=1.0, max_iter=300)
                 for lr in (0.05, 0.1) for hojas in (15, 31)]

# Precio que paga una empresa grande (Eurostat): banda y fiscalidad que se usan.
BANDA_ELECTRICIDAD = "MWH70000-149999"     # un CPD de ~10-20 MW
BANDA_GAS = "GJ100000-999999"
IMPUESTOS = "X_VAT"                        # con impuestos y cargos, sin IVA (recuperable)


# ======================================================================= F1-F5
@dataclass
class Serie:
    clave: str
    titulo: str
    unidad: str
    cargar: Callable[[], pd.Series]
    atipicos: tuple[str, str] | None = None
    exogena: str | None = None              # otra serie que puede explicar esta (se prueba en validación)
    eurostat: tuple[str, str] | None = None  # (energía, banda) para pasar a precio de empresa


def _serie_silver(fichero: str, columna: str, nombre: str) -> Callable[[], pd.Series]:
    def cargar() -> pd.Series:
        d = pd.read_parquet(PROCESSED_DIR / fichero)
        s = d.assign(mes=pd.to_datetime(d["mes"])).set_index("mes")[columna].sort_index()
        s = s.asfreq("MS")
        if s.isna().any():
            s = s.interpolate(limit=2)
        if s.isna().any():
            raise DataValidationError(f"{fichero}: huecos de más de 2 meses")
        return s.rename(nombre)
    return cargar


SERIES = [
    Serie("F1_demanda", "Demanda eléctrica de España", "GWh", cargar_demanda, atipicos=CONFINAMIENTO),
    Serie("F3_co2", "Emisiones de la generación eléctrica", "kg CO2/MWh",
          _serie_silver("serie_co2_electricidad.parquet", "factor_kgco2_mwh", "co2")),
    Serie("F4_agua", "Precio del agua de red (IPC, 2021 = 100)", "índice",
          _serie_silver("serie_agua_ipc.parquet", "ipc_agua", "agua")),
    Serie("F5_gas", "Precio del gas (MIBGAS-ES)", "€/MWh",
          _serie_silver("serie_gas.parquet", "precio_eur_mwh", "gas"), eurostat=("gas", BANDA_GAS)),
    Serie("F2_precio_electricidad", "Precio de la electricidad (spot)", "€/MWh",
          _serie_silver("serie_precio_electricidad.parquet", "precio_eur_mwh", "precio"),
          exogena="F5_gas", eurostat=("electricidad", BANDA_ELECTRICIDAD)),
]


def _atipico(idx: pd.DatetimeIndex, atipicos) -> np.ndarray:
    if not atipicos:
        return np.zeros(len(idx))
    return ((idx >= atipicos[0]) & (idx <= atipicos[1])).astype(float)


def _fila(L: np.ndarray, t: int, mes: int, atip: float, X: np.ndarray | None) -> list[float]:
    """Variables para predecir el mes t con la historia en logaritmo L[0..t-1]. Todo va relativo a la
    media del último año (m): así el modelo no ve niveles absolutos que luego tendría que extrapolar."""
    m = np.mean(L[t - 12:t])
    fila = [mes, L[t - 1] - m, L[t - 2] - m, L[t - 3] - m, L[t - 12] - m, L[t - 11] - m,
            m - np.mean(L[t - 24:t - 12]), atip]
    if X is not None:
        mx = np.mean(X[t - 12:t])
        fila += [X[t - 1] - mx, mx - np.mean(X[t - 24:t - 12])]
    return fila


def _objetivo(L: np.ndarray, t: int) -> float:
    """Lo que se predice: el mes t respecto a la media del último año (en logaritmo)."""
    return L[t] - np.mean(L[t - 12:t])


def _matriz(L, idx, atipicos, X, desde, hasta):
    filas, y = [], []
    atip = _atipico(idx, atipicos)
    for t in range(max(desde, MIN_HISTORIA), hasta):
        filas.append(_fila(L, t, idx[t].month, atip[t], X))
        y.append(_objetivo(L, t))
    return np.array(filas, float), np.array(y, float)


def _modelo(params: dict, cuantil: float | None = None) -> HistGradientBoostingRegressor:
    extra = {"loss": "quantile", "quantile": cuantil} if cuantil else {}
    return HistGradientBoostingRegressor(random_state=SEMILLA, categorical_features=[0], **params, **extra)


class Recortado:
    """Modelo cuya predicción no sale del rango visto en entrenamiento: en la previsión recursiva un
    valor extremo se realimentaría mes tras mes."""

    def __init__(self, modelo: HistGradientBoostingRegressor, y: np.ndarray):
        self.modelo, self.minimo, self.maximo = modelo, float(np.min(y)), float(np.max(y))

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.clip(self.modelo.predict(X), self.minimo, self.maximo)


@dataclass
class Ajuste:
    params: dict
    central: Recortado
    cuantiles: dict = field(default_factory=dict)


def ajustar(L, idx, atipicos, X, hasta, params, con_cuantiles=True) -> Ajuste:
    """Entrena con los meses [0, hasta): nunca ve nada posterior."""
    A, y = _matriz(L, idx, atipicos, X, 0, hasta)
    aj = Ajuste(params, Recortado(_modelo(params).fit(A, y), y))
    if con_cuantiles:
        aj.cuantiles = {q: Recortado(_modelo(params, q).fit(A, y), y) for q in CUANTILES}
    return aj


def recursivo(central, L_hist: np.ndarray, idx: pd.DatetimeIndex, atipicos, X: np.ndarray | None,
              h: int, cuantiles: dict | None = None) -> tuple[np.ndarray, dict]:
    """Prevé h meses seguidos tras la historia L_hist (log): cada mes previsto alimenta al siguiente.
    idx cubre historia + horizonte; X (si se usa) también, con la previsión de la exógena en el horizonte.
    Los cuantiles se calculan sobre el camino central (dan el margen de cada mes, no caminos propios)."""
    L = np.concatenate([L_hist, np.full(h, np.nan)])
    atip = _atipico(idx, atipicos)
    n = len(L_hist)
    piso, techo = np.min(L_hist) - MARGEN_NIVEL, np.max(L_hist) + MARGEN_NIVEL   # salvaguarda
    bandas = {q: np.empty(h) for q in (cuantiles or {})}
    for t in range(n, n + h):
        f = np.array([_fila(L, t, idx[t].month, atip[t], X)])
        m = np.mean(L[t - 12:t])
        L[t] = np.clip(m + float(central.predict(f)[0]), piso, techo)
        for q, modelo in (cuantiles or {}).items():
            bandas[q][t - n] = m + float(modelo.predict(f)[0])
    return L[n:], bandas


def _fechas(desde: pd.Timestamp, h: int) -> pd.DatetimeIndex:
    return pd.date_range(desde, periods=h, freq="MS")


def elegir_hiperparametros(L, idx, atipicos, X, n_train, rejilla=REJILLA) -> tuple[dict, list]:
    """Validación cruzada temporal DENTRO del 60 %: hasta 3 cortes; en cada uno se entrena solo
    con lo anterior al corte y se prevén los 12 meses siguientes."""
    cortes = [c for c in (n_train - 36, n_train - 24, n_train - 12) if c - MIN_HISTORIA >= 24]
    resultados = []
    for p in rejilla:
        errores = []
        for c in cortes:
            aj = ajustar(L, idx, atipicos, X, c, p, con_cuantiles=False)
            pred, _ = recursivo(aj.central, L[:c], idx[:c + 12], atipicos, None if X is None else X[:c + 12], 12)
            errores.append(np.sqrt(np.mean((np.exp(pred) - np.exp(L[c:c + 12])) ** 2)))
        resultados.append({"params": p, "rmse_cv": float(np.mean(errores))})
    mejor = min(resultados, key=lambda r: r["rmse_cv"])
    return mejor["params"], resultados


def _referencias(s_hist: pd.Series, h: int) -> dict[str, np.ndarray]:
    return {"ingenuo_estacional": ingenuo_estacional(12)(s_hist, h),
            "media_mensual_3a": media_estacional(12, ciclos=3)(s_hist, h)}


def _por_horizonte(real: np.ndarray, pred: np.ndarray) -> dict:
    """Error según lo lejos que está el mes previsto (primer año, segundo, resto)."""
    out = {}
    for nombre, (a, b) in {"meses_1_12": (0, 12), "meses_13_24": (12, 24), "meses_25_mas": (24, None)}.items():
        r, p = real[a:b], pred[a:b]
        if len(r):
            out[nombre] = {"mae": float(np.mean(np.abs(r - p))),
                           "mape": float(100 * np.mean(np.abs((r - p) / r)))}
    return out


def _cobertura(real, bajo, alto) -> float:
    return float(100 * np.mean((real >= bajo) & (real <= alto)))


def _margenes(log_central: np.ndarray, bandas: dict) -> tuple[np.ndarray, np.ndarray]:
    """Margen de cada mes (en logaritmo) que dan los modelos de cuantiles sobre el camino central."""
    return (np.minimum(bandas[CUANTILES[0]] - log_central, 0),
            np.maximum(bandas[CUANTILES[1]] - log_central, 0))


def _cuantil_conformal(puntuaciones: np.ndarray) -> float:
    n = len(puntuaciones)
    return float(np.quantile(puntuaciones, min(1.0, np.ceil((n + 1) * COBERTURA) / n)))


def calibrar_banda(real, centro, log_central, bandas) -> float:
    """Calibración conformal de la banda con el bloque de validación (conformalized quantile
    regression): cuánto hay que ensanchar el margen de los cuantiles, por raíz del horizonte, para que
    cubra el 80 % de los meses. La prueba dice después si se cumple con datos no vistos."""
    a, b = _margenes(log_central, bandas)
    k = np.sqrt(np.arange(1, len(real) + 1))
    lr, lc = np.log(real), np.log(centro)
    return _cuantil_conformal(np.maximum(lc + a - lr, lr - (lc + b)) / k)


def _banda(centro, log_central, bandas, ajuste: float, L_hist: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Banda p10-p90 alrededor del método que usa la aplicación (sea el modelo o la referencia). No sale
    del rango de la historia ×/÷ 2, la misma salvaguarda que la previsión."""
    a, b = _margenes(log_central, bandas)
    k = np.sqrt(np.arange(1, len(centro) + 1))
    lc = np.log(centro)
    piso, techo = np.min(L_hist) - MARGEN_NIVEL, np.max(L_hist) + MARGEN_NIVEL
    bajo = np.clip(np.minimum(lc + a - ajuste * k, lc), piso, None)
    alto = np.clip(np.maximum(lc + b + ajuste * k, lc), None, techo)
    return np.exp(np.minimum(bajo, lc)), np.exp(np.maximum(alto, lc))


class Exogena:
    """Previsión de una serie explicativa (el gas para la electricidad) SIN fuga: su modelo se
    entrena solo con meses anteriores al corte de entrenamiento de la serie que la usa."""

    def __init__(self, s: pd.Series, params: dict):
        self.s, self.params = s, params
        self.L = np.log(s.to_numpy())

    def camino(self, idx_total: pd.DatetimeIndex, fin_hist: pd.Timestamp, fin_train: pd.Timestamp) -> np.ndarray:
        """log de la exógena alineado con idx_total: real hasta fin_hist y previsto después
        (con un modelo entrenado solo hasta fin_train). Antes de que exista la serie, NaN."""
        n_hist = int((self.s.index <= fin_hist).sum())
        n_train = int((self.s.index <= fin_train).sum())
        if n_train < MIN_HISTORIA + 24 or n_hist < MIN_HISTORIA + 12:
            return np.full(len(idx_total), np.nan)
        idx_x = self.s.index[:n_hist]
        h = max(0, int((idx_total[-1].to_period("M") - idx_x[-1].to_period("M")).n))
        idx_ext = idx_x.append(_fechas(idx_x[-1] + pd.offsets.MonthBegin(1), h)) if h else idx_x
        aj = ajustar(self.L, self.s.index, None, None, n_train, self.params, con_cuantiles=False)
        fut = recursivo(aj.central, self.L[:n_hist], idx_ext, None, None, h)[0] if h else np.array([])
        camino = pd.Series(np.concatenate([self.L[:n_hist], fut]), index=idx_ext)
        return camino.reindex(idx_total).to_numpy()


def evaluar_serie(cfg: Serie, exogenas: dict[str, Exogena], reentrenar_todo: bool) -> tuple[dict, pd.DataFrame]:
    s = cfg.cargar()
    if (s <= 0).any():
        raise DataValidationError(f"{cfg.clave}: hay valores <= 0, no se puede usar el logaritmo")
    idx, L = s.index, np.log(s.to_numpy())
    tr, va, te = particion_temporal(len(s))
    n_tr, n_va = tr.stop, va.stop
    fin_train, fin_val = idx[n_tr - 1], idx[n_va - 1]
    log.info("%s: %d meses; entrenamiento hasta %s, validación hasta %s", cfg.clave, len(s),
             fin_train.date(), fin_val.date())

    # variantes: sin exógena y, si la hay, con ella (se queda la que gane en validación)
    variantes = {"propia": None}
    if cfg.exogena and cfg.exogena in exogenas:
        variantes[f"con_{cfg.exogena}"] = exogenas[cfg.exogena]

    resultado_var, ajustes = {}, {}
    for nombre, ex in variantes.items():
        X_val = None if ex is None else ex.camino(idx[:n_va], fin_train, fin_train)
        params, cv = elegir_hiperparametros(L, idx, cfg.atipicos, X_val, n_tr)
        aj = ajustar(L, idx, cfg.atipicos, X_val, n_tr, params)
        log_val, _ = recursivo(aj.central, L[:n_tr], idx[:n_va], cfg.atipicos, X_val, n_va - n_tr)
        pred_val = np.exp(log_val)
        resultado_var[nombre] = {"params": params, "cv": cv, "val": metricas(s.iloc[va], pred_val)}
        ajustes[nombre] = (aj, ex, pred_val)
    variante = min(resultado_var, key=lambda k: resultado_var[k]["val"]["rmse"])
    aj, ex, pred_val = ajustes[variante]

    # referencias sin modelo (no se entrenan: miran la historia)
    refs_val = _referencias(s.iloc[:n_tr], n_va - n_tr)
    met_refs = {k: metricas(s.iloc[va], v) for k, v in refs_val.items()}
    ref = min(met_refs, key=lambda k: met_refs[k]["rmse"])
    mejora = 1 - resultado_var[variante]["val"]["rmse"] / met_refs[ref]["rmse"]
    usa_modelo = mejora >= MEJORA_MINIMA
    metodo = "gradient_boosting" if usa_modelo else ref

    # banda: margen de los cuantiles calibrado en validación alrededor del método elegido
    X_val = None if ex is None else ex.camino(idx[:n_va], fin_train, fin_train)
    log_val, bandas_val = recursivo(aj.central, L[:n_tr], idx[:n_va], cfg.atipicos, X_val, n_va - n_tr,
                                    aj.cuantiles)
    ajuste_banda = calibrar_banda(s.iloc[va].to_numpy(), pred_val if usa_modelo else refs_val[ref],
                                  log_val, bandas_val)

    # prueba, una sola vez: el modelo entrenado con el 60 %, la validación solo como historia
    h_te = len(s) - n_va
    X_te = None if ex is None else ex.camino(idx, fin_val, fin_train)
    log_te, bandas_te = recursivo(aj.central, L[:n_va], idx, cfg.atipicos, X_te, h_te, aj.cuantiles)
    pred_te = np.exp(log_te)
    real_te = s.iloc[te].to_numpy()
    ref_te = _referencias(s.iloc[:n_va], h_te)[ref]
    bajo_te, alto_te = _banda(pred_te if usa_modelo else ref_te, log_te, bandas_te, ajuste_banda, L[:n_va])
    prueba = {"gradient_boosting": {**metricas(real_te, pred_te), "por_horizonte": _por_horizonte(real_te, pred_te)},
              ref: {**metricas(real_te, ref_te), "por_horizonte": _por_horizonte(real_te, ref_te)},
              "cobertura_p10_p90_pct": _cobertura(real_te, bajo_te, alto_te)}

    # previsión hasta ANIO_FIN
    h = int((pd.Timestamp(f"{ANIO_FIN}-12-01").to_period("M") - idx[-1].to_period("M")).n)
    idx_fut = idx.append(_fechas(idx[-1] + pd.offsets.MonthBegin(1), h))
    X_fut = None if ex is None else ex.camino(idx_fut, idx[-1], idx[-1] if reentrenar_todo else fin_train)
    aj_final = aj
    if reentrenar_todo:
        X_all = None if ex is None else ex.camino(idx, idx[-1], idx[-1])
        aj_final = ajustar(L, idx, cfg.atipicos, X_all, len(s), aj.params)
    log_fut, bandas_fut = recursivo(aj_final.central, L, idx_fut, cfg.atipicos, X_fut, h, aj_final.cuantiles)
    modelo_fut, ref_fut = np.exp(log_fut), _referencias(s, h)[ref]
    valor = modelo_fut if usa_modelo else ref_fut
    p10, p90 = _banda(valor, log_fut, bandas_fut, ajuste_banda, L)
    # lo que se predijo en validación y en prueba, junto al dato real (para los gráficos del informe)
    centro_val = pred_val if usa_modelo else refs_val[ref]
    bajo_val, alto_val = _banda(centro_val, log_val, bandas_val, ajuste_banda, L[:n_tr])
    evaluacion = [
        pd.DataFrame({"fecha": idx[bloq], "tipo": bloque, "valor": centro, "real": real, "p10": bajo, "p90": alto,
                      "modelo": gb, "referencia": rf})
        for bloque, bloq, centro, real, bajo, alto, gb, rf in (
            ("validacion", va, centro_val, s.iloc[va].to_numpy(), bajo_val, alto_val, pred_val, refs_val[ref]),
            ("prueba", te, pred_te if usa_modelo else ref_te, real_te, bajo_te, alto_te, pred_te, ref_te))]
    tabla = pd.concat([
        pd.DataFrame({"fecha": idx, "valor": s.to_numpy(), "tipo": "real"}),
        *evaluacion,
        pd.DataFrame({"fecha": idx_fut[len(s):], "valor": valor, "tipo": "prevision", "p10": p10, "p90": p90,
                      "modelo": modelo_fut, "referencia": ref_fut}),
    ], ignore_index=True).assign(serie=cfg.clave, unidad=cfg.unidad, metodo_app=metodo)

    met = {
        "titulo": cfg.titulo, "unidad": cfg.unidad, "meses": len(s),
        "bloques": {b: {"desde": str(idx[x][0].date()), "hasta": str(idx[x][-1].date()), "n": x.stop - x.start}
                    for b, x in (("entrenamiento", tr), ("validacion", va), ("prueba", te))},
        "variantes": {k: {"params": v["params"], "val": v["val"]} for k, v in resultado_var.items()},
        "variante_elegida": variante, "hiperparametros": aj.params,
        "cv_dentro_del_60": resultado_var[variante]["cv"],
        "validacion": {"gradient_boosting": {**resultado_var[variante]["val"],
                                             "por_horizonte": _por_horizonte(s.iloc[va].to_numpy(), pred_val)},
                       **met_refs},
        "referencia": ref, "mejora_val_pct": round(100 * mejora, 2), "usa_modelo": bool(usa_modelo),
        "metodo_app": metodo, "ajuste_conformal_banda": round(ajuste_banda, 4), "prueba": prueba, "entrenado_con": "100 %" if reentrenar_todo else "60 %",
        "anual_prevision": {int(a): round(float(v), 3) for a, v in
                            pd.Series(valor, index=idx_fut[len(s):]).groupby(lambda d: d.year).mean().items()},
    }
    exogenas[cfg.clave] = Exogena(s, aj.params)
    return met, tabla


def precio_empresa(tabla: pd.DataFrame, serie: Serie) -> tuple[pd.DataFrame, dict | None]:
    """Suma al precio mayorista el diferencial medio de los 4 últimos semestres de Eurostat
    (peajes, cargos e impuestos sin IVA) para dar el precio que pagaría el CPD."""
    if not serie.eurostat:
        return tabla, None
    e = pd.read_parquet(PROCESSED_DIR / "precios_empresa_eurostat.parquet")
    energia, banda = serie.eurostat
    e = e[(e["energia"] == energia) & (e["banda"] == banda) & (e["impuestos"] == IMPUESTOS)]
    real = tabla[tabla["tipo"] == "real"].set_index("fecha")["valor"]
    semestre = real.groupby(lambda d: f"{d.year}-S{1 if d.month <= 6 else 2}").mean()
    e = e.set_index("semestre")["eur_kwh"] * 1000
    comunes = [s for s in e.index if s in semestre.index][-4:]
    if not comunes:
        return tabla, None
    dif = float((e[comunes] - semestre[comunes]).mean())
    tabla = tabla.copy()
    for col in ("valor", "p10", "p90"):
        tabla[f"{col}_empresa"] = tabla[col] + dif
    return tabla, {"banda": banda, "impuestos": IMPUESTOS, "semestres": comunes,
                   "diferencial_eur_mwh": round(dif, 2)}


# ======================================================================= F6 clima
VARIABLES_CLIMA = {
    "temp_media_c": "Temperatura media del mes (ºC)",
    "temp_max_mes_c": "Máxima del mes (ºC)",
    "bulbo_humedo_medio_c": "Bulbo húmedo medio (ºC)",
    "bulbo_humedo_max_c": "Bulbo húmedo máximo del mes (ºC)",
    "dias_mas_35c": "Días con más de 35 ºC",
}
NO_NEGATIVAS = {"dias_mas_35c"}


def _clima_ancho(c: pd.DataFrame, var: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tabla meses x puntos de una variable y los datos fijos de cada punto."""
    c = c.assign(punto=c["lat"].round(3).astype(str) + "_" + c["lon"].round(3).astype(str))
    w = c.pivot_table(index="mes", columns="punto", values=var).sort_index()
    w.index = pd.DatetimeIndex(w.index, freq="MS")
    w = w.interpolate(limit=2).bfill(limit=1)
    pts = c.drop_duplicates("punto").set_index("punto").loc[w.columns, ["lat", "lon", "altitud_m"]]
    return w, pts


def _base_clima(Y: np.ndarray, idx: pd.DatetimeIndex, n_tr: int):
    """Climatología (media del mes en el 60 %) y tendencia lineal anual por punto (en el 60 %)."""
    meses = idx.month.to_numpy()
    clim = np.vstack([np.nanmean(Y[:n_tr][meses[:n_tr] == m], axis=0) for m in range(1, 13)])  # 12 x puntos
    anios = idx.year.to_numpy()
    anual = pd.DataFrame(Y[:n_tr]).groupby(anios[:n_tr]).mean()
    t = anual.index.to_numpy(float)
    tc = t - t.mean()
    pendiente = (anual.to_numpy() - anual.to_numpy().mean(axis=0)).T @ tc / (tc @ tc)   # por punto, por año
    return clim, pendiente, t.mean()


def _base(idx, clim, pendiente, t0):
    return clim[idx.month.to_numpy() - 1] + np.outer(idx.year.to_numpy() - t0, pendiente)


def _filas_clima(A: np.ndarray, t: int, mes: int, fijos: np.ndarray, clim_mes: np.ndarray) -> np.ndarray:
    """Variables de todos los puntos para el mes t (A = anomalías, meses x puntos)."""
    n = A.shape[1]
    return np.column_stack([np.full(n, mes), fijos, clim_mes, A[t - 1], A[t - 2], A[t - 3], A[t - 12],
                            A[t - 12:t].mean(axis=0)])


def _matriz_clima(A, idx, fijos, clim, desde, hasta):
    F, y = [], []
    for t in range(max(desde, 12), hasta):
        F.append(_filas_clima(A, t, idx[t].month, fijos, clim[idx[t].month - 1]))
        y.append(A[t])
    return np.vstack(F), np.concatenate(y)


def _recursivo_clima(central, otros: dict, A_hist: np.ndarray, idx, fijos, clim, h: int):
    """Anomalías previstas de h meses (camino central) y, sobre él, los cuantiles."""
    A = np.vstack([A_hist, np.full((h, A_hist.shape[1]), np.nan)])
    n = len(A_hist)
    extra = {k: np.zeros((h, A_hist.shape[1])) for k in otros}
    for t in range(n, n + h):
        F = _filas_clima(A, t, idx[t].month, fijos, clim[idx[t].month - 1])
        A[t] = central.predict(F)
        for k, m in otros.items():
            extra[k][t - n] = m.predict(F)
    return A[n:], extra


def _gb_clima(params, cuantil=None):
    extra = {"loss": "quantile", "quantile": cuantil} if cuantil else {}
    return HistGradientBoostingRegressor(random_state=SEMILLA, categorical_features=[0], **params, **extra)


def evaluar_clima(c: pd.DataFrame, var: str, reentrenar_todo: bool) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    W, pts = _clima_ancho(c, var)
    idx, Y = W.index, W.to_numpy()
    tr, va, te = particion_temporal(len(idx))
    n_tr, n_va = tr.stop, va.stop
    clim, pend, t0 = _base_clima(Y, idx, n_tr)
    B = _base(idx, clim, pend, t0)
    A = Y - B
    fijos = pts[["lat", "lon", "altitud_m"]].to_numpy()

    def recorte(v):
        return np.clip(v, 0, None) if var in NO_NEGATIVAS else v

    # hiperparámetros dentro del 60 %: entrenar hasta n_tr - 36 y prever los 36 meses siguientes
    corte = n_tr - 36
    pruebas = []
    F, y = _matriz_clima(A, idx, fijos, clim, 0, corte)
    for p in REJILLA_CLIMA:
        m = _gb_clima(p).fit(F, y)
        pa, _ = _recursivo_clima(m, {}, A[:corte], idx, fijos, clim, 36)
        pruebas.append({"params": p, "mae_cv": float(np.mean(np.abs(pa - A[corte:n_tr])))})
    params = min(pruebas, key=lambda r: r["mae_cv"])["params"]

    def entrenar(hasta):
        F, y = _matriz_clima(A, idx, fijos, clim, 0, hasta)
        return _gb_clima(params).fit(F, y), {k: _gb_clima(params, k).fit(F, y) for k in CUANTILES}

    def prever(A_hist, idx_total, h, modelos):
        """Camino central del modelo y cuantiles sobre él (en ºC o días, sin recortar)."""
        cen, qs = modelos
        n = len(A_hist)
        pa, ex = _recursivo_clima(cen, qs, A_hist, idx_total, fijos, clim, h)
        base = _base(idx_total[n:n + h], clim, pend, t0)
        return base + pa, {k: base + v for k, v in ex.items()}

    def referencias(Y_hist, idx_obj):
        """Referencias sin modelo para los meses idx_obj: climatología + tendencia (del 60 %) y
        media de cada mes en los 3 últimos años de la historia."""
        meses = idx_obj.month.to_numpy()
        ult = Y_hist[-36:]
        m_ult = idx[len(Y_hist) - len(ult):len(Y_hist)].month.to_numpy()
        return {"climatologia_tendencia": _base(idx_obj, clim, pend, t0),
                "media_mensual_3a": np.vstack([np.nanmean(ult[m_ult == m], axis=0) for m in meses])}

    def banda(centro, central, qs, ajuste):
        a, b = np.minimum(qs[CUANTILES[0]] - central, 0), np.maximum(qs[CUANTILES[1]] - central, 0)
        return (recorte(np.minimum(centro + a - ajuste, centro)),
                recorte(np.maximum(centro + b + ajuste, centro)))

    def met(real, pred):
        return metricas(real.ravel(), recorte(pred).ravel())

    modelos = entrenar(n_tr)
    p_val, q_val = prever(A[:n_tr], idx, n_va - n_tr, modelos)
    r_val = referencias(Y[:n_tr], idx[n_tr:n_va])
    m_val = {"gradient_boosting": met(Y[n_tr:n_va], p_val), **{k: met(Y[n_tr:n_va], v) for k, v in r_val.items()}}
    ref = min(r_val, key=lambda k: m_val[k]["rmse"])
    mejora = 1 - m_val["gradient_boosting"]["rmse"] / m_val[ref]["rmse"]
    usa_modelo = mejora >= MEJORA_MINIMA
    metodo = "gradient_boosting" if usa_modelo else ref

    # banda calibrada en validación (conformal): cuánto ensanchar el margen de los cuantiles
    c_val = p_val if usa_modelo else r_val[ref]
    a_val, b_val = np.minimum(q_val[CUANTILES[0]] - p_val, 0), np.maximum(q_val[CUANTILES[1]] - p_val, 0)
    real_val = Y[n_tr:n_va]
    ajuste = _cuantil_conformal(np.maximum(c_val + a_val - real_val, real_val - (c_val + b_val)).ravel())

    # prueba, una vez, con el modelo del 60 %; banda alrededor del método que usa la aplicación
    p_te, q_te = prever(A[:n_va], idx, len(idx) - n_va, modelos)
    ref_te = referencias(Y[:n_va], idx[n_va:])[ref]
    real_te = Y[n_va:]
    bajo, alto = banda(p_te if usa_modelo else ref_te, p_te, q_te, ajuste)
    m_te = {"gradient_boosting": met(real_te, p_te), ref: met(real_te, ref_te),
            "cobertura_p10_p90_pct": _cobertura(real_te, bajo, alto)}
    if var == "temp_max_mes_c":   # ¿avisa el p90 de los meses que de verdad pasaron de 35 ºC?
        caluroso, aviso = real_te > 35, alto > 35
        m_te["aviso_meses_mas_35c"] = {
            "reales": int(caluroso.sum()), "avisados": int(aviso.sum()),
            "recall_pct": float(100 * (aviso & caluroso).sum() / max(caluroso.sum(), 1)),
            "precision_pct": float(100 * (aviso & caluroso).sum() / max(aviso.sum(), 1))}

    # previsión hasta ANIO_FIN con toda la historia como retardos
    h = int((pd.Timestamp(f"{ANIO_FIN}-12-01").to_period("M") - idx[-1].to_period("M")).n)
    idx_total = idx.append(_fechas(idx[-1] + pd.offsets.MonthBegin(1), h))
    p_fut, q_fut = prever(A, idx_total, h, entrenar(len(idx)) if reentrenar_todo else modelos)
    centro = recorte(p_fut if usa_modelo else referencias(Y, idx_total[len(idx):])[ref])
    p10, p90 = banda(centro, p_fut, q_fut, ajuste)
    tabla = pd.DataFrame({
        "punto": np.tile(pts.index.to_numpy(), h), "fecha": np.repeat(idx_total[len(idx):], len(pts)),
        "p10": p10.ravel(), "p50": centro.ravel(), "p90": p90.ravel(),
    }).merge(pts.reset_index(), on="punto").assign(variable=var, metodo_app=metodo)
    prueba = pd.DataFrame({
        "punto": np.tile(pts.index.to_numpy(), len(real_te)), "fecha": np.repeat(idx[n_va:], len(pts)),
        "real": real_te.ravel(), "valor": recorte(p_te if usa_modelo else ref_te).ravel(),
        "modelo": recorte(p_te).ravel(), "referencia": recorte(ref_te).ravel(),
        "p10": bajo.ravel(), "p90": alto.ravel(),
    }).merge(pts.reset_index(), on="punto").assign(variable=var, metodo_app=metodo)

    metrica = {"titulo": VARIABLES_CLIMA[var], "puntos": int(len(pts)), "meses": len(idx),
               "bloques": {b: {"desde": str(idx[x][0].date()), "hasta": str(idx[x][-1].date()), "n": x.stop - x.start}
                           for b, x in (("entrenamiento", tr), ("validacion", va), ("prueba", te))},
               "hiperparametros": params, "cv_dentro_del_60": pruebas, "validacion": m_val, "referencia": ref,
               "mejora_val_pct": round(100 * mejora, 2), "usa_modelo": bool(usa_modelo), "metodo_app": metodo,
               "ajuste_conformal_banda": round(ajuste, 3), "prueba": m_te, "tendencia_media_por_decada": round(float(10 * np.mean(pend)), 3),
               "entrenado_con": "100 %" if reentrenar_todo else "60 %"}
    return metrica, tabla, prueba


# ======================================================================= reglas de refrigeración
# Supuestos (ASHRAE TC 9.9, clase A1: aire de entrada 18-27 ºC recomendado, 32 ºC máximo
# admisible) y aproximaciones típicas de cada sistema. Se citan en la memoria.
LIMITE_ADMISIBLE_C = 32.0
MODOS = {
    # modo: (variable que lo limita, aproximación en ºC, PUE típico, WUE L/kWh)
    "aire_exterior": ("temp_max_mes_c", 2.0, 1.15, 0.05),
    "adiabatica": ("bulbo_humedo_max_c", 4.0, 1.25, 0.8),
    "enfriadoras": ("temp_max_mes_c", None, 1.5, 0.1),
}
LIMITE_ENFRIADORAS_C = 43.0     # por encima, las enfriadoras pierden capacidad


def semaforo(p50: np.ndarray, p90: np.ndarray, limite: float) -> np.ndarray:
    """verde: ni en un año caluroso (p90) se pasa del límite; ámbar: solo en uno caluroso;
    rojo: se pasa en un año normal (p50)."""
    return np.where(p90 <= limite, "verde", np.where(p50 <= limite, "ambar", "rojo"))


def calendario(clima: pd.DataFrame) -> pd.DataFrame:
    """Por punto y mes del año (media de los 10 últimos años previstos): riesgo de cada modo
    de refrigeración y el más barato que es seguro (verde)."""
    c = clima[clima["fecha"].dt.year > ANIO_FIN - 10].assign(mes=lambda d: d["fecha"].dt.month)
    g = c.groupby(["punto", "lat", "lon", "mes", "variable"])[["p50", "p90"]].mean().unstack("variable")
    out = g.index.to_frame(index=False)
    for modo, (var, aprox, _, _) in MODOS.items():
        limite = LIMITE_ENFRIADORAS_C if aprox is None else LIMITE_ADMISIBLE_C - aprox
        out[f"riesgo_{modo}"] = semaforo(g[("p50", var)].to_numpy(), g[("p90", var)].to_numpy(), limite)
    verdes = [out[f"riesgo_{m}"] == "verde" for m in MODOS]
    out["modo_recomendado"] = np.select(verdes, list(MODOS), default="enfriadoras")
    out["pue_mes"] = out["modo_recomendado"].map({m: v[2] for m, v in MODOS.items()})
    out["wue_l_kwh_mes"] = out["modo_recomendado"].map({m: v[3] for m, v in MODOS.items()})
    out["temp_max_p90_c"] = g[("p90", "temp_max_mes_c")].to_numpy().round(1)
    out["bulbo_humedo_max_p90_c"] = g[("p90", "bulbo_humedo_max_c")].to_numpy().round(1)
    return out


MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def tramos(modos_por_mes: list[str]) -> str:
    """Modo de cada mes (enero a diciembre) -> 'aire_exterior: nov-abr; adiabatica: may-jun, sep-oct; ...'.
    Los tramos que cruzan el fin de año se unen (noviembre a abril)."""
    n = len(modos_por_mes)
    inicio = next((i for i in range(n) if modos_por_mes[i] != modos_por_mes[i - 1]), 0)
    grupos: list[list[int]] = []
    for i in ((inicio + k) % n for k in range(n)):
        if grupos and modos_por_mes[grupos[-1][-1]] == modos_por_mes[i]:
            grupos[-1].append(i)
        else:
            grupos.append([i])
    if len(grupos) == 1:
        return f"{modos_por_mes[0]}: todo el año"
    partes: dict[str, list[tuple[int, str]]] = {}
    for gr in grupos:
        texto = MESES[gr[0]] if len(gr) == 1 else f"{MESES[gr[0]]}-{MESES[gr[-1]]}"
        partes.setdefault(modos_por_mes[gr[0]], []).append((min(gr), texto))
    # primero el modo que incluye enero; dentro de cada modo, los tramos por orden del año
    orden = sorted(partes.items(), key=lambda kv: min(m for m, _ in kv[1]))
    return "; ".join(f"{modo}: {', '.join(x for _, x in sorted(v))}" for modo, v in orden)


# ======================================================================= informe
def _f(v, d=2):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def informe(res: dict) -> str:
    L = ["# 10 · Modelos de previsión con gradient boosting (F1-F6)", "",
         f"Generado por `python -m src.models.prevision` el {res['fecha']}. Plan en "
         "[09_plan_modelos.md](09_plan_modelos.md); métricas completas en "
         "[modelo/metricas_prevision.json](modelo/metricas_prevision.json). Explicación para el equipo, con "
         "gráficos, en [11_modelos_explicados.md](11_modelos_explicados.md).", "",
         "## Cómo se ha hecho", "",
         "- **Un solo algoritmo** para las seis previsiones: `HistGradientBoostingRegressor` de scikit-learn.",
         "- **Reserva 60/20/20 por orden de tiempo.** El modelo se **entrena solo con el 60 %** más antiguo; "
         "los hiperparámetros se eligen dentro de ese 60 % (validación cruzada temporal). El 20 % de validación "
         "decide si la aplicación usa el modelo o la referencia sin modelo (regla del 5 % de "
         "`forecasting.py`). El último 20 % (prueba) se mira una vez, **con el mismo modelo del 60 %**: los meses "
         "de validación solo entran como historia (retardos), no para reentrenar.",
         "- **Cada bloque se prevé entero de una vez** (recursivo: cada mes previsto alimenta al siguiente), "
         "porque al proyecto le interesa el largo plazo.",
         "- **Los árboles no extrapolan:** F1-F5 predicen cada mes respecto a la media del último año (en "
         "logaritmo), con salvaguardas para que la previsión recursiva no se dispare; F6 predice la anomalía "
         "sobre la climatología y la tendencia de cada punto (ajustadas con el 60 %).",
         "- **Bandas p10-p90:** gradient boosting con pérdida cuantil, calibrado en validación (conformal) para "
         "cubrir el 80 % y centrado en el método que usa la aplicación. La prueba mide si de verdad lo cubre.",
         f"- **Previsión hasta {ANIO_FIN}** con el modelo entrenado con el {res['entrenado_con']} de los datos.", "",
         "## F1-F5 · Series mensuales", "",
         "| serie | entrenamiento | validación | prueba | GB val (RMSE) | mejor referencia val (RMSE) | "
         "¿usa el modelo? | GB prueba (MAPE %) | referencia prueba (MAPE %) | cobertura p10-p90 en prueba |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for k, m in res["series"].items():
        b = m["bloques"]
        gb_v, ref_v = m["validacion"]["gradient_boosting"], m["validacion"][m["referencia"]]
        gb_t, ref_t = m["prueba"]["gradient_boosting"], m["prueba"][m["referencia"]]
        cob = m["prueba"]["cobertura_p10_p90_pct"]
        L.append(f"| {k} ({m['unidad']}) | {b['entrenamiento']['desde'][:7]} → {b['entrenamiento']['hasta'][:7]} | "
                 f"{b['validacion']['desde'][:7]} → {b['validacion']['hasta'][:7]} | "
                 f"{b['prueba']['desde'][:7]} → {b['prueba']['hasta'][:7]} | {_f(gb_v['rmse'])} | "
                 f"{_f(ref_v['rmse'])} ({m['referencia']}) | {'sí' if m['usa_modelo'] else 'no'} "
                 f"({_f(m['mejora_val_pct'], 1)} %) | {_f(gb_t['mape'], 1)} | {_f(ref_t['mape'], 1)} | "
                 f"{_f(cob, 0)} % |")
    L += ["", "«¿Usa el modelo?»: sí si en validación baja el RMSE de la mejor referencia al menos un "
          f"{int(MEJORA_MINIMA * 100)} % (entre paréntesis, la mejora). La decisión no se cambia mirando la prueba.", ""]
    for k, m in res["series"].items():
        an = m["anual_prevision"]
        anios = [a for a in (2027, 2030, ANIO_FIN) if a in an]
        texto = (f"- **{m['titulo']}**: la aplicación usa `{m['metodo_app']}`; media prevista "
                 + ", ".join(f"{a}: {_f(an[a])} {m['unidad']}" for a in anios))
        if m.get("empresa"):
            texto += (f". Precio para el CPD: + {_f(m['empresa']['diferencial_eur_mwh'])} €/MWh de peajes, cargos e "
                      f"impuestos (Eurostat, {m['empresa']['banda']})")
        L.append(texto + ".")
    L += ["", "## F6 · Clima de cada mes (150 puntos)", "",
          "| variable | GB val (MAE) | mejor referencia val (MAE) | ¿usa el modelo? | GB prueba (MAE) | "
          "referencia prueba (MAE) | cobertura p10-p90 en prueba |", "|---|---|---|---|---|---|---|"]
    for m in res["clima"].values():
        gv, rv = m["validacion"]["gradient_boosting"], m["validacion"][m["referencia"]]
        gt, rt = m["prueba"]["gradient_boosting"], m["prueba"][m["referencia"]]
        L.append(f"| {m['titulo']} | {_f(gv['mae'])} | {_f(rv['mae'])} ({m['referencia']}) | "
                 f"{'sí' if m['usa_modelo'] else 'no'} ({_f(m['mejora_val_pct'], 1)} %) | {_f(gt['mae'])} | "
                 f"{_f(rt['mae'])} | {_f(m['prueba']['cobertura_p10_p90_pct'], 0)} % |")
    b = next(iter(res["clima"].values()))["bloques"]
    L += ["", f"Bloques: entrenamiento {b['entrenamiento']['desde'][:7]} → {b['entrenamiento']['hasta'][:7]}, "
          f"validación {b['validacion']['desde'][:7]} → {b['validacion']['hasta'][:7]}, prueba "
          f"{b['prueba']['desde'][:7]} → {b['prueba']['hasta'][:7]}."]
    tm = res["clima"].get("temp_max_mes_c", {}).get("prueba", {}).get("aviso_meses_mas_35c")
    if tm:
        L += ["", f"**Aviso de calor en prueba:** de {tm['reales']} meses-punto que pasaron de 35 ºC, el cuantil 90 "
              f"avisó del {_f(tm['recall_pct'], 0)} % (precisión del aviso: {_f(tm['precision_pct'], 0)} %)."]
    cal = res.get("calendario")
    if cal:
        L += ["", "## Calendario de refrigeración (reglas sobre F6)", "",
              f"Por punto y mes, media de {ANIO_FIN - 9}-{ANIO_FIN}. Un modo es **verde** si ni en un año caluroso "
              f"(p90) el aire de entrada a los servidores pasa de {LIMITE_ADMISIBLE_C:.0f} ºC (ASHRAE A1), "
              "**ámbar** si solo en un año caluroso y **rojo** si también en uno normal. Cada mes se recomienda el "
              "modo verde más barato (aire exterior, después adiabática, después enfriadoras).", "",
              "| modo recomendado | % de meses-punto |", "|---|---|"]
        for modo, pct in cal["reparto_pct"].items():
            L.append(f"| {modo} | {_f(pct, 1)} % |")
        L += ["", "Ejemplos (punto de la rejilla más cercano):", ""]
        L += [f"- **{nombre}:** {texto}" for nombre, texto in cal["ejemplos"].items()]
    estrechas = [k for k, m in res["series"].items() if m["prueba"]["cobertura_p10_p90_pct"] < 60]
    anchas = [k for k, m in res["series"].items() if m["prueba"]["cobertura_p10_p90_pct"] > 95]
    L += ["", "## Limitaciones", "",
          "- La prueba de F1-F5 cubre unos 2,5 años; más allá la previsión es una extrapolación."]
    if estrechas:
        L.append(f"- Banda demasiado estrecha en {', '.join(estrechas)}: el bloque de validación con el que se "
                 "calibra fue más tranquilo que la prueba, así que la incertidumbre real es mayor que la mostrada.")
    if anchas:
        L.append(f"- Banda muy ancha en {', '.join(anchas)}: la validación cae en la crisis energética de "
                 "2021-2023; el precio a largo plazo es muy incierto y la aplicación debe tratarlo como escenarios.")
    L += [
          "- F6 no predice el tiempo de un día concreto, sino cómo será cada mes. Para avisar de una ola de calor "
          "la semana que viene hace falta un servicio de previsión meteorológica.",
          "- Los umbrales de refrigeración, PUE y WUE son supuestos de la literatura (ASHRAE, fabricantes).", ""]
    return "\n".join(L)


# ======================================================================= run
EJEMPLOS = {"Madrid": (40.42, -3.70), "Barcelona": (41.39, 2.17), "Sevilla": (37.39, -5.98),
            "Zaragoza": (41.65, -0.88), "Bilbao": (43.26, -2.93)}


def run(reentrenar_todo: bool = False) -> dict:
    res = {"fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "algoritmo": "HistGradientBoostingRegressor",
           "entrenado_con": "100 %" if reentrenar_todo else "60 %", "series": {}, "clima": {}}
    exogenas: dict[str, Exogena] = {}
    tablas = []
    for cfg in SERIES:
        met, tabla = evaluar_serie(cfg, exogenas, reentrenar_todo)
        tabla, emp = precio_empresa(tabla, cfg)
        if emp:
            met["empresa"] = emp
        res["series"][cfg.clave] = met
        tablas.append(tabla)
        log.info("%s: GB val RMSE %.3f, referencia %.3f (%s); prueba MAPE %.2f %%", cfg.clave,
                 met["validacion"]["gradient_boosting"]["rmse"], met["validacion"][met["referencia"]]["rmse"],
                 met["referencia"], met["prueba"]["gradient_boosting"]["mape"])
    write_parquet_atomic(pd.concat(tablas, ignore_index=True), SALIDA_SERIES)

    c = pd.read_parquet(PROCESSED_DIR / "clima_refrigeracion_puntos.parquet")
    c["mes"] = pd.to_datetime(c["mes"])
    clima, clima_prueba = [], []
    for var in VARIABLES_CLIMA:
        met, tabla, prueba = evaluar_clima(c, var, reentrenar_todo)
        res["clima"][var] = met
        clima.append(tabla)
        clima_prueba.append(prueba)
        log.info("F6 %s: GB val MAE %.3f, referencia %.3f; prueba MAE %.3f", var,
                 met["validacion"]["gradient_boosting"]["mae"], met["validacion"][met["referencia"]]["mae"],
                 met["prueba"]["gradient_boosting"]["mae"])
    clima = pd.concat(clima, ignore_index=True)
    write_parquet_atomic(clima, SALIDA_CLIMA)
    write_parquet_atomic(pd.concat(clima_prueba, ignore_index=True), SALIDA_CLIMA_PRUEBA)

    cal = calendario(clima)
    write_parquet_atomic(cal, SALIDA_CALENDARIO)
    textos = cal.sort_values("mes").groupby("punto")["modo_recomendado"].apply(list).apply(tramos)
    puntos = cal.drop_duplicates("punto").set_index("punto")[["lat", "lon"]]
    ejemplos = {}
    for nombre, (la, lo) in EJEMPLOS.items():
        p = ((puntos["lat"] - la) ** 2 + (puntos["lon"] - lo) ** 2).idxmin()
        ejemplos[nombre] = textos[p]
    res["calendario"] = {"reparto_pct": (100 * cal["modo_recomendado"].value_counts(normalize=True)).round(1).to_dict(),
                         "ejemplos": ejemplos}

    METRICAS.parent.mkdir(parents=True, exist_ok=True)
    METRICAS.write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    INFORME.write_text(informe(res), encoding="utf-8")
    log.info("Previsiones en %s, %s y %s", SALIDA_SERIES.name, SALIDA_CLIMA.name, SALIDA_CALENDARIO.name)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Modelos de previsión F1-F6 con gradient boosting")
    ap.add_argument("--reentrenar-todo", action="store_true",
                    help="reentrenar con el 100 %% solo para la previsión final (las métricas no cambian)")
    run(ap.parse_args().reentrenar_todo)
