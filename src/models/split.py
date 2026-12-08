"""Partición de los datos en entrenamiento / validación / prueba (60 / 20 / 20).

- Estratificada: los municipios con CPD operativo se reparten por igual entre los tres bloques.
- Agrupada por provincia: todos los municipios de una provincia caen en el mismo bloque, para que
  vecinos casi idénticos (misma red eléctrica, mismo clima) no estén a la vez en train y en test.
- Semilla fija: todos obtenéis exactamente la misma partición.
- Fichero fijo: StratifiedGroupKFold reparte distinto según la versión de scikit-learn (la 1.6 y
  la 1.7 dan otros bloques que la 1.8 y siguientes). Para que no dependa del ordenador, el grupo
  de cada municipio está guardado en docs/modelo/particion_municipios.csv (hecho con la 1.8+, la
  partición con la que se publicaron los modelos). Si falta algún municipio se calcula como antes.

Uso:
    from src.models.split import cargar_particion
    X_train, y_train, X_val, y_val, X_test, y_test = cargar_particion()
"""
import logging
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from config.settings import WAREHOUSE_DIR

from sklearn.model_selection import StratifiedGroupKFold

DB = WAREHOUSE_DIR / "cpd_warehouse.duckdb"
DATOS_MODELO = WAREHOUSE_DIR / "features_modelo.parquet"   # sale de python -m src.models.limpieza
ETIQUETA = "tiene_cpd_operativo"
GRUPO = "provincia"
SEMILLA = 178  # elegida entre 300 probadas: es la que más se acerca a 60/20/20 (municipios y positivos)
PARTICION_FIJA = Path(__file__).resolve().parents[2] / "docs" / "modelo" / "particion_municipios.csv"
log = logging.getLogger(__name__)

# Columnas que NO pueden entrar al modelo.
# Fuga de la etiqueta: ya contienen (o incluyen al propio municipio en) los CPD operativos.
FUGA = ["n_cpd_operativos", "mw_cpd_operativos", "n_cpd_operativos_50km",
        "mw_cpd_operativos_50km", "dist_cpd_operativo_km", "n_hiperescala_50km",
        # CPD en cartera (planificados o en construcción): casi siempre están donde ya hay CPD,
        # así que delatan la etiqueta (la EDA los marcaba como "revisar").
        "n_cpd_cartera", "mw_cpd_cartera", "n_cpd_cartera_50km", "mw_cpd_cartera_50km",
        # Las instalaciones de PeeringDB son CPD de colocation
        "n_fac_peeringdb_50km"]
# Identificadores y metadatos sin valor predictivo (o que dejarían al modelo memorizar el sitio).
NO_PREDICTORAS = ["ine", "municipio", "provincia", "ccaa", "lat", "lon", "nudo_ree_cercano",
                  "amarre_cable_cercano",
                  "regulacion_provisional", "anio_poblacion", "anio_renta", "periodo_paro",
                  "valor_tasado_origen"]


def cargar_vista() -> pd.DataFrame:
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return con.execute("SELECT * FROM vw_features_municipio").df()
    finally:
        con.close()


def cargar_modelo() -> pd.DataFrame:
    """Dataset limpio para entrenar (una fila por municipio), ver src/models/limpieza.py."""
    if not DATOS_MODELO.exists():
        raise FileNotFoundError(f"Falta {DATOS_MODELO}: ejecuta antes python -m src.models.limpieza")
    return pd.read_parquet(DATOS_MODELO)


def _pliegues_calculados(df: pd.DataFrame) -> np.ndarray:
    skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEMILLA)
    fold = np.full(len(df), -1)
    for i, (_, idx) in enumerate(skf.split(df, df[ETIQUETA], groups=df[GRUPO])):
        fold[idx] = i
    return fold


def pliegues(df: pd.DataFrame) -> np.ndarray:
    """Grupo de provincias (0-4) de cada fila: 0 = prueba, 1 = validación, 2-4 = entrenamiento."""
    if PARTICION_FIJA.exists() and "ine" in df.columns:
        fijo = pd.read_csv(PARTICION_FIJA, dtype={"ine": str}).set_index("ine")["pliegue"]
        fold = df["ine"].astype(str).map(fijo)
        if fold.notna().all():
            return fold.to_numpy(int)
        log.warning("%d municipios no están en %s: se calcula la partición con esta versión de scikit-learn",
                    int(fold.isna().sum()), PARTICION_FIJA.name)
    return _pliegues_calculados(df)


def particionar(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Devuelve {'train','val','test'} con 60/20/20 aproximado, estratificado y por provincia."""
    fold = pd.Series(pliegues(df), index=df.index)
    bloque = fold.map({0: "test", 1: "val"}).fillna("train")
    return {b: df[bloque == b] for b in ("train", "val", "test")}


def cargar_particion():
    """Devuelve X_train, y_train, X_val, y_val, X_test, y_test (sin columnas con fuga)."""
    partes = particionar(cargar_modelo())
    quitar = FUGA + NO_PREDICTORAS + [ETIQUETA]
    salida = []
    for b in ("train", "val", "test"):
        d = partes[b]
        salida += [d.drop(columns=quitar, errors="ignore"), d[ETIQUETA].astype(int)]
    return tuple(salida)


if __name__ == "__main__":
    partes = particionar(cargar_modelo())
    total = sum(len(d) for d in partes.values())
    for b, d in partes.items():
        print(f"{b:5s} {len(d):5d} municipios ({len(d) / total:.0%})  "
              f"con CPD: {int(d[ETIQUETA].sum()):3d}  provincias: {d[GRUPO].nunique()}")
    sol = set(partes['train'][GRUPO]) & set(partes['test'][GRUPO])
    print("Provincias compartidas entre train y test:", len(sol))
    X = cargar_particion()[0]
    print("Variables predictoras:", X.shape[1])
