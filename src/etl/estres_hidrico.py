"""
Estrés hídrico por municipio (WRI Aqueduct 4.0, línea base anual).

- Entrada: data/bronze/aqueduct/aqueduct40_baseline_anual_esp.geojson (~300
  polígonos subcuenca x comunidad autónoma).
- Cada municipio toma el polígono que contiene su centroide; si no cae en
  ninguno (costa, bordes simplificados), el más cercano (`aqueduct_asignacion`).
- -9999 = sin dato (Canarias en drr y riesgo global) -> nulo; no se imputa.

Columnas: bws_raw (demanda / recurso renovable), bws_score (0-5), bws_cat,
bws_label, drr_score y drr_cat (riesgo de sequía), riesgo_hidrico_score y
riesgo_hidrico_cat (riesgo hídrico global, ponderación por defecto), pfaf_id.

Salida: data/silver/municipio_estres_hidrico.parquet
Uso: python -m src.etl.estres_hidrico
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import asignar_poligonos
from src.ingest.common import log

ENTRADA = RAW_DIR / "aqueduct" / "aqueduct40_baseline_anual_esp.geojson"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_estres_hidrico.parquet"
COLUMNAS = {  # campo de Aqueduct -> columna silver
    "pfaf_id": "pfaf_id", "bws_raw": "bws_raw", "bws_score": "bws_score",
    "bws_cat": "bws_cat", "bws_label": "bws_label", "drr_score": "drr_score",
    "drr_cat": "drr_cat", "w_awr_def_tot_score": "riesgo_hidrico_score",
    "w_awr_def_tot_cat": "riesgo_hidrico_cat",
}
SIN_DATO = -9999


def atributos(features: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame([f["properties"] for f in features])[list(COLUMNAS)].rename(columns=COLUMNAS)
    num = df.columns.drop(["bws_label"])
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    df[num] = df[num].mask(df[num] <= SIN_DATO)
    df["bws_label"] = df["bws_label"].where(df["bws_cat"].notna())
    return df


@logged_etl("estres_hidrico", "aqueduct", [ENTRADA], [OUTPUT])
def run() -> None:
    if not ENTRADA.exists():
        raise FileNotFoundError(f"Sin Aqueduct en {ENTRADA} (python -m src.ingest.run_all --only aqueduct)")
    features = json.loads(ENTRADA.read_text(encoding="utf-8"))["features"]
    attrs = atributos(features)
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"])
    idx, metodo = asignar_poligonos(geo["lat"], geo["lon"], [f["geometry"] for f in features])

    out = attrs.iloc[idx].reset_index(drop=True)
    out.insert(0, "ine", geo["ine"].astype(str).to_numpy())
    out["pfaf_id"] = out["pfaf_id"].astype("Int64")
    for col in ("bws_cat", "drr_cat", "riesgo_hidrico_cat"):
        out[col] = out[col].round().astype("Int64")
    for col in ("bws_raw", "bws_score", "drr_score", "riesgo_hidrico_score"):
        out[col] = out[col].round(4)
    out["aqueduct_asignacion"] = metodo
    log.info("Estrés hídrico: %d municipios (%d por cercanía); bws_score medio %.2f; "
             "sin riesgo de sequía: %d", len(out), int((metodo == "cercano").sum()),
             out["bws_score"].mean(), int(out["drr_score"].isna().sum()))
    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
