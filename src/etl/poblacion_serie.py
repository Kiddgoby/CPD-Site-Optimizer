"""
Serie anual de población por municipio (padrón municipal del INE, 2015-2025).

- Entrada: data/bronze/ine/padron_municipios.json, dict {ine: {"nombre": ..., "2025": n, ...}}.
- Se pasa a formato largo (una fila por municipio y año) y se cruza con la lista oficial
  de municipios (data/silver/municipio_geografia.parquet, 8.135 INE).
- Códigos del padrón que no están en la geografía: se descartan (se registra su número
  y los primeros códigos en el log).
- Municipios de la geografía sin padrón: se conservan con población nula en todos los años,
  para que la salida tenga exactamente los mismos 8.135 INE que el resto de la ETL.
- Años que el padrón no trae para un municipio (15 municipios, sobre todo 2015-2016):
  fila con población nula; no se imputa.
- Duplicados por (ine, anio): se eliminan quedándose con el último (se registra el número;
  el diccionario JSON ya es único por código, así que normalmente es 0).

Salida: data/silver/municipio_poblacion_serie.parquet
  ine (string de 5 dígitos), anio (int), poblacion (Int64). Clave única (ine, anio).
Uso: python -m src.etl.poblacion_serie
"""
from __future__ import annotations

import json

import pandas as pd

from config.settings import RAW_DIR, PROCESSED_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import log

PADRON = RAW_DIR / "ine" / "padron_municipios.json"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_poblacion_serie.parquet"
COLUMNAS = ["ine", "anio", "poblacion"]


def padron_a_largo(padron: dict) -> pd.DataFrame:
    """Convierte el dict del padrón en formato largo (ine, anio, poblacion).

    Los códigos se rellenan a 5 dígitos con ceros a la izquierda y la clave
    "nombre" se descarta. Población redondeada a entero (Int64, nulos permitidos).
    """
    filas = [
        {"ine": str(codigo).zfill(5), "anio": int(clave), "poblacion": valor}
        for codigo, datos in padron.items()
        for clave, valor in datos.items()
        if clave != "nombre"
    ]
    largo = pd.DataFrame(filas, columns=COLUMNAS)
    largo["anio"] = largo["anio"].astype("int64")
    largo["poblacion"] = pd.to_numeric(largo["poblacion"], errors="coerce").round().astype("Int64")
    return largo


@logged_etl("poblacion_serie", "ine_padron", [PADRON, GEOGRAFIA], [OUTPUT])
def run() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    padron = json.loads(PADRON.read_text(encoding="utf-8"))
    largo = padron_a_largo(padron)
    geografia = pd.read_parquet(GEOGRAFIA, columns=["ine"])
    ine_geo = sorted(set(geografia["ine"].astype(str)))

    fuera = sorted(set(padron) - set(ine_geo))
    sin_datos = [c for c, datos in padron.items() if not any(k != "nombre" for k in datos)]
    sin_padron = sorted(set(ine_geo) - set(padron))
    log.info("Padrón: %d códigos INE fuera de la geografía (se descartan; %d sin ningún año): %s",
             len(fuera), len(set(fuera) & set(sin_datos)), fuera[:10])
    log.info("Geografía: %d municipios sin padrón (se conservan con población nula): %s",
             len(sin_padron), sin_padron[:10])

    largo = largo[largo["ine"].isin(ine_geo)]
    duplicados = int(largo.duplicated(["ine", "anio"]).sum())
    if duplicados:
        log.warning("Eliminados %d duplicados por (ine, anio)", duplicados)
    largo = largo.drop_duplicates(["ine", "anio"], keep="last")

    anios = sorted(largo["anio"].unique())
    esqueleto = pd.MultiIndex.from_product([ine_geo, anios], names=["ine", "anio"]).to_frame(index=False)
    out = esqueleto.merge(largo, on=["ine", "anio"], how="left")
    out["anio"] = out["anio"].astype("int64")
    out["poblacion"] = out["poblacion"].astype("Int64")

    write_parquet_atomic(out[COLUMNAS], OUTPUT)
    log.info("Población serie: %d filas, %d municipios, años %d-%d, %d sin población",
             len(out), out["ine"].nunique(), out["anio"].min(), out["anio"].max(),
             int(out["poblacion"].isna().sum()))


if __name__ == "__main__":
    run()
