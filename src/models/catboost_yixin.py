"""Entrena y evalúa un candidato CatBoost con la partición común del proyecto."""
from __future__ import annotations

import argparse
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, __version__ as version_catboost
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedGroupKFold

from config.settings import WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.movilidad import COLUMNAS as INDICADORES_MOVILIDAD
from src.ingest.common import DataValidationError, file_sha256, log
from src.models import split
from src.warehouse.export_movilidad import MOVILIDAD

FEATURES = WAREHOUSE_DIR / "features.parquet"
RANKING = WAREHOUSE_DIR / "ranking_catboost_yixin.parquet"
PARTICION = WAREHOUSE_DIR / "particion_catboost_yixin.parquet"
MODELO = WAREHOUSE_DIR / "modelo_catboost_yixin.cbm"
METRICAS = WAREHOUSE_DIR / "metricas_catboost_yixin.json"
ENTORNO = ["mw_libres_max_50km", "bws_score", "pct_inundable_t100"]
ESCENARIOS = [
    {"nombre": "20 MW TI", "mw_ti": 20, "pue": 1.3, "peso_agua": 1},
    {"nombre": "50 MW TI", "mw_ti": 50, "pue": 1.3, "peso_agua": 1},
    {"nombre": "20 MW TI, prioridad hídrica", "mw_ti": 20, "pue": 1.3, "peso_agua": 2},
]


def _ajustar(x: pd.DataFrame, y: pd.Series, parametros: dict) -> CatBoostClassifier:
    return CatBoostClassifier(
        iterations=400, learning_rate=0.05, l2_leaf_reg=5, random_seed=split.SEMILLA,
        thread_count=4, allow_writing_files=False, verbose=False, **parametros,
    ).fit(x, y)


def _puntuacion(modelo: CatBoostClassifier, x: pd.DataFrame) -> np.ndarray:
    return modelo.predict_proba(x)[:, 1]


def metricas(y: pd.Series, puntuacion: np.ndarray | pd.Series) -> dict:
    """Evalúa un ranking. En igualdad se conserva el orden común del dataset."""
    etiqueta = y.to_numpy(dtype=int)
    orden = np.argsort(-np.asarray(puntuacion), kind="stable")
    positivos = int(etiqueta.sum())
    resultado = {
        "municipios": len(etiqueta),
        "positivos": positivos,
        "pr_auc": float(average_precision_score(etiqueta, puntuacion)) if positivos else None,
    }
    for k in (10, 50, 100):
        aciertos = int(etiqueta[orden[:k]].sum())
        resultado[f"aciertos@{k}"] = aciertos
        resultado[f"recall@{k}"] = aciertos / positivos if positivos else None
    return resultado


def _validar_ine(tabla: pd.DataFrame) -> pd.DataFrame:
    tabla["ine"] = tabla["ine"].astype("string")
    if not tabla["ine"].str.fullmatch(r"[0-9]{5}").fillna(False).all() or not tabla["ine"].is_unique:
        raise DataValidationError("Se necesita un INE de cinco dígitos único por municipio")
    return tabla


def unir_movilidad(tabla: pd.DataFrame, ruta: Path) -> pd.DataFrame:
    """Añade las variables censales conservando el orden y la cobertura del modelo."""
    tabla = _validar_ine(tabla.copy())
    movilidad = _validar_ine(pd.read_parquet(ruta, columns=["ine", *INDICADORES_MOVILIDAD]))
    if set(tabla["ine"]) != set(movilidad["ine"]):
        raise DataValidationError("La movilidad Gold no cubre los mismos INE que la tabla del modelo")
    return tabla.merge(movilidad, on="ine", how="left", validate="one_to_one")


def _fuera_de_muestra(x: pd.DataFrame, y: pd.Series, grupos: pd.Series, parametros: dict) -> np.ndarray:
    """Puntúa cada provincia con un modelo que no ha entrenado con ella."""
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=split.SEMILLA)
    resultado = np.full(len(x), np.nan)
    for ajuste, prueba in folds.split(x, y, groups=grupos):
        modelo = _ajustar(x.iloc[ajuste], y.iloc[ajuste], parametros)
        resultado[prueba] = _puntuacion(modelo, x.iloc[prueba])
    if not np.isfinite(resultado).all():
        raise DataValidationError("Faltan puntuaciones fuera de muestra")
    return resultado


def comparar_escenario(candidatos: pd.DataFrame, escenario: dict) -> dict:
    """Mantiene fijo el filtro eléctrico y compara el top 10 de dos ordenaciones."""
    mw = escenario["mw_ti"] * escenario["pue"]
    conocidas = candidatos.dropna(subset=ENTORNO)
    elegibles = conocidas.loc[conocidas[ENTORNO[0]].ge(mw)].copy()
    # Los percentiles ponen MW, estrés hídrico y riesgo de inundación en la misma escala.
    margen = (elegibles[ENTORNO[0]] - mw).rank(pct=True)
    agua = elegibles[ENTORNO[1]].rank(pct=True, ascending=False)
    inundacion = elegibles[ENTORNO[2]].rank(pct=True, ascending=False)
    peso_agua = escenario["peso_agua"]
    elegibles["reglas"] = (margen + peso_agua * agua + inundacion) / (2 + peso_agua)
    elegibles["reglas_y_modelo"] = (
        elegibles["reglas"].rank(pct=True) + elegibles["puntuacion_oof"].rank(pct=True)
    ) / 2
    resultado = {
        **escenario,
        "mw_requeridos": mw,
        "municipios_elegibles": len(elegibles),
        "municipios_sin_datos_completos": len(candidatos) - len(conocidas),
        "positivos_elegibles": int(elegibles["primer_cpd_cartera"].sum()),
    }
    for metodo in ("reglas", "reglas_y_modelo"):
        orden = elegibles.sort_values([metodo, "ine"], ascending=[False, True])
        top10 = orden.head(10)
        resultado[metodo] = {
            "aciertos@10": int(top10["primer_cpd_cartera"].sum()),
            "aciertos@50": int(orden.head(50)["primer_cpd_cartera"].sum()),
            "top10": top10[["ine", "municipio", "primer_cpd_cartera"]].to_dict("records"),
        }
    return resultado


def _entrenar(con_movilidad: bool, salidas: tuple[Path, ...]) -> None:
    ranking_path, particion_path, modelo_path, metricas_path = salidas
    tabla = _validar_ine(split.cargar_modelo().reset_index(drop=True))
    entorno = _validar_ine(pd.read_parquet(FEATURES, columns=["ine", *ENTORNO]))
    if set(tabla["ine"]) != set(entorno["ine"]):
        raise DataValidationError("Las dos instantáneas de Gold no cubren los mismos INE")
    huella_movilidad = None
    if con_movilidad:
        tabla = unir_movilidad(tabla, MOVILIDAD)
        huella_movilidad = file_sha256(MOVILIDAD)
    quitar = [*split.FUGA, *split.NO_PREDICTORAS, split.ETIQUETA]
    x = tabla.drop(columns=quitar, errors="ignore")
    if len(x.select_dtypes(include=["number", "bool"]).columns) != x.shape[1]:
        raise DataValidationError("Se esperaban variables predictoras numéricas")
    y = tabla[split.ETIQUETA].astype(int)
    poblacion = tabla["log_poblacion"].fillna(0)
    partes = split.particionar(tabla)
    train, val, test = (partes[bloque].index for bloque in ("train", "val", "test"))

    ensayos = []
    for depth, balance in product((3, 4), (None, "SqrtBalanced")):
        parametros = {"depth": depth, "auto_class_weights": balance}
        modelo = _ajustar(x.loc[train], y.loc[train], parametros)
        resultados = metricas(y.loc[val], _puntuacion(modelo, x.loc[val]))
        ensayos.append({"parametros": parametros, **resultados})
        log.info("Validación CatBoost %s: PR-AUC %.4f", parametros, resultados["pr_auc"])
    mejor = max(ensayos, key=lambda intento: intento["pr_auc"])
    parametros = mejor["parametros"]
    ajuste_final = train.append(val)
    modelo_prueba = _ajustar(x.loc[ajuste_final], y.loc[ajuste_final], parametros)
    prueba = metricas(y.loc[test], _puntuacion(modelo_prueba, x.loc[test]))
    oof = _fuera_de_muestra(x, y, tabla[split.GRUPO], parametros)
    candidatos = tabla.loc[y.eq(0), ["ine", "municipio"]].copy()
    candidatos["primer_cpd_cartera"] = tabla["n_cpd_cartera"].fillna(0).gt(0)
    candidatos["puntuacion_oof"] = oof[candidatos.index]
    candidatos["poblacion"] = poblacion
    candidatos = candidatos.merge(entorno, on="ine", validate="one_to_one")

    hash_modelo = file_sha256(split.DATOS_MODELO)
    balance = parametros["auto_class_weights"] or "sin-pesos"
    version = f"catboost-{version_catboost}-{hash_modelo[:12]}-d{parametros['depth']}-{balance}"
    if huella_movilidad:
        version += f"-movilidad-{huella_movilidad[:12]}"
    modelo = _ajustar(x, y, parametros)
    ranking = tabla[["ine", "municipio", "provincia"]].copy()
    ranking["puntuacion_modelo"] = _puntuacion(modelo, x)
    ranking["version_modelo"] = version
    ranking = ranking.sort_values(["puntuacion_modelo", "ine"], ascending=[False, True])
    asignaciones = pd.concat([
        parte[["ine", split.GRUPO, split.ETIQUETA]].assign(bloque=bloque)
        for bloque, parte in partes.items()
    ]).sort_values("ine")
    resultados = {
        "version_modelo": version,
        "sha256_features_modelo": hash_modelo,
        "sha256_features": file_sha256(FEATURES),
        "sha256_features_movilidad": huella_movilidad,
        "predictoras": x.columns.tolist(),
        "particion": {
            bloque: {"municipios": len(parte), "positivos": int(parte[split.ETIQUETA].sum())}
            for bloque, parte in partes.items()
        },
        "seleccion": {"ensayos": ensayos, "elegido": mejor, "poblacion": metricas(y.loc[val], poblacion.loc[val])},
        "prueba": {"modelo": prueba, "poblacion": metricas(y.loc[test], poblacion.loc[test])},
        "cartera": {
            "modelo": metricas(candidatos["primer_cpd_cartera"], candidatos["puntuacion_oof"]),
            "poblacion": metricas(candidatos["primer_cpd_cartera"], candidatos["poblacion"]),
        },
        "escenarios": [comparar_escenario(candidatos, escenario) for escenario in ESCENARIOS],
    }
    with TemporaryDirectory(dir=WAREHOUSE_DIR) as directorio:
        temporal = Path(directorio)
        modelo.save_model(str(temporal / modelo_path.name))
        (temporal / metricas_path.name).write_text(
            json.dumps(resultados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        for frame, destino in ((ranking, ranking_path), (asignaciones, particion_path)):
            write_parquet_atomic(frame.reset_index(drop=True), temporal / destino.name)
        for destino in (modelo_path, ranking_path, particion_path, metricas_path):
            (temporal / destino.name).replace(destino)
    log.info("CatBoost: %d municipios, %d predictoras, PR-AUC de prueba %.4f", len(x), x.shape[1], prueba["pr_auc"])


def run(con_movilidad: bool = False) -> None:
    """Publica el comparador original o una variante con salidas separadas."""
    sufijo = "_movilidad" if con_movilidad else ""
    salidas = tuple(p.with_stem(p.stem + sufijo) for p in (RANKING, PARTICION, MODELO, METRICAS))
    entradas = [split.DATOS_MODELO, FEATURES]
    if con_movilidad:
        entradas.append(MOVILIDAD)
    logged_etl(f"catboost_yixin{sufijo}", "gold", entradas, salidas)(_entrenar)(con_movilidad, salidas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movilidad", action="store_true", help="añade los indicadores INE de movilidad")
    run(parser.parse_args().movilidad)
