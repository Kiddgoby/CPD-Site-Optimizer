"""
Limpieza final de los datos para el modelo (gold -> gold).

Lee data/gold/features.parquet (la vista vw_features_municipio, una fila por
municipio) y deja data/gold/features_modelo.parquet listo para entrenar.
No toca bronze ni silver: allí los atípicos y los vacíos se conservan tal como
vienen de la fuente (ver docs/04_calidad_datos.md). Aquí se toman las
decisiones que solo tienen sentido para el modelo.

Qué hace, por orden:
1. Quita columnas que no aportan: constantes (un solo valor, sin contar vacíos), textos libres
   (nombre del nudo, del amarre) y duplicadas casi exactas según la EDA
   (Spearman > 0,9: poblacion_2015, parados_medios_12m, pct_inundable_t500,
   renta_mediana_uc) o que se sustituyen por otra nueva (dias_tmedia_menor_18).
2. Rellena los vacíos que tienen significado:
   - mag_max_50km vacío = no hubo terremotos en 50 km -> 0.
   - dist_nudo_100mw_km vacío = no hay ningún nudo de 100 MW en su sistema
     eléctrico (Canarias, Ceuta y Melilla) -> distancia máxima observada y
     marca sin_nudo_100mw.
   Los demás vacíos (renta, población, crecimiento) se dejan vacíos con una
   columna falta_<variable>; se imputan dentro del modelo con la mediana del
   conjunto de entrenamiento, para no filtrar información de validación/prueba.
3. Recorta valores extremos que no son informativos:
   - dist_rio_principal_km a 150 km (en Canarias no hay ríos en la fuente y
     salían distancias de 800 km).
   - crecimiento_poblacion_pct a los percentiles 1 y 99.
4. Pasa a logaritmo (log1p) las variables muy sesgadas (población, conteos,
   MW y precio del suelo), como se decidió en la auditoría de calidad.
5. Crea variables nuevas: es_insular, pct_free_cooling, poblacion_50km
   (población a menos de 50 km, mercado y talento cercano) y
   valor_tasado_provincial.
6. Convierte booleanos a 0/1 y comprueba que no se pierde ningún municipio.

Las columnas con fuga de la etiqueta y los identificadores se conservan en el
fichero (las necesitan la partición y la regla de saturación); split.py las
excluye de los predictores.

Salida: data/gold/features_modelo.parquet
Uso: python -m src.models.limpieza
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from config.settings import WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

ENTRADA = WAREHOUSE_DIR / "features.parquet"
SALIDA = WAREHOUSE_DIR / "features_modelo.parquet"

ETIQUETA = "tiene_cpd_operativo"
PROVINCIAS_INSULARES = {"Balears, Illes", "Palmas, Las", "Santa Cruz de Tenerife"}
RADIO_POBLACION_KM = 50
R_TIERRA_KM = 6371.0

# Textos libres que el modelo no puede usar (y que dejarían memorizar el sitio).
TEXTOS = ["nudo_ree_cercano", "amarre_cable_cercano"]
# Casi duplicadas de otra variable que se queda (Spearman > 0,9 en la EDA).
REDUNDANTES = {
    "poblacion_2015": "poblacion y crecimiento_poblacion_pct",
    "parados_medios_12m": "tasa_paro_aprox_pct",
    "pct_inundable_t500": "pct_inundable_t100",
    "renta_mediana_uc": "renta_neta_persona (además tiene un 17,5 % de vacíos)",
    "dias_tmedia_menor_18": "pct_free_cooling (es la misma variable entre 365)",
}
# Muy sesgadas: se sustituyen por log1p(x) con el prefijo log_.
LOGARITMO = [
    "poblacion", "mw_libres_nudo_cercano", "mw_libres_max_25km", "mw_libres_max_50km",
    "n_sismos_50km", "n_sismos_m4_50km", "n_universidades_30km", "n_bomberos_30km",
    "n_embalses_30km", "n_industrial_10km", "amarres_cable_100km", "valor_tasado_eur_m2",
    "pct_inundable_t100", "poblacion_50km",
]
TOPE_RIO_KM = 150


def _constantes(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if df[c].nunique(dropna=True) <= 1]


def _poblacion_cercana(df: pd.DataFrame, radio_km: float) -> pd.Series:
    """Suma de la población de los municipios a menos de radio_km (incluido el propio)."""
    coords = np.radians(df[["lat", "lon"]].to_numpy())
    arbol = BallTree(coords, metric="haversine")
    vecinos = arbol.query_radius(coords, r=radio_km / R_TIERRA_KM)
    pob = df["poblacion"].fillna(0).to_numpy()
    return pd.Series([pob[i].sum() for i in vecinos], index=df.index)


def limpiar(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Devuelve el dataset limpio y un resumen de lo que se ha hecho."""
    df = df.copy()
    n = len(df)
    resumen: dict = {}
    constantes = _constantes(df)   # solo sobre las columnas de entrada

    # 5 (antes de quitar nada): variables nuevas que usan columnas que luego se van.
    df["es_insular"] = df["provincia"].isin(PROVINCIAS_INSULARES).astype(int)
    df["pct_free_cooling"] = (df["dias_tmedia_menor_18"] / 365).clip(0, 1).round(3)
    df["poblacion_50km"] = _poblacion_cercana(df, RADIO_POBLACION_KM)
    df["valor_tasado_provincial"] = (df["valor_tasado_origen"] != "municipio").astype(int)

    # 1. Columnas que sobran.
    quitar = sorted(set(constantes + TEXTOS + list(REDUNDANTES) + ["valor_tasado_origen"]))
    df = df.drop(columns=[c for c in quitar if c in df.columns])
    resumen["quitadas"] = {"constantes": constantes, "textos": TEXTOS,
                           "redundantes": list(REDUNDANTES), "otras": ["valor_tasado_origen"]}

    # 2. Vacíos con significado.
    resumen["mag_max_50km_rellenadas"] = int(df["mag_max_50km"].isna().sum())
    df["mag_max_50km"] = df["mag_max_50km"].fillna(0.0)
    sin_nudo = df["dist_nudo_100mw_km"].isna()
    df["sin_nudo_100mw"] = sin_nudo.astype(int)
    df.loc[sin_nudo, "dist_nudo_100mw_km"] = df["dist_nudo_100mw_km"].max()
    resumen["sin_nudo_100mw"] = int(sin_nudo.sum())

    # 3. Recortes.
    resumen["rio_recortados"] = int((df["dist_rio_principal_km"] > TOPE_RIO_KM).sum())
    df["dist_rio_principal_km"] = df["dist_rio_principal_km"].clip(upper=TOPE_RIO_KM)
    lo, hi = df["crecimiento_poblacion_pct"].quantile([0.01, 0.99])
    df["crecimiento_poblacion_pct"] = df["crecimiento_poblacion_pct"].clip(lo, hi).round(2)
    resumen["crecimiento_limites"] = [round(float(lo), 2), round(float(hi), 2)]

    # 4. Logaritmos.
    for col in LOGARITMO:
        if (df[col].dropna() < 0).any():
            raise DataValidationError(f"{col} tiene valores negativos: no se puede usar log1p")
        df[f"log_{col}"] = np.log1p(df[col]).round(4)
    df = df.drop(columns=LOGARITMO)

    # 2 (resto). Marcas de "falta dato" para lo que se imputará en el modelo.
    con_vacios = [c for c in df.columns if df[c].isna().any()]
    for col in con_vacios:
        df[f"falta_{col}"] = df[col].isna().astype(int)
    resumen["vacios_para_imputar"] = {c: int(df[c].isna().sum()) for c in con_vacios}

    # 6. Tipos y comprobaciones.
    for col in df.columns:
        if df[col].dtype == bool:
            df[col] = df[col].astype(int)
    if len(df) != n or df["ine"].duplicated().any():
        raise DataValidationError("La limpieza ha perdido o duplicado municipios")
    if df[ETIQUETA].isna().any():
        raise DataValidationError("La etiqueta no puede tener vacíos")
    resumen["filas"], resumen["columnas"] = df.shape
    return df, resumen


@logged_etl("limpieza_modelo", "gold", [ENTRADA], [SALIDA])
def run() -> None:
    if not ENTRADA.exists():
        raise FileNotFoundError(f"Falta {ENTRADA}: ejecuta antes python -m src.warehouse.build")
    df, resumen = limpiar(pd.read_parquet(ENTRADA))
    write_parquet_atomic(df, SALIDA)
    log.info("Limpieza para el modelo: %d municipios x %d columnas -> %s",
             resumen["filas"], resumen["columnas"], SALIDA)
    for clave, valor in resumen.items():
        if clave not in ("filas", "columnas"):
            log.info("  %s: %s", clave, valor)


if __name__ == "__main__":
    run()
