"""
Cobertura de banda ancha por municipio (informe anual del Ministerio para la
Transformación Digital, datos a 30 de junio).

- Entrada: data/bronze/banda_ancha/cobertura_banda_ancha_municipios.xlsx,
  hoja «Municipio_%hogar» (tanto por uno de hogares cubiertos).
- Se toma el año más reciente del informe y se pasa a porcentaje (0-100).
  CMUN viene como entero (sin el cero inicial): se rellena a 5 dígitos.
- Los municipios que no están en el informe (3 de 8.135) quedan con nulos.

Columnas: anio_cobertura, pct_ftth, pct_100mbps, pct_1gbps, pct_4g, pct_5g,
pct_5g_3_5ghz, pct_inalambrico_fijo, y pct_ftth_anio_anterior (evolución).

Salida: data/silver/municipio_banda_ancha.parquet
Uso: python -m src.etl.banda_ancha
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

ENTRADA = RAW_DIR / "banda_ancha" / "cobertura_banda_ancha_municipios.xlsx"
HOJA = "Municipio_%hogar"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_banda_ancha.parquet"
TECNOLOGIAS = {  # prefijo de la columna del Excel -> columna silver
    "FTTH": "pct_ftth",
    "Cob. 100Mbps": "pct_100mbps",
    "Cob. 1Gbps": "pct_1gbps",
    "4G": "pct_4g",
    "5G-Banda 3,5GHz": "pct_5g_3_5ghz",
    "5G": "pct_5g",
    "Inalámbrico fijo": "pct_inalambrico_fijo",
}


def normalizar_columnas(df: pd.DataFrame) -> pd.DataFrame:
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    return df


def columna(df: pd.DataFrame, prefijo: str, anio: int) -> str:
    """Nombre exacto de la columna '<prefijo>... (junio <anio>)' (5G no coge 5G-Banda)."""
    for c in df.columns:
        if c.endswith(f"(junio {anio})") and (c.startswith(prefijo + " ") or c.startswith(prefijo + "(")):
            return c
    raise DataValidationError(f"Banda ancha: no está la columna {prefijo} de {anio}")


@logged_etl("banda_ancha", "banda_ancha", [ENTRADA], [OUTPUT])
def run() -> None:
    if not ENTRADA.exists():
        raise FileNotFoundError(f"Sin cobertura en {ENTRADA} (python -m src.ingest.run_all --only banda_ancha)")
    df = normalizar_columnas(pd.read_excel(ENTRADA, sheet_name=HOJA, engine="openpyxl"))
    anios = sorted({int(a) for c in df.columns for a in re.findall(r"\(junio (\d{4})\)", c)})
    if not anios:
        raise DataValidationError("Banda ancha: no se encuentran columnas por año")
    ultimo = anios[-1]
    df["ine"] = df["CMUN"].astype(int).astype(str).str.zfill(5)
    if df["ine"].duplicated().any():
        raise DataValidationError("Banda ancha: códigos de municipio duplicados")

    datos = pd.DataFrame({"ine": df["ine"]})
    for prefijo, nombre in TECNOLOGIAS.items():
        valores = pd.to_numeric(df[columna(df, prefijo, ultimo)], errors="coerce")
        # El Excel trae ruido de coma flotante (1.000000004): se recorta a 0-1 si es
        # menor que 1e-6; un valor realmente fuera de rango es un error.
        if not valores.dropna().between(-1e-6, 1 + 1e-6).all():
            raise DataValidationError(f"Banda ancha: {prefijo} fuera de 0-1")
        valores = valores.clip(0, 1)
        datos[nombre] = (valores * 100).round(2)
    if len(anios) > 1:
        datos["pct_ftth_anio_anterior"] = (
            pd.to_numeric(df[columna(df, "FTTH", anios[-2])], errors="coerce") * 100).round(2)

    geo = pd.read_parquet(GEOGRAFIA, columns=["ine"])
    out = geo.merge(datos, on="ine", how="left")
    out.insert(1, "anio_cobertura", np.int64(ultimo))
    faltan = out["pct_ftth"].isna().sum()
    log.info("Banda ancha %d: %d municipios, %d sin dato; FTTH mediana %.1f %%, 5G mediana %.1f %%",
             ultimo, len(out), faltan, out["pct_ftth"].median(), out["pct_5g"].median())
    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
