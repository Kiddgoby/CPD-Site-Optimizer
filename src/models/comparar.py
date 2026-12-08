"""
Prueba común para comparar los modelos de todo el grupo.

Cada integrante deja sus modelos en src/models/candidatos/<su_nombre>.py (ver
_plantilla.py). Este script los encuentra solos, los pasa todos por la MISMA
partición y las MISMAS métricas y saca una tabla por tarea. Así la elección del
modelo se hace con datos y no a ojo.

Reglas iguales para todos:
- Series en el tiempo (temperatura, lluvia, calor, humedad, precio, demanda) y
  población: partición 60/20/20 en orden temporal. Cada candidato se entrena
  con el 60 % más antiguo y predice el 20 % siguiente (validación); después se
  entrena con el 80 % y predice el último 20 % (prueba).
- Viabilidad (clasificación de municipios): no hay fechas, así que se usa la
  partición 60/20/20 por provincias de src/models/split.py, la misma del
  clasificador.
- Cada tarea lleva referencias sin modelo (repetir el último año, la media de
  cada mes, ordenar por población...). Un modelo solo merece la pena si baja
  el error de la mejor referencia al menos un 5 % en validación.
- El ganador se decide en VALIDACIÓN. La prueba se enseña para ver si el
  resultado se mantiene, pero no se usa para elegir (si se eligiera mirando la
  prueba, la prueba dejaría de ser una prueba).

No hace falta que todos hagan modelos de lo mismo:
- Una tarea con candidatos de una sola persona se compara igual contra las
  referencias.
- Si alguien predice algo nuevo, lo define en su fichero (TAREAS) y entra en la
  comparación con las mismas reglas.
- Un candidato que falla no para la comparación: sale en la tabla como error.

Salidas:
- docs/comparacion/resultados.csv y resultados.json (todas las cifras)
- docs/comparacion/informe.md (tablas y ganador por tarea)
- docs/img/comparacion/resumen.png (mejora de cada candidato sobre la referencia)

Uso:
  python -m src.models.comparar                     # todas las tareas y todos los candidatos
  python -m src.models.comparar --tarea demanda     # solo una tarea (se puede repetir)
  python -m src.models.comparar --autor Yixin       # solo los candidatos de alguien (y las referencias)
  python -m src.models.comparar --listar            # qué tareas y candidatos hay, sin evaluar
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import pkgutil
import sys
import time
import traceback
import warnings
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Callable

import matplotlib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from config.settings import PROCESSED_DIR, RAW_DIR, ROOT_DIR, WAREHOUSE_DIR
from src.ingest.common import DataValidationError, log

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SALIDA = ROOT_DIR / "docs" / "comparacion"
FIGURAS = ROOT_DIR / "docs" / "img" / "comparacion"
REPARTO = (0.6, 0.2, 0.2)
MEJORA_MINIMA = 0.05
KS = (25, 50, 100)
TIPOS = ("serie", "panel", "clasificacion")
NOMBRE_BLOQUE = {"entrenamiento": "entrenamiento", "validacion": "validación", "prueba": "prueba"}

CLIMA_MENSUAL = PROCESSED_DIR / "clima_mensual_puntos.parquet"
NASA = RAW_DIR / "nasa_power"
PRECIO_DIARIO = PROCESSED_DIR / "precio_diario.parquet"
PRECIO_HORA = PROCESSED_DIR / "ree_precio_hora.parquet"
DEMANDA = PROCESSED_DIR / "ree_demanda_mensual.parquet"
POBLACION = PROCESSED_DIR / "municipio_poblacion_serie.parquet"
UMBRAL_CALOR_C = 35.0


# ------------------------------------------------------------------ métricas y partición
def metricas_regresion(y, yhat) -> dict:
    """MAE, RMSE, MAPE (%), R² y sesgo (media de predicho - real). El MAPE ignora los valores reales 0."""
    y, yhat = np.asarray(y, float).ravel(), np.asarray(yhat, float).ravel()
    e = y - yhat
    mse = float(np.mean(e ** 2))
    no_cero = np.abs(y) > 1e-9
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return {"mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(mse)),
            "mape": float(100 * np.mean(np.abs(e[no_cero] / y[no_cero]))) if no_cero.any() else float("nan"),
            "r2": float(1 - np.sum(e ** 2) / ss_tot) if ss_tot > 0 else float("nan"),
            "sesgo": float(np.mean(-e))}


def metricas_clasificacion(y, score) -> dict:
    """PR-AUC (principal), ROC-AUC y precisión/cobertura entre los k municipios mejor puntuados."""
    y, score = np.asarray(y).astype(int), np.asarray(score, float)
    out = {"pr_auc": float(average_precision_score(y, score)), "roc_auc": float(roc_auc_score(y, score))}
    orden = np.argsort(-score, kind="stable")
    for k in KS:
        aciertos = y[orden[:k]].sum()
        out[f"precision@{k}"] = float(aciertos / k)
        out[f"recall@{k}"] = float(aciertos / max(y.sum(), 1))
    return out


def particion_temporal(n: int, reparto=REPARTO) -> tuple[slice, slice, slice]:
    """Índices de entrenamiento, validación y prueba, en orden temporal (60/20/20)."""
    if n < 10:
        raise DataValidationError(f"Serie demasiado corta para 60/20/20: {n} puntos")
    n_train = int(round(reparto[0] * n))
    n_val = int(round(reparto[1] * n))
    return slice(0, n_train), slice(n_train, n_train + n_val), slice(n_train + n_val, n)


# ------------------------------------------------------------------ tareas y candidatos
@dataclass
class Tarea:
    nombre: str
    tipo: str                        # "serie", "panel" o "clasificacion"
    cargar: Callable                 # serie: pd.Series con índice de fechas; panel: DataFrame lugares x años;
    #                                  clasificacion: dict con X, y, bloque ("train"/"val"/"test")
    descripcion: str
    unidad: str = ""
    no_negativa: bool = False        # recorta a 0 las predicciones (lluvia, días, población)
    referencias: list = field(default_factory=list)
    origen: str = "comparar.py"


@dataclass
class Candidato:
    tarea: str
    nombre: str
    autor: str
    predecir: Callable
    descripcion: str = ""
    sin_modelo: bool = False         # True: es una regla sin entrenar (como las referencias)
    origen: str = ""


# -- referencias sin modelo (las mismas para todos)
def _ultimo_ciclo(m: int):
    return lambda s, h: np.resize(s.to_numpy()[-m:], h)


def _media_ciclo(m: int, ciclos: int | None = None):
    def f(s, h):
        v = s.to_numpy()
        pos = np.arange(len(v)) % m
        if ciclos:
            v, pos = v[-ciclos * m:], pos[-ciclos * m:]
        medias = pd.Series(v).groupby(pos).mean()
        return medias.reindex(np.arange(len(s), len(s) + h) % m).to_numpy()
    return f


def _media_ultimos(n: int | None):
    return lambda s, h: np.full(h, s.to_numpy()[-n:].mean() if n else s.to_numpy().mean())


def _pob_ultimo(H, h):
    return np.repeat(H[:, -1:], h, axis=1)


def _pob_crecimiento(anios: int | None):
    def f(H, h):
        a = (H.shape[1] - 1) if anios is None else min(anios, H.shape[1] - 1)
        ini, fin = H[:, -a - 1], H[:, -1]
        g = np.where(ini > 0, (fin / np.where(ini > 0, ini, 1)) ** (1 / a), 1.0)
        g = np.nan_to_num(g, nan=1.0, posinf=1.0)
        return H[:, -1:] * g[:, None] ** np.arange(1, h + 1)[None, :]
    return f


def _ordenar_por_poblacion(X_train, y_train, X_eval):
    col = "log_poblacion" if "log_poblacion" in X_eval else "poblacion"
    return X_eval[col].fillna(0).to_numpy()


def _refs_mensuales():
    return [("ingenuo_estacional", _ultimo_ciclo(12), "Repite los 12 últimos meses"),
            ("media_mensual", _media_ciclo(12), "Media histórica de cada mes"),
            ("media_mensual_3a", _media_ciclo(12, 3), "Media de cada mes en los 3 últimos años")]


def _refs_diarias():
    return [("ultimo_valor", _media_ultimos(1), "El valor del último día"),
            ("media_30_dias", _media_ultimos(30), "Media de los últimos 30 días"),
            ("ingenuo_semanal", _ultimo_ciclo(7), "Repite la última semana"),
            ("media_historica", _media_ultimos(None), "Media de todo el histórico")]


# -- cargadores de datos (usan los ficheros de main; si existen los de la rama de forecasting, los aprovechan)
def _clima_puntos() -> pd.DataFrame:
    if CLIMA_MENSUAL.exists():
        return pd.read_parquet(CLIMA_MENSUAL)
    from src.etl.clima_historico import carpeta_periodo, serie_diaria
    carpeta = carpeta_periodo()
    if carpeta is None:
        raise FileNotFoundError(f"Sin datos de NASA POWER en {NASA} (python -m src.ingest.run_all --only clima_historico)")
    filas = []
    for f in sorted(carpeta.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        d = serie_diaria(j["properties"]["parameter"])
        g = d.groupby(d.index.to_period("M"))
        m = pd.DataFrame({
            "temp_media_c": g["T2M"].mean(),
            "precipitacion_mm": g["PRECTOTCORR"].sum(min_count=25) if "PRECTOTCORR" in d else np.nan,
            "humedad_media_pct": g["RH2M"].mean() if "RH2M" in d else np.nan,
            "dias_calor_extremo": g["T2M_MAX"].apply(lambda s: int((s > UMBRAL_CALOR_C).sum()))
            if "T2M_MAX" in d else np.nan,
            "dias_con_dato": g["T2M"].count()})
        m = m[m["dias_con_dato"] >= 25]
        m.index = m.index.to_timestamp()
        filas.append(m.rename_axis("mes").reset_index())
    if not filas:
        raise DataValidationError(f"No hay puntos NASA POWER en {carpeta}")
    return pd.concat(filas, ignore_index=True)


_CACHE: dict = {}


def _serie_clima(col: str) -> Callable[[], pd.Series]:
    def f() -> pd.Series:
        if "clima" not in _CACHE:
            _CACHE["clima"] = _clima_puntos()
        s = _CACHE["clima"].groupby("mes")[col].mean().sort_index()
        s.index = pd.DatetimeIndex(pd.to_datetime(s.index), freq="MS")
        return s.rename(col)
    return f


def cargar_precio() -> pd.Series:
    if PRECIO_DIARIO.exists():
        p = pd.read_parquet(PRECIO_DIARIO)
        p = p[p["tipo"] == "spot"].assign(fecha=lambda d: pd.to_datetime(d["fecha"]))
        s = p.set_index("fecha")["precio_medio"]
    elif PRECIO_HORA.exists():
        h = pd.read_parquet(PRECIO_HORA).dropna(subset=["precio_eur_mwh"])
        h = h[h["tipo"] == "spot"].assign(fecha=lambda d: pd.to_datetime(d["fecha"]))
        g = h.groupby("fecha")["precio_eur_mwh"].agg(["mean", "count"])
        s = g.loc[g["count"] >= 20, "mean"]
    else:
        raise FileNotFoundError(f"Falta {PRECIO_HORA}: python -m src.etl.electricidad")
    s = s.sort_index()
    s = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="D")).interpolate(limit=3).dropna()
    s.index = pd.DatetimeIndex(s.index, freq="D")
    return s.rename("precio_eur_mwh")


def cargar_demanda(corte: pd.Period | None = None) -> pd.Series:
    d = pd.read_parquet(DEMANDA)
    if corte is not None:
        from src.models.demanda_yixin import cargar_serie
        return cargar_serie(d, corte).to_timestamp()
    s = d.assign(mes=pd.to_datetime(d["mes"])).set_index("mes")["demanda_mwh"].sort_index() / 1e3  # GWh
    ultimo = s.index[-1]                           # el mes en curso viene a medias: fuera
    mismos = s[(s.index.month == ultimo.month) & (s.index < ultimo)]
    if len(mismos) and s.iloc[-1] < 0.8 * mismos.min():
        s = s.iloc[:-1]
    s.index = pd.DatetimeIndex(s.index, freq="MS")
    return s.rename("demanda_gwh")


def cargar_poblacion() -> pd.DataFrame:
    p = pd.read_parquet(POBLACION)
    w = p.pivot_table(index="ine", columns="anio", values="poblacion").astype(float)
    w = w.interpolate(axis=1, limit_area="inside").bfill(axis=1, limit=2).dropna()
    w.index = w.index.astype(str)
    return w


def cargar_viabilidad(movilidad: Path | None = None) -> dict:
    from src.models import split
    df = split.cargar_modelo()
    if movilidad is not None:
        from src.models.catboost_yixin import unir_movilidad
        df = unir_movilidad(df, movilidad)
    partes = split.particionar(df)
    bloque = pd.Series("", index=df.index)
    for b, d in partes.items():
        bloque.loc[d.index] = b
    quitar = set(split.FUGA + split.NO_PREDICTORAS + [split.ETIQUETA])
    cols = [c for c in df.columns if c not in quitar and pd.api.types.is_numeric_dtype(df[c])]
    return {"X": df[cols], "y": df[split.ETIQUETA].astype(int), "bloque": bloque}


def tareas_base() -> dict[str, Tarea]:
    mens, dia = _refs_mensuales(), _refs_diarias()
    pan = [("ultimo_valor", _pob_ultimo, "La población del último año"),
           ("crecimiento_medio", _pob_crecimiento(None), "Crecimiento anual medio de todo el histórico"),
           ("crecimiento_3a", _pob_crecimiento(3), "Crecimiento anual medio de los 3 últimos años")]
    return {t.nombre: t for t in [
        Tarea("temperatura", "serie", _serie_clima("temp_media_c"), "Temperatura media mensual de España", "°C",
              referencias=mens),
        Tarea("lluvia", "serie", _serie_clima("precipitacion_mm"), "Lluvia mensual (media de la rejilla)", "mm",
              no_negativa=True, referencias=mens),
        Tarea("calor_extremo", "serie", _serie_clima("dias_calor_extremo"),
              "Días al mes con máxima por encima de 35 °C", "días", no_negativa=True, referencias=mens),
        Tarea("humedad", "serie", _serie_clima("humedad_media_pct"), "Humedad relativa media mensual", "%",
              referencias=mens),
        Tarea("precio", "serie", cargar_precio, "Precio spot medio diario", "€/MWh", referencias=dia),
        Tarea("demanda", "serie", cargar_demanda, "Demanda eléctrica mensual de España", "GWh",
              no_negativa=True, referencias=mens),
        Tarea("poblacion", "panel", cargar_poblacion, "Población de cada municipio por año", "habitantes",
              no_negativa=True, referencias=pan),
        Tarea("viabilidad", "clasificacion", cargar_viabilidad,
              "Municipios con CPD operativo (partición por provincias de split.py)",
              referencias=[("ordenar_por_poblacion", _ordenar_por_poblacion, "Más población, más arriba")]),
    ]}


def _quien(modulo: str) -> str:
    return modulo.rsplit(".", 1)[-1].replace("_", " ").title()


def descubrir(paquete: str = "src.models.candidatos") -> tuple[dict[str, Tarea], list[Candidato], list[dict]]:
    """Lee todos los ficheros de candidatos (los que empiezan por _ se ignoran)."""
    tareas, candidatos, errores = tareas_base(), [], []
    for nombre, t in tareas.items():
        for n, f, d in t.referencias:
            candidatos.append(Candidato(nombre, n, "referencia", f, d, sin_modelo=True, origen="comparar.py"))
    pkg = importlib.import_module(paquete)
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        modulo = f"{paquete}.{info.name}"
        try:
            mod = importlib.import_module(modulo)
        except Exception as e:  # noqa: BLE001 - un fichero roto no para al resto
            errores.append({"origen": modulo, "tarea": "", "candidato": "", "error": f"no se puede importar: {e!r}"})
            continue
        autor = getattr(mod, "AUTOR", _quien(modulo))
        for nombre, spec in (getattr(mod, "TAREAS", {}) or {}).items():
            if nombre in tareas:
                errores.append({"origen": modulo, "tarea": nombre, "candidato": "",
                                "error": f"la tarea '{nombre}' ya existe ({tareas[nombre].origen}); usa otro nombre"})
                continue
            try:
                t = Tarea(nombre=nombre, origen=modulo, **spec)
                if t.tipo not in TIPOS:
                    raise ValueError(f"tipo '{t.tipo}' no válido (usa {', '.join(TIPOS)})")
                if not t.referencias:
                    t.referencias = {"serie": [("ultimo_valor", _media_ultimos(1), "El último valor"),
                                               ("media_historica", _media_ultimos(None), "Media de todo el histórico")],
                                     "panel": [("ultimo_valor", _pob_ultimo, "El último valor de cada fila")],
                                     "clasificacion": []}[t.tipo]
                tareas[nombre] = t
                for n, f, d in t.referencias:
                    candidatos.append(Candidato(nombre, n, "referencia", f, d, sin_modelo=True, origen=modulo))
            except Exception as e:  # noqa: BLE001
                errores.append({"origen": modulo, "tarea": nombre, "candidato": "", "error": f"tarea mal definida: {e!r}"})
        for c in getattr(mod, "CANDIDATOS", []) or []:
            try:
                candidatos.append(Candidato(tarea=c["tarea"], nombre=c["nombre"], autor=c.get("autor", autor),
                                            predecir=c["predecir"], descripcion=c.get("descripcion", ""),
                                            sin_modelo=bool(c.get("sin_modelo", False)), origen=modulo))
            except Exception as e:  # noqa: BLE001
                errores.append({"origen": modulo, "tarea": str(c.get("tarea", "")) if isinstance(c, dict) else "",
                                "candidato": str(c.get("nombre", "")) if isinstance(c, dict) else "",
                                "error": f"candidato mal definido (faltan tarea, nombre o predecir): {e!r}"})
    vistos = {}
    for c in candidatos:
        if c.tarea not in tareas:
            errores.append({"origen": c.origen, "tarea": c.tarea, "candidato": c.nombre,
                            "error": f"tarea desconocida '{c.tarea}'; defínela en TAREAS o usa una de: "
                                     + ", ".join(sorted(tareas))})
        clave = (c.tarea, c.autor, c.nombre)
        if clave in vistos:
            errores.append({"origen": c.origen, "tarea": c.tarea, "candidato": c.nombre,
                            "error": f"nombre repetido (también en {vistos[clave]})"})
        vistos[clave] = c.origen
    candidatos = [c for c in candidatos if c.tarea in tareas]
    return tareas, candidatos, errores


# ------------------------------------------------------------------ evaluación
def _n_args(f: Callable) -> int:
    try:
        return len([p for p in inspect.signature(f).parameters.values()
                    if p.default is inspect.Parameter.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 2


def _futuras(s: pd.Series, h: int) -> pd.DatetimeIndex:
    return pd.date_range(s.index[-1], periods=h + 1, freq=s.index.freq or pd.infer_freq(s.index))[1:]


def _contexto(tareas: dict[str, Tarea], hasta, futuras) -> dict:
    """Lo que un candidato puede usar además de su serie: otras series, cortadas en la misma fecha (sin mirar el futuro)."""
    def serie(nombre: str) -> pd.Series:
        t = tareas[nombre]
        if t.tipo != "serie":
            raise ValueError(f"'{nombre}' no es una serie")
        if ("serie", nombre) not in _CACHE:
            _CACHE[("serie", nombre)] = t.cargar()
        s = _CACHE[("serie", nombre)]
        return s[s.index <= hasta]
    return {"fechas_futuras": futuras, "hasta": hasta, "serie": serie}


def _llamar(c: Candidato, t: Tarea, tareas, historia, h: int):
    if t.tipo == "serie":
        args = (historia, h) if _n_args(c.predecir) < 3 else (
            historia, h, _contexto(tareas, historia.index[-1], _futuras(historia, h)))
    else:
        args = (historia, h)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        p = np.asarray(c.predecir(*args), float)
    esperado = (h,) if t.tipo == "serie" else (historia.shape[0], h)
    if p.shape != esperado:
        raise ValueError(f"devuelve forma {p.shape} y se esperaba {esperado}")
    if not np.isfinite(p).all():
        raise ValueError("devuelve NaN o infinitos")
    return np.clip(p, 0, None) if t.no_negativa else p


def evaluar_tarea(t: Tarea, cands: list[Candidato], tareas: dict[str, Tarea]) -> dict:
    datos = t.cargar()
    if t.tipo == "serie":
        s = datos.dropna()
        tr, va, te = particion_temporal(len(s))
        bloques = {b: {"desde": str(s.index[x][0].date()), "hasta": str(s.index[x][-1].date()),
                       "n": x.stop - x.start} for b, x in (("entrenamiento", tr), ("validacion", va), ("prueba", te))}

        def correr(c):
            pv = _llamar(c, t, tareas, s.iloc[tr], va.stop - va.start)
            pt = _llamar(c, t, tareas, s.iloc[: va.stop], te.stop - te.start)
            return metricas_regresion(s.iloc[va], pv), metricas_regresion(s.iloc[te], pt)
        tam = {"puntos": len(s)}
    elif t.tipo == "panel":
        P = datos
        anios = list(P.columns)
        tr, va, te = particion_temporal(len(anios))
        H = P.to_numpy(float)
        bloques = {b: {"desde": str(anios[x][0]), "hasta": str(anios[x][-1]), "n": x.stop - x.start}
                   for b, x in (("entrenamiento", tr), ("validacion", va), ("prueba", te))}

        def correr(c):
            pv = _llamar(c, t, tareas, H[:, tr], va.stop - va.start)
            pt = _llamar(c, t, tareas, H[:, : va.stop], te.stop - te.start)
            return metricas_regresion(H[:, va], pv), metricas_regresion(H[:, te], pt)
        tam = {"filas": int(H.shape[0]), "anios": len(anios)}
    else:
        X, y, bl = datos["X"], datos["y"], datos["bloque"]
        m = {b: (bl == b).to_numpy() for b in ("train", "val", "test")}
        bloques = {b: {"n": int(m[k].sum()), "positivos": int(y[m[k]].sum())}
                   for b, k in (("entrenamiento", "train"), ("validacion", "val"), ("prueba", "test"))}

        def puntuar(c, ent, ev):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                p = np.asarray(c.predecir(X[ent].copy(), y[ent].copy(), X[ev].copy()), float).ravel()
            if p.shape != (int(ev.sum()),) or not np.isfinite(p).all():
                raise ValueError(f"devuelve {p.shape} (o NaN) y se esperaban {int(ev.sum())} puntuaciones")
            return p

        def correr(c):
            pv = puntuar(c, m["train"], m["val"])
            pt = puntuar(c, m["train"] | m["val"], m["test"])
            return metricas_clasificacion(y[m["val"]], pv), metricas_clasificacion(y[m["test"]], pt)
        tam = {"municipios": int(len(y)), "variables": int(X.shape[1])}

    filas = []
    for c in cands:
        ini = time.perf_counter()
        fila = {"tarea": t.nombre, "candidato": c.nombre, "autor": c.autor, "sin_modelo": c.sin_modelo,
                "descripcion": c.descripcion, "origen": c.origen}
        try:
            fila["val"], fila["prueba"] = correr(c)
        except Exception as e:  # noqa: BLE001 - el error se apunta y se sigue con los demás
            fila["error"] = f"{type(e).__name__}: {e}"
            log.warning("%s / %s (%s): %s", t.nombre, c.nombre, c.autor, fila["error"])
            log.debug(traceback.format_exc())
        fila["segundos"] = round(time.perf_counter() - ini, 2)
        filas.append(fila)
    return {"tarea": t.nombre, "tipo": t.tipo, "descripcion": t.descripcion, "unidad": t.unidad,
            "bloques": bloques, "tamano": tam, "filas": filas, "decision": decidir(t.tipo, filas)}


def _principal(tipo: str) -> tuple[str, bool]:
    """Métrica con la que se elige y si mayor es mejor."""
    return ("pr_auc", True) if tipo == "clasificacion" else ("rmse", False)


def decidir(tipo: str, filas: list[dict]) -> dict:
    """Ordena por la métrica principal en validación y aplica la regla del 5 % frente a la mejor referencia."""
    met, mayor = _principal(tipo)
    ok = [f for f in filas if "val" in f]
    clave = (lambda f: -f["val"][met]) if mayor else (lambda f: f["val"][met])
    for i, f in enumerate(sorted(ok, key=clave), 1):
        f["puesto"] = i
    refs = [f for f in ok if f["sin_modelo"]]
    mods = [f for f in ok if not f["sin_modelo"]]
    ref = min(refs, key=clave) if refs else None
    for f in mods:
        if ref:
            r, v = ref["val"][met], f["val"][met]
            f["mejora_pct"] = round(100 * ((v - r) / abs(r) if mayor else (r - v) / abs(r)), 2) if r else None
    if not mods:
        fallan = [f["candidato"] + " (" + f["autor"] + ")" for f in filas if "error" in f and not f["sin_modelo"]]
        return {"metrica": met, "ganador": ref["candidato"] if ref else None, "autor": "referencia",
                "es_modelo": False,
                "motivo": ("los modelos no se pueden evaluar con estos datos: " + ", ".join(fallan)) if fallan
                else "no hay candidatos para esta tarea todavía"}
    mejor = min(mods, key=clave)
    if ref is None:
        return {"metrica": met, "ganador": mejor["candidato"], "autor": mejor["autor"], "es_modelo": True,
                "motivo": "no hay referencia sin modelo con la que comparar"}
    mejora = (mejor.get("mejora_pct") or 0) / 100
    if mejora >= MEJORA_MINIMA:
        return {"metrica": met, "ganador": mejor["candidato"], "autor": mejor["autor"], "es_modelo": True,
                "referencia": ref["candidato"], "mejora_pct": round(100 * mejora, 2),
                "motivo": f"mejora la referencia un {_f(100 * mejora, 1)} % en validación"}
    return {"metrica": met, "ganador": ref["candidato"], "autor": "referencia", "es_modelo": False,
            "mejor_modelo": mejor["candidato"], "autor_mejor_modelo": mejor["autor"],
            "mejora_pct": round(100 * mejora, 2),
            "motivo": (f"el mejor modelo ({mejor['candidato']}, {mejor['autor']}) solo mejora un "
                       f"{_f(100 * mejora, 1)} % (hace falta un {100 * MEJORA_MINIMA:.0f} %): no compensa"
                       if mejora > 0 else
                       f"ningún modelo gana a la referencia (el mejor, {mejor['candidato']} de {mejor['autor']}, "
                       f"queda un {_f(-100 * mejora, 1)} % peor)")}


# ------------------------------------------------------------------ salidas
def _f(v, d=3) -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabla_plana(res: list[dict]) -> pd.DataFrame:
    filas = []
    for r in res:
        for f in r["filas"]:
            fila = {k: f.get(k) for k in ("tarea", "puesto", "candidato", "autor", "sin_modelo", "mejora_pct",
                                          "segundos", "error", "origen")}
            for b in ("val", "prueba"):
                for k, v in (f.get(b) or {}).items():
                    fila[f"{b}_{k}"] = v
            fila["ganador"] = f["candidato"] == r["decision"]["ganador"] and (
                f["autor"] == r["decision"]["autor"])
            filas.append(fila)
    return pd.DataFrame(filas).sort_values(["tarea", "puesto"], na_position="last")


def informe(res: list[dict], errores: list[dict], autores: list[str]) -> str:
    L = ["# Comparación de modelos", "",
         f"Generado por `python -m src.models.comparar` el {datetime.now():%d/%m/%Y %H:%M}. "
         f"Candidatos de: {', '.join(autores) if autores else 'nadie todavía (solo referencias)'}.", "",
         "Todos los candidatos pasan por la misma partición y las mismas métricas. El ganador se elige en "
         f"**validación**: un modelo tiene que bajar el error de la mejor referencia sin modelo al menos un "
         f"{100 * MEJORA_MINIMA:.0f} %. La prueba se enseña para comprobar que el resultado se mantiene, "
         "no para elegir.", "", "## Resumen", "",
         "| Tarea | Ganador | De quién | Por qué |", "|---|---|---|---|"]
    for r in res:
        d = r["decision"]
        L.append(f"| {r['tarea']} | {d['ganador'] or '—'} | {d['autor']} | {d['motivo']} |")
    for r in res:
        met, mayor = _principal(r["tipo"])
        b = r["bloques"]
        L += ["", f"## {r['tarea']}", "", f"{r['descripcion']}" + (f" ({r['unidad']})" if r["unidad"] else "") + ".",
              "", "Bloques: " + "; ".join(
                  f"{NOMBRE_BLOQUE[k]} {v.get('desde', '')}{' a ' + v['hasta'] if 'hasta' in v else ''} ({v['n']}"
                  + (f", {v['positivos']} positivos" if "positivos" in v else "") + ")" for k, v in b.items()) + ".", ""]
        if r["tipo"] == "clasificacion":
            cols = ["pr_auc", "roc_auc", "recall@50"]
            L += ["| # | Candidato | De quién | Mejora | PR-AUC val | ROC-AUC val | recall@50 val | "
                  "PR-AUC prueba | recall@50 prueba |", "|---|---|---|---|---|---|---|---|---|"]
        else:
            cols = ["rmse", "mae", "mape", "r2"]
            L += ["| # | Candidato | De quién | Mejora | RMSE val | MAE val | MAPE val | R² val | "
                  "RMSE prueba | MAPE prueba | R² prueba | Sesgo prueba |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for f in sorted(r["filas"], key=lambda f: f.get("puesto", 10 ** 6)):
            if "error" in f:
                continue
            gana = "**" if f["candidato"] == r["decision"]["ganador"] and f["autor"] == r["decision"]["autor"] else ""
            mejora = "ref." if f["sin_modelo"] else (_f(f.get("mejora_pct"), 1) + " %")
            v, p = f["val"], f["prueba"]
            if r["tipo"] == "clasificacion":
                celdas = [_f(v[c]) for c in cols] + [_f(p["pr_auc"]), _f(p["recall@50"])]
            else:
                d = 2
                celdas = [_f(v["rmse"], d), _f(v["mae"], d), _f(v["mape"], 1) + " %", _f(v["r2"]),
                          _f(p["rmse"], d), _f(p["mape"], 1) + " %", _f(p["r2"]), _f(p["sesgo"], d)]
            L.append(f"| {f['puesto']} | {gana}{f['candidato']}{gana} | {f['autor']} | {mejora} | "
                     + " | ".join(celdas) + " |")
        fallos = [f for f in r["filas"] if "error" in f]
        if fallos:
            L += ["", "Fallaron: " + "; ".join(f"{f['candidato']} ({f['autor']}): {f['error']}" for f in fallos) + "."]
    if errores:
        L += ["", "## Ficheros con problemas", ""] + [
            f"- `{e['origen']}` {e['tarea']} {e['candidato']}: {e['error']}" for e in errores]
    L += ["", "![Mejora sobre la referencia](../img/comparacion/resumen.png)", ""]
    return "\n".join(L)


def figura_resumen(res: list[dict], ruta) -> None:
    """Mejora (%) en validación de cada candidato con modelo sobre la mejor referencia, por tarea."""
    filas = [(r["tarea"], f["autor"], f["candidato"], f["mejora_pct"]) for r in res for f in r["filas"]
             if not f["sin_modelo"] and f.get("mejora_pct") is not None]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, max(2.5, 0.32 * len(filas) + 1)))
    if not filas:
        ax.text(0.5, 0.5, "Aún no hay candidatos con modelo", ha="center", va="center")
        ax.axis("off")
    else:
        autores = sorted({a for _, a, _, _ in filas})
        colores = dict(zip(autores, ["#2a78b8", "#d1762b", "#3a9a5b", "#8d5fb8", "#b8453f", "#6b6b6b"] * 3))
        etiquetas = [f"{t} · {c}" for t, _, c, _ in filas]
        y = np.arange(len(filas))[::-1]
        ax.barh(y, [m for *_, m in filas], color=[colores[a] for _, a, _, _ in filas])
        ax.set_yticks(y, etiquetas, fontsize=8)
        ax.axvline(0, color="#333", lw=0.8)
        ax.axvline(100 * MEJORA_MINIMA, color="#999", lw=0.8, ls="--")
        ax.set_xlabel("Mejora sobre la mejor referencia sin modelo en validación (%)")
        ax.set_xlim(max(-100, min(m for *_, m in filas) - 5), max(15, max(m for *_, m in filas) + 5))
        from matplotlib.patches import Patch
        ax.legend(handles=[Patch(color=c, label=a) for a, c in colores.items()], fontsize=8,
                  loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False)
        ax.set_title(f"A la derecha de la línea discontinua ({100 * MEJORA_MINIMA:.0f} %) el modelo compensa", fontsize=10)
    fig.tight_layout()
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


def run(tareas_pedidas: list[str] | None = None, autores_pedidos: list[str] | None = None,
        paquete: str = "src.models.candidatos", guardar: bool = True,
        directorio: Path | None = None, movilidad: Path | None = None,
        corte_demanda: pd.Period | None = None) -> dict:
    _CACHE.clear()
    tareas, candidatos, errores = descubrir(paquete)
    if movilidad is not None and "viabilidad" in tareas:
        tareas["viabilidad"] = replace(tareas["viabilidad"], cargar=partial(cargar_viabilidad, movilidad))
    if corte_demanda is not None and "demanda" in tareas:
        tareas["demanda"] = replace(tareas["demanda"], cargar=partial(cargar_demanda, corte_demanda))
    if tareas_pedidas:
        desconocidas = set(tareas_pedidas) - set(tareas)
        if desconocidas:
            raise DataValidationError(f"Tareas desconocidas: {sorted(desconocidas)}. Hay: {sorted(tareas)}")
    pedidos = {a.lower() for a in autores_pedidos or []}
    if pedidos:
        candidatos = [c for c in candidatos if c.sin_modelo and c.autor == "referencia" or c.autor.lower() in pedidos]
    res = []
    for nombre, t in tareas.items():
        if tareas_pedidas and nombre not in tareas_pedidas:
            continue
        cands = [c for c in candidatos if c.tarea == nombre]
        if not tareas_pedidas and not any(c.autor != "referencia" for c in cands):
            continue                                   # tarea sin candidatos de nadie: se salta (con --tarea no)
        log.info("Comparando %s: %d candidatos", nombre, len(cands))
        try:
            res.append(evaluar_tarea(t, cands, tareas))
        except Exception as e:  # noqa: BLE001 - sin datos para una tarea, se sigue con las demás
            errores.append({"origen": t.origen, "tarea": nombre, "candidato": "", "error": f"sin datos: {e!r}"})
            log.warning("No se puede evaluar %s: %s", nombre, e)
    autores = sorted({c.autor for c in candidatos if c.autor != "referencia"})
    salida = {"generado": datetime.now().isoformat(timespec="seconds"), "reparto": REPARTO,
              "mejora_minima": MEJORA_MINIMA, "autores": autores, "tareas": res, "errores": errores}
    if movilidad is not None:
        salida["movilidad"] = movilidad.name
    if corte_demanda is not None:
        salida["corte_demanda"] = str(corte_demanda)
    if guardar:
        destino = directorio or SALIDA
        destino.mkdir(parents=True, exist_ok=True)
        if res:
            tabla_plana(res).to_csv(destino / "resultados.csv", index=False)
        (destino / "resultados.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2, default=str),
                                                encoding="utf-8")
        figura_resumen(res, (directorio or FIGURAS) / "resumen.png")
        marcador = informe(res, errores, autores)
        if directorio is not None:
            marcador = marcador.replace("../img/comparacion/resumen.png", "resumen.png")
        (destino / "informe.md").write_text(marcador, encoding="utf-8")
        log.info("Comparación guardada en %s", destino)
    return salida


def _imprimir(salida: dict) -> None:
    for r in salida["tareas"]:
        met, _ = _principal(r["tipo"])
        print(f"\n== {r['tarea']} ({r['descripcion']}) — elige por {met.upper()} en validación")
        for f in sorted(r["filas"], key=lambda f: f.get("puesto", 10 ** 6)):
            if "error" in f:
                print(f"   ✗ {f['candidato']:<24} {f['autor']:<12} ERROR {f['error']}")
                continue
            marca = "★" if f["candidato"] == r["decision"]["ganador"] and f["autor"] == r["decision"]["autor"] else " "
            mejora = "ref." if f["sin_modelo"] else f"{f.get('mejora_pct') or 0:+.1f}%"
            print(f" {marca}{f['puesto']:>2} {f['candidato']:<24} {f['autor']:<12} {mejora:>8}  "
                  f"val {met}={f['val'][met]:.4g}  prueba {met}={f['prueba'][met]:.4g}")
        print(f"   → {r['decision']['ganador']} ({r['decision']['autor']}): {r['decision']['motivo']}")
    for e in salida["errores"]:
        print(f"\n! {e['origen']} {e['tarea']} {e['candidato']}: {e['error']}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Prueba común: compara los modelos del grupo con la misma partición.")
    ap.add_argument("--tarea", action="append", help="solo estas tareas (se puede repetir)")
    ap.add_argument("--autor", action="append", help="solo los candidatos de estas personas (y las referencias)")
    ap.add_argument("--listar", action="store_true", help="enseña tareas y candidatos sin evaluar")
    ap.add_argument("--salida", type=Path, help="escribe un informe separado sin sustituir el del equipo")
    ap.add_argument("--movilidad", type=Path, help="Parquet Gold de movilidad para todos los clasificadores")
    ap.add_argument("--corte-demanda", type=lambda mes: pd.Period(mes, freq="M"),
                    help="último mes confirmado de demanda (AAAA-MM)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):   # consola de Windows (cp1252) no imprime ★ ni —
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.listar:
        tareas, candidatos, errores = descubrir()
        for n, t in tareas.items():
            cs = [c for c in candidatos if c.tarea == n]
            print(f"{n:<14} {t.tipo:<13} {t.descripcion}")
            for c in cs:
                print(f"    {'(ref) ' if c.sin_modelo else ''}{c.nombre} — {c.autor}")
        for e in errores:
            print(f"! {e['origen']} {e['tarea']} {e['candidato']}: {e['error']}")
        return
    _imprimir(run(a.tarea, a.autor, directorio=a.salida, movilidad=a.movilidad, corte_demanda=a.corte_demanda))


if __name__ == "__main__":
    main()
