"""
Fase 4: clasificador de viabilidad de un CPD por municipio.

Etiqueta: tiene_cpd_operativo (84 municipios de 8.135, 1 de cada 97).
Datos: data/gold/features_modelo.parquet (src/models/limpieza.py) y la
partición de src/models/split.py (60/20/20, estratificada y agrupada por
provincia: ninguna provincia está a la vez en entrenamiento y prueba).

Qué hace, en orden:
1. Selección de modelo en VALIDACIÓN (el bloque de prueba no se toca):
   regresión logística, Random Forest y gradient boosting (HistGradientBoosting),
   todos con pesos de clase compensados y una rejilla pequeña de
   hiperparámetros. Métrica principal: PR-AUC (average precision); la exactitud
   no sirve con este desbalance.
2. Referencia ingenua: ordenar los municipios por población. El modelo tiene
   que ganarla para aportar algo.
   Ajuste fino de gradient boosting (el algoritmo común de todos los modelos del
   proyecto, docs/09_plan_modelos.md) SOLO con el 60 % de entrenamiento: validación
   cruzada agrupada por provincia para elegir hiperparámetros (incluidos los pesos
   de clase) y si basta con las 30 variables más importantes (importancia por
   permutación fuera de pliegue, también dentro del 60 %). Se queda solo si mejora
   la PR-AUC de validación del mejor candidato del paso 1.
3. Ablación: el mejor modelo con las columnas de CPD en cartera (excluidas
   por fuga) para medir cuánto delatan la etiqueta.
4. Importancia por permutación en validación (caída de PR-AUC), por variable
   y agrupada por tema.
5. Evaluación final UNA vez en prueba con el modelo entrenado SOLO con el 60 %
   de entrenamiento (validación y prueba quedan reservadas).
6. Ranking de todos los municipios con predicciones fuera de muestra: 5
   pliegues agrupados por provincia, así cada municipio lo puntúa un modelo
   que no ha visto su provincia.
   Validación temporal: no hay fechas de apertura, así que el estado hace de
   tiempo. Se entrena solo con CPD operativos y se reservan los CPD en
   construcción o planificados (nunca entran al entrenamiento) para ver si el
   ranking acierta en qué municipios sin CPD llegará el primero.
7. Regla de saturación (propuesta): parte de la capacidad eléctrica cercana
   que ya ocupan los CPD a 50 km (operativos + en cartera):
       saturacion = mw_cpd_50km / (mw_cpd_50km + mw_libres_max_50km)
   puntuacion_ajustada = probabilidad x (1 - PESO_SATURACION x saturacion).
   indice_viabilidad (0-100) = percentil de la puntuación ajustada.
8. Modelo para el simulador: el entrenado con el 60 %. Con --reentrenar-todo se
   reentrena con todos los municipios (las métricas no cambian).

Salidas:
- data/gold/ranking_municipios.parquet
- data/gold/modelo_viabilidad.joblib (modelo + variables + metadatos)
- docs/modelo/metricas.json y docs/07_modelo_viabilidad.md (informe)
- docs/img/modelo/*.png (curvas PR e importancias)

Uso: python -m src.models.clasificador [--reentrenar-todo]
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from itertools import product

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from config.settings import ROOT_DIR, WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log
from src.models import split

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FEATURES_VISTA = WAREHOUSE_DIR / "features.parquet"
RANKING = WAREHOUSE_DIR / "ranking_municipios.parquet"
MODELO = WAREHOUSE_DIR / "modelo_viabilidad.joblib"
METRICAS = ROOT_DIR / "docs" / "modelo" / "metricas.json"
INFORME = ROOT_DIR / "docs" / "07_modelo_viabilidad.md"
FIGURAS = ROOT_DIR / "docs" / "img" / "modelo"

SEMILLA = split.SEMILLA
KS = (10, 25, 50, 100)
PESO_SATURACION = 0.5
N_SELECCION = 30          # variables del conjunto reducido del ajuste fino
CARTERA = ["n_cpd_cartera", "mw_cpd_cartera", "n_cpd_cartera_50km", "mw_cpd_cartera_50km"]

# Tema de cada variable (para agrupar la importancia); se decide por subcadenas.
TEMAS = [
    ("Energía", ("mw_libres", "nudo", "subestacion", "central", "co2", "regulatoria")),
    ("Conectividad", ("ftth", "mbps", "gbps", "4g", "5g", "inalambrico", "ix_", "amarre", "cable")),
    ("Clima", ("temp", "tmax", "tmin", "dias_", "humedad", "viento", "free_cooling", "precipitacion")),
    ("Agua y sequía", ("bws", "drr", "aridez", "sequia", "spi", "embalse", "rio")),
    ("Riesgos", ("sismo", "mag_", "ncse", "pga", "inundable", "quemadas", "incendio", "bomberos")),
    ("Población y talento", ("poblacion", "65", "80", "menores", "estudios", "secundaria",
                             "primaria", "universidades")),
    ("Economía", ("renta", "paro", "empresas", "valor_tasado")),
    ("Territorio y accesos", ("altitud", "pendiente", "industrial", "autopista", "puerto",
                              "aeropuerto", "protegido", "insular")),
]


# ----------------------------------------------------------------- métricas
def precision_recall_at_k(y: np.ndarray, score: np.ndarray, k: int) -> tuple[float, float]:
    """Precisión y cobertura entre los k municipios con mayor puntuación."""
    y = np.asarray(y)
    orden = np.argsort(-np.asarray(score), kind="stable")[:k]
    aciertos = y[orden].sum()
    return float(aciertos / k), float(aciertos / max(y.sum(), 1))


def metricas(y, score) -> dict:
    y = np.asarray(y).astype(int)
    out = {"pr_auc": float(average_precision_score(y, score)),
           "roc_auc": float(roc_auc_score(y, score)),
           "positivos": int(y.sum()), "municipios": int(len(y)),
           "pr_auc_azar": float(y.mean())}
    for k in KS:
        p, r = precision_recall_at_k(y, score, k)
        out[f"precision@{k}"], out[f"recall@{k}"] = round(p, 4), round(r, 4)
    return out


def tema(variable: str) -> str:
    v = variable.lower()
    for nombre, claves in TEMAS:
        if any(c in v for c in claves):
            return nombre
    return "Otros"


# ------------------------------------------------------------------ modelos
def candidatos() -> list[tuple[str, dict, Pipeline]]:
    """(familia, hiperparámetros, pipeline) de la rejilla de búsqueda."""
    out = []
    for c in (0.01, 0.1, 1.0):
        out.append(("logistica", {"C": c}, Pipeline([
            ("imputar", SimpleImputer(strategy="median")),
            ("escalar", StandardScaler()),
            ("modelo", LogisticRegression(C=c, class_weight="balanced", max_iter=5000))])))
    for hoja, prof in product((3, 10), (None, 12)):
        out.append(("random_forest", {"min_samples_leaf": hoja, "max_depth": prof}, Pipeline([
            ("imputar", SimpleImputer(strategy="median")),
            ("modelo", RandomForestClassifier(
                n_estimators=500, min_samples_leaf=hoja, max_depth=prof, max_features="sqrt",
                class_weight="balanced_subsample", n_jobs=-1, random_state=SEMILLA))])))
    for lr, hoja in product((0.03, 0.1), (20, 50)):
        out.append(("gradient_boosting", {"learning_rate": lr, "min_samples_leaf": hoja}, Pipeline([
            ("modelo", HistGradientBoostingClassifier(
                learning_rate=lr, min_samples_leaf=hoja, max_iter=300, l2_regularization=1.0,
                class_weight="balanced", random_state=SEMILLA))])))
    return out


def gradient_boosting(params: dict) -> Pipeline:
    return Pipeline([("modelo", HistGradientBoostingClassifier(
        max_iter=300, l2_regularization=1.0, random_state=SEMILLA, **params))])


def rejilla_fina() -> list[dict]:
    return [{"learning_rate": lr, "max_leaf_nodes": hojas, "min_samples_leaf": minimo, "class_weight": pesos}
            for lr in (0.03, 0.1) for hojas in (7, 15, 31) for minimo in (20, 50)
            for pesos in ("balanced", None)]


def cv_agrupada(pipe, d: pd.DataFrame, cols: list[str], importancia: bool = False):
    """PR-AUC en 5 pliegues agrupados por provincia dentro de d (y, si se pide, la importancia por
    permutación de cada variable medida en el pliegue que el modelo no ha visto)."""
    skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEMILLA)
    y = d[split.ETIQUETA].astype(int)
    pr, imp = [], []
    for a, b in skf.split(d, y, groups=d[split.GRUPO]):
        m = clone(pipe).fit(d.iloc[a][cols], y.iloc[a])
        pr.append(float(average_precision_score(y.iloc[b], prob(m, d.iloc[b][cols]))))
        if importancia:
            r = permutation_importance(m, d.iloc[b][cols], y.iloc[b], scoring="average_precision",
                                       n_repeats=3, random_state=SEMILLA, n_jobs=-1)
            imp.append(r.importances_mean)
    if importancia:
        return pr, pd.Series(np.mean(imp, axis=0), index=cols).sort_values(ascending=False)
    return pr


def ajuste_fino(train: pd.DataFrame, cols: list[str]) -> tuple[dict, list[str], list[dict]]:
    """Hiperparámetros y conjunto de variables de gradient boosting elegidos SOLO con el bloque de
    entrenamiento (validación cruzada agrupada por provincia)."""
    _, imp = cv_agrupada(gradient_boosting({"learning_rate": 0.1, "min_samples_leaf": 50,
                                            "class_weight": "balanced"}), train, cols, importancia=True)
    conjuntos = {"todas": cols, f"top{N_SELECCION}": list(imp.index[:N_SELECCION])}
    filas = []
    for nombre, cs in conjuntos.items():
        for p in rejilla_fina():
            pr = cv_agrupada(gradient_boosting(p), train, cs)
            filas.append({"variables": nombre, "parametros": json.dumps(p), "pr_auc_cv": float(np.mean(pr)),
                          "desv": float(np.std(pr))})
            log.info("  ajuste fino %-6s %s PR-AUC CV %.3f", nombre, p, np.mean(pr))
    mejor = max(filas, key=lambda f: f["pr_auc_cv"])
    return mejor, conjuntos[mejor["variables"]], filas


def prob(modelo, X: pd.DataFrame) -> np.ndarray:
    return modelo.predict_proba(X)[:, 1]


def predictoras(df: pd.DataFrame) -> list[str]:
    quitar = set(split.FUGA + split.NO_PREDICTORAS + [split.ETIQUETA])
    cols = [c for c in df.columns if c not in quitar]
    no_num = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
    if no_num:
        raise DataValidationError(f"Variables no numéricas en el modelo: {no_num}")
    return cols


def predicciones_fuera_de_muestra(modelo, df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    """Probabilidad de cada municipio con un modelo que no ha visto su provincia."""
    skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEMILLA)
    oof = np.full(len(df), np.nan)
    y = df[split.ETIQUETA].astype(int)
    for train_idx, test_idx in skf.split(df, y, groups=df[split.GRUPO]):
        m = clone(modelo).fit(df.iloc[train_idx][cols], y.iloc[train_idx])
        oof[test_idx] = prob(m, df.iloc[test_idx][cols])
    if np.isnan(oof).any():
        raise DataValidationError("Hay municipios sin predicción fuera de muestra")
    return oof


def validacion_temporal(df: pd.DataFrame, score: np.ndarray) -> dict:
    """¿Predice el modelo dónde se están construyendo los CPD nuevos?

    No hay fecha de apertura de los CPD, así que el estado hace de tiempo: el
    modelo se entrena SOLO con los CPD operativos (pasado/presente) y se mide
    en los municipios que hoy no tienen ninguno: positivo = tiene un CPD en
    construcción o planificado (futuro). Esos CPD nunca entran al
    entrenamiento (las columnas de cartera están excluidas por fuga).
    """
    sin_cpd = ~df[split.ETIQUETA].astype(bool).to_numpy()
    futuro = (df["n_cpd_cartera"].fillna(0).to_numpy() > 0)[sin_cpd].astype(int)
    s_mod = np.asarray(score)[sin_cpd]
    s_pob = df["log_poblacion"].fillna(0).to_numpy()[sin_cpd]
    res = {"candidatos": int(sin_cpd.sum()), "con_cpd_futuro": int(futuro.sum()),
           "modelo": metricas(futuro, s_mod), "referencia_poblacion": metricas(futuro, s_pob)}
    # Puesto (entre los municipios sin CPD) de cada municipio con CPD futuro
    puesto = pd.Series(s_mod).rank(ascending=False, method="min").to_numpy()[futuro == 1]
    res["puesto_mediano"] = float(np.median(puesto))
    res["en_top_100"] = int((puesto <= 100).sum())
    return res


def saturacion(vista: pd.DataFrame) -> pd.Series:
    """Parte de la capacidad eléctrica cercana ocupada por CPD (0 = libre, 1 = llena)."""
    mw_cpd = vista["mw_cpd_operativos_50km"].fillna(0) + vista["mw_cpd_cartera_50km"].fillna(0)
    libres = vista["mw_libres_max_50km"].fillna(0).clip(lower=0)
    total = mw_cpd + libres
    return (mw_cpd / total.where(total > 0)).fillna(0.0).clip(0, 1)


# ------------------------------------------------------------------ figuras
def figura_pr(curvas: dict, titulo: str, ruta) -> None:
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for nombre, (y, s) in curvas.items():
        p, r, _ = precision_recall_curve(y, s)
        ax.plot(r, p, label=f"{nombre} (PR-AUC {average_precision_score(y, s):.3f})")
    ax.axhline(np.mean(next(iter(curvas.values()))[0]), color="grey", ls="--", lw=1, label="azar")
    ax.set_xlabel("Cobertura (recall)")
    ax.set_ylabel("Precisión")
    ax.set_title(titulo)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def figura_importancia(imp: pd.DataFrame, ruta, n: int = 20) -> None:
    top = imp.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.barh(top["variable"], top["caida_pr_auc"], xerr=top["desv"], color="#2a6f97")
    ax.set_xlabel("Caída de PR-AUC al desordenar la variable (validación)")
    ax.set_title(f"Las {n} variables más importantes")
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


# ------------------------------------------------------------------ informe
def _tabla(filas: list[dict], columnas: list[str]) -> list[str]:
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "---|" * len(columnas)]
    for f in filas:
        lineas.append("| " + " | ".join(
            f"{f[c]:.3f}" if isinstance(f[c], float) else str(f[c]) for c in columnas) + " |")
    return lineas


def _ajuste_fino(res: dict) -> list[str]:
    a = res["ajuste_fino"]
    return [f"**Ajuste fino de gradient boosting** (el algoritmo común del proyecto), elegido solo con el "
            f"60 % de entrenamiento (validación cruzada agrupada por provincia, {len(rejilla_fina()) * 2} "
            f"combinaciones): {a['elegido']['parametros']} con {a['variables']} variables "
            f"({a['elegido']['variables']}), PR-AUC en CV {a['elegido']['pr_auc_cv']:.3f} ± "
            f"{a['elegido']['desv']:.3f}. En validación: {a['pr_auc_val']:.3f} frente a "
            f"{a['mejor_candidato_val']:.3f} del mejor candidato -> "
            + ("**se usa**." if a["se_usa"] else "no mejora, **se descarta** y se queda el candidato."), ""]


def informe(res: dict, ranking: pd.DataFrame) -> str:
    sel, test = res["seleccion"], res["prueba"]
    L = ["# 07 · Modelo de viabilidad (fase 4)", "",
         f"Generado por `python -m src.models.clasificador` el {res['fecha']}. "
         "Métricas completas en [modelo/metricas.json](modelo/metricas.json).", "",
         "## 1. Planteamiento", "",
         f"- **Etiqueta:** `tiene_cpd_operativo` ({res['datos']['positivos']} municipios con CPD de "
         f"{res['datos']['municipios']}, 1 de cada {res['datos']['municipios'] // res['datos']['positivos']}).",
         f"- **Variables:** {res['datos']['variables']} predictoras numéricas de `features_modelo.parquet` "
         "(sin las columnas con fuga ni los identificadores de `split.py`).",
         "- **Partición:** " + ", ".join(f"{b} {v['municipios']} ({v['positivos']} con CPD)"
                                        for b, v in res["datos"]["bloques"].items())
         + ". Agrupada por provincia: ninguna provincia está a la vez en entrenamiento y prueba.",
         "- **Métrica principal:** PR-AUC (precisión media). Con este desbalance, un modelo que diga "
         "siempre «no» acierta el 99 %, así que la exactitud no sirve. También se mide la precisión "
         "y la cobertura entre los k primeros municipios del ranking.", "",
         "## 2. Selección del modelo (validación)", "",
         "Se entrenan los candidatos con el bloque de entrenamiento y se comparan en validación. "
         "La prueba no se mira hasta el final.", ""]
    L += _tabla(sel["candidatos"], ["familia", "parametros", "pr_auc", "roc_auc", "recall@50"])
    L += ["", f"**Elegido:** {sel['elegido']['familia']} {sel['elegido']['parametros']} "
          f"(PR-AUC en validación {sel['elegido']['pr_auc']:.3f}; azar {sel['azar']:.3f}; "
          f"ordenar por población {sel['referencia_poblacion']:.3f}).", "",
          *_ajuste_fino(res),
          f"Validación cruzada agrupada por provincia sobre entrenamiento + validación (5 pliegues): "
          f"PR-AUC {res['validacion_cruzada']['media']:.3f} ± {res['validacion_cruzada']['desv']:.3f} "
          f"frente a {res['validacion_cruzada']['poblacion_media']:.3f} ± "
          f"{res['validacion_cruzada']['poblacion_desv']:.3f} de ordenar por población; el modelo gana en "
          f"{res['validacion_cruzada']['pliegues_gana_modelo']} de 5 pliegues.", "",
          "**Lectura:** con 16-17 municipios con CPD por bloque la varianza es grande. "
          "La población sola ya explica buena parte de dónde están hoy los CPD; el modelo aporta "
          "sobre todo al combinarla con conectividad (5G, fibra), tejido empresarial TIC y suelo "
          "industrial. Que la energía, el agua, el clima y los riesgos apenas pesen no significa que "
          "no importen: la etiqueta mide dónde hay CPD hoy (decisiones pasadas, muy urbanas), no "
          "dónde serían viables. Por eso el índice final debe combinar este modelo con criterios "
          "expertos (índice 0-100 por temas).", "",
          "## 3. Resultado en prueba (una sola vez)", "",
          "Con el modelo entrenado **solo con el 60 %** de entrenamiento: validación y prueba no se usan "
          "para entrenar.", ""]
    L += _tabla([{"modelo": "elegido", **test["modelo"]}, {"modelo": "población", **test["referencia_poblacion"]}],
                ["modelo", "pr_auc", "roc_auc", "precision@25", "recall@25", "recall@50", "recall@100"])
    L += ["", f"Hay {test['modelo']['positivos']} municipios con CPD en prueba. ",
          "![Curva PR en prueba](img/modelo/curva_pr_prueba.png)", "",
          "## 4. Qué pesa en el modelo", "",
          "Importancia por permutación en validación: cuánto baja la PR-AUC al desordenar cada "
          "variable (media de 10 repeticiones).", "",
          "![Importancia](img/modelo/importancia.png)", ""]
    L += _tabla(res["importancia_temas"], ["tema", "caida_pr_auc", "variables"])
    t = res["validacion_temporal"]
    L += ["", "## 5. Validación temporal: ¿acierta dónde llegan los CPD nuevos?", "",
          "Ningún CPD trae fecha de apertura (el Observatorio no la publica y la fecha de alta de "
          "PeeringDB solo cubre unos pocos), así que no se puede cortar por un año concreto. "
          "El estado hace de tiempo: el modelo se entrena **solo con los CPD operativos** (presente) "
          "y se reservan, sin usarlos nunca para entrenar, los CPD **en construcción o planificados** "
          "(futuro). Se mide en los "
          f"{t['candidatos']:,} municipios que hoy no tienen CPD: {t['con_cpd_futuro']} recibirán el primero. "
          "Se usan las puntuaciones fuera de muestra (el modelo no ha visto la provincia).", ""]
    L += _tabla([{"modelo": "elegido", **t["modelo"]}, {"modelo": "población", **t["referencia_poblacion"]}],
                ["modelo", "pr_auc", "roc_auc", "recall@25", "recall@50", "recall@100"])
    L += ["", f"Azar: PR-AUC {t['modelo']['pr_auc_azar']:.4f}. De los {t['con_cpd_futuro']} municipios "
          f"con CPD futuro, {t['en_top_100']} están entre los 100 primeros del ranking (de "
          f"{t['candidatos']:,}); puesto mediano {t['puesto_mediano']:.0f}.", "",
          "Limitación: las variables son una foto actual (2024-2025), no la situación de cuando se "
          "decidió cada CPD; la validación temporal es aproximada.", ""]
    L += ["## 6. Ablación: CPD en cartera", "",
          f"Con las 4 columnas de cartera (planificados y en construcción) la PR-AUC de validación pasa de "
          f"{res['ablacion']['sin_cartera']:.3f} a {res['ablacion']['con_cartera']:.3f}. "
          + ("La subida confirma que delatan la etiqueta: se quedan fuera." if
             res["ablacion"]["con_cartera"] > res["ablacion"]["sin_cartera"] else
             "No mejoran el modelo: se quedan fuera igualmente por fuga."), "",
          "## 7. Ranking y regla de saturación", "",
          "Cada municipio se puntúa con un modelo que no ha visto su provincia (5 pliegues agrupados), "
          "así el ranking no premia haber estado en el entrenamiento. La probabilidad es relativa "
          "(los pesos de clase la inflan); sirve para ordenar, no como probabilidad real.", "",
          f"**Saturación (propuesta, a validar por el equipo):** `saturacion = MW de CPD a 50 km / "
          f"(MW de CPD a 50 km + MW libres a 50 km)` y `puntuacion_ajustada = probabilidad x "
          f"(1 - {PESO_SATURACION} x saturacion)`. `indice_viabilidad` es el percentil (0-100) de la "
          "puntuación ajustada. El índice experto con pesos por tema sigue pendiente.", "",
          "**Los 15 municipios sin CPD mejor puntuados** (candidatos):", ""]
    top = ranking[~ranking["tiene_cpd_operativo"]].head(15)
    L += _tabla([{"puesto": int(r.puesto), "municipio": r.municipio, "provincia": r.provincia,
                  "indice": float(r.indice_viabilidad), "saturacion": float(r.saturacion_50km)}
                 for r in top.itertuples()], ["puesto", "municipio", "provincia", "indice", "saturacion"])
    L += ["", "## 8. Limitaciones", "",
          "- La etiqueta es dónde hay CPD hoy, no dónde serían viables: el modelo aprende el patrón "
          "actual (grandes áreas urbanas y su entorno).",
          "- Solo hay 84 positivos; con 16-17 por bloque las métricas tienen mucha varianza "
          "(ver la desviación de la validación cruzada).",
          "- La saturación y su peso son una propuesta; el índice experto 0-100 por temas está pendiente.",
          "", "Salidas: `data/gold/ranking_municipios.parquet`, `data/gold/modelo_viabilidad.joblib` "
          f"(entrenado con el {res['entrenado_con']} de los municipios)."]
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------- main
@logged_etl("modelo_viabilidad", "gold", [split.DATOS_MODELO, FEATURES_VISTA], [RANKING, MODELO])
def run(reentrenar_todo: bool = False) -> dict:
    df = split.cargar_modelo().reset_index(drop=True)
    cols = predictoras(df)
    partes = split.particionar(df)
    y_of = {b: partes[b][split.ETIQUETA].astype(int) for b in partes}
    X_of = {b: partes[b][cols] for b in partes}
    log.info("Modelo: %d variables; train %d (%d), val %d (%d), test %d (%d)", len(cols),
             *[v for b in ("train", "val", "test") for v in (len(y_of[b]), int(y_of[b].sum()))])

    # 1-2. selección en validación y referencia por población
    filas, mejor = [], None
    for familia, params, pipe in candidatos():
        m = clone(pipe).fit(X_of["train"], y_of["train"])
        met = metricas(y_of["val"], prob(m, X_of["val"]))
        filas.append({"familia": familia, "parametros": json.dumps(params), **met})
        log.info("  %-18s %-40s PR-AUC %.3f  ROC %.3f", familia, params, met["pr_auc"], met["roc_auc"])
        if mejor is None or met["pr_auc"] > mejor[1]["pr_auc"]:
            mejor = ((familia, params, pipe), met, m)
    (familia, params, pipe), met_val, modelo_train = mejor
    ref_val = metricas(y_of["val"], partes["val"]["log_poblacion"].fillna(0))

    # 2b. ajuste fino de gradient boosting dentro del 60 %; se queda solo si mejora en validación
    fino, cols_fino, rejilla = ajuste_fino(partes["train"], cols)
    pipe_fino = gradient_boosting(json.loads(fino["parametros"]))
    m_fino = clone(pipe_fino).fit(partes["train"][cols_fino], y_of["train"])
    met_fino = metricas(y_of["val"], prob(m_fino, partes["val"][cols_fino]))
    base_val = met_val["pr_auc"]
    usa_fino = met_fino["pr_auc"] > base_val
    log.info("Ajuste fino (%s, %s): PR-AUC val %.3f frente a %.3f del mejor candidato -> %s",
             fino["variables"], fino["parametros"], met_fino["pr_auc"], base_val,
             "se usa" if usa_fino else "no mejora, se descarta")
    if usa_fino:
        familia, pipe, cols, met_val, modelo_train = "gradient_boosting", pipe_fino, cols_fino, met_fino, m_fino
        params = {**json.loads(fino["parametros"]), "variables": fino["variables"]}
        X_of = {b: partes[b][cols] for b in partes}

    # validación cruzada agrupada sobre train + val (estabilidad)
    trv = pd.concat([partes["train"], partes["val"]])
    skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEMILLA)
    cv, cv_pob = [], []
    for a, b in skf.split(trv, trv[split.ETIQUETA], groups=trv[split.GRUPO]):
        m = clone(pipe).fit(trv.iloc[a][cols], trv.iloc[a][split.ETIQUETA].astype(int))
        y_b = trv.iloc[b][split.ETIQUETA].astype(int)
        cv.append(average_precision_score(y_b, prob(m, trv.iloc[b][cols])))
        cv_pob.append(average_precision_score(y_b, trv.iloc[b]["log_poblacion"].fillna(0)))

    # 3. ablación con la cartera
    cols_cartera = cols + [c for c in CARTERA if c in df.columns]
    m_cart = clone(pipe).fit(partes["train"][cols_cartera], y_of["train"])
    ablacion = {"sin_cartera": met_val["pr_auc"],
                "con_cartera": float(average_precision_score(
                    y_of["val"], prob(m_cart, partes["val"][cols_cartera])))}

    # 4. importancia por permutación en validación
    perm = permutation_importance(modelo_train, X_of["val"], y_of["val"], scoring="average_precision",
                                  n_repeats=10, random_state=SEMILLA, n_jobs=-1)
    imp = pd.DataFrame({"variable": cols, "caida_pr_auc": perm.importances_mean,
                        "desv": perm.importances_std}).sort_values("caida_pr_auc", ascending=False)
    imp["tema"] = imp["variable"].map(tema)
    por_tema = (imp.assign(positiva=imp["caida_pr_auc"].clip(lower=0))
                .groupby("tema").agg(caida_pr_auc=("positiva", "sum"), variables=("variable", "count"))
                .sort_values("caida_pr_auc", ascending=False).reset_index())

    # 5. prueba, una sola vez, con el modelo entrenado solo con el 60 %
    s_test = prob(modelo_train, X_of["test"])
    met_test = metricas(y_of["test"], s_test)
    ref_test = metricas(y_of["test"], partes["test"]["log_poblacion"].fillna(0))
    log.info("Prueba: PR-AUC %.3f (población %.3f, azar %.3f); recall@50 %.2f",
             met_test["pr_auc"], ref_test["pr_auc"], met_test["pr_auc_azar"], met_test["recall@50"])

    # 6-7. ranking fuera de muestra + saturación
    oof = predicciones_fuera_de_muestra(pipe, df, cols)
    temporal = validacion_temporal(df, oof)
    log.info("Validación temporal: %d municipios con su primer CPD en construcción/planificado; "
             "PR-AUC %.3f (población %.3f, azar %.3f); %d en el top 100", temporal["con_cpd_futuro"],
             temporal["modelo"]["pr_auc"], temporal["referencia_poblacion"]["pr_auc"],
             temporal["modelo"]["pr_auc_azar"], temporal["en_top_100"])
    vista = pd.read_parquet(FEATURES_VISTA, columns=[
        "ine", "mw_cpd_operativos_50km", "mw_cpd_cartera_50km", "mw_libres_max_50km"])
    vista["ine"] = vista["ine"].astype(str)
    rk = df[["ine", "municipio", "provincia", "ccaa", split.ETIQUETA]].copy()
    rk["ine"] = rk["ine"].astype(str)
    rk = rk.merge(vista, on="ine", how="left", validate="one_to_one")
    rk["prob_cpd"] = np.round(oof, 5)
    rk["saturacion_50km"] = saturacion(rk).round(4)
    rk["puntuacion_ajustada"] = (rk["prob_cpd"] * (1 - PESO_SATURACION * rk["saturacion_50km"])).round(5)
    rk["indice_viabilidad"] = (100 * rk["puntuacion_ajustada"].rank(pct=True, method="average")).round(1)
    rk = rk.sort_values("puntuacion_ajustada", ascending=False).reset_index(drop=True)
    rk["puesto"] = np.arange(1, len(rk) + 1)
    rk[split.ETIQUETA] = rk[split.ETIQUETA].astype(bool)
    rk = rk[["puesto", "ine", "municipio", "provincia", "ccaa", split.ETIQUETA, "prob_cpd",
             "saturacion_50km", "puntuacion_ajustada", "indice_viabilidad",
             "mw_cpd_operativos_50km", "mw_cpd_cartera_50km", "mw_libres_max_50km"]]
    met_oof = metricas(rk[split.ETIQUETA].astype(int), rk["prob_cpd"])

    # 8. modelo para el simulador: el del 60 % (o todos los municipios con --reentrenar-todo)
    m_todo = (clone(pipe).fit(df[cols], df[split.ETIQUETA].astype(int)) if reentrenar_todo
              else modelo_train)

    res = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "datos": {"municipios": int(len(df)), "positivos": int(df[split.ETIQUETA].sum()),
                  "variables": len(cols),
                  "bloques": {b: {"municipios": int(len(y_of[b])), "positivos": int(y_of[b].sum())}
                              for b in ("train", "val", "test")}},
        "seleccion": {"candidatos": [{k: (round(v, 4) if isinstance(v, float) else v)
                                      for k, v in f.items()} for f in filas],
                      "elegido": {"familia": familia, "parametros": json.dumps(params),
                                  "pr_auc": met_val["pr_auc"]},
                      "azar": met_val["pr_auc_azar"], "referencia_poblacion": ref_val["pr_auc"]},
        "ajuste_fino": {"elegido": fino, "pr_auc_val": met_fino["pr_auc"], "mejor_candidato_val": base_val,
                        "se_usa": bool(usa_fino), "variables": len(cols_fino),
                        "rejilla": sorted(rejilla, key=lambda f: -f["pr_auc_cv"])[:10]},
        "entrenado_con": "100 %" if reentrenar_todo else "60 %",
        "validacion_cruzada": {"media": float(np.mean(cv)), "desv": float(np.std(cv)),
                               "pliegues": [round(float(v), 4) for v in cv],
                               "poblacion_media": float(np.mean(cv_pob)),
                               "poblacion_desv": float(np.std(cv_pob)),
                               "pliegues_gana_modelo": int(sum(m > p for m, p in zip(cv, cv_pob)))},
        "ablacion": ablacion,
        "prueba": {"modelo": met_test, "referencia_poblacion": ref_test},
        "validacion_temporal": temporal,
        "ranking_fuera_de_muestra": met_oof,
        "importancia_top": imp.head(25).round(5).to_dict("records"),
        "importancia_temas": por_tema.round(4).to_dict("records"),
        "saturacion": {"peso": PESO_SATURACION,
                       "formula": "mw_cpd_50km / (mw_cpd_50km + mw_libres_max_50km)"},
    }

    # salidas
    write_parquet_atomic(rk, RANKING)
    tmp = MODELO.with_name(MODELO.name + ".tmp")
    joblib.dump({"modelo": m_todo, "variables": cols, "familia": familia, "parametros": params,
                 "entrenado": res["fecha"], "etiqueta": split.ETIQUETA,
                 "entrenado_con": res["entrenado_con"]}, tmp)
    os.replace(tmp, MODELO)
    FIGURAS.mkdir(parents=True, exist_ok=True)
    figura_pr({"modelo": (y_of["test"], s_test),
               "población": (y_of["test"], partes["test"]["log_poblacion"].fillna(0))},
              "Prueba: precisión frente a cobertura", FIGURAS / "curva_pr_prueba.png")
    figura_importancia(imp, FIGURAS / "importancia.png")
    METRICAS.parent.mkdir(parents=True, exist_ok=True)
    METRICAS.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    INFORME.write_text(informe(res, rk), encoding="utf-8")
    log.info("Ranking: %d municipios; PR-AUC fuera de muestra %.3f -> %s", len(rk),
             met_oof["pr_auc"], RANKING.name)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Clasificador de viabilidad (M1)")
    ap.add_argument("--reentrenar-todo", action="store_true",
                    help="guardar el modelo reentrenado con todos los municipios (las métricas no cambian)")
    run(ap.parse_args().reentrenar_todo)
