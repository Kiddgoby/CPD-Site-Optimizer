"""
Peligrosidad sísmica oficial por municipio (IGN): NCSE-02 y mapa de PGA 2015.

Complementa a src/etl/sismicidad.py (terremotos observados) con la norma.

- NCSE-02: se une por código INE (`ine_mun`). Los municipios que no están en
  la capa (cambios de código recientes) toman el polígono que contiene su
  centroide. La norma solo lista ab >= 0,04 g: los no listados tienen
  ab_ncse02_g = 0 y ncse02_listado = False (no es un vacío, es «< 0,04 g»).
  coeficient "(1.0)" -> k_ncse02 = 1.0 (no listados: nulo).
- PGA 475 años (mapa 2015): banda de 0,01 g que contiene el centroide (o la
  más cercana si cae fuera, p. ej. en la costa).

Salida: data/silver/municipio_peligrosidad_sismica.parquet
  ine, ab_ncse02_g, k_ncse02, ncse02_listado, ncse02_asignacion, pga475_g, pga475_asignacion
Uso: python -m src.etl.peligrosidad_sismica
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.geo import asignar_poligonos
from src.ingest.common import log

ENTRADA = RAW_DIR / "riesgo_sismico"
NCSE = ENTRADA / "ncse02_municipios.geojson"
PGA = ENTRADA / "pga475_2015.geojson"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
OUTPUT = PROCESSED_DIR / "municipio_peligrosidad_sismica.parquet"


def decimal(valor) -> float:
    """'0.14', '0,14' o '(1.0)' -> float; nulo -> NaN."""
    if valor is None:
        return np.nan
    texto = str(valor).strip().strip("()").replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return np.nan


@logged_etl("peligrosidad_sismica", "riesgo_sismico", [ENTRADA], [OUTPUT])
def run() -> None:
    if not NCSE.exists() or not PGA.exists():
        raise FileNotFoundError(f"Sin capas del IGN en {ENTRADA} (python -m src.ingest.run_all --only riesgo_sismico)")
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "lat", "lon"])
    geo["ine"] = geo["ine"].astype(str)

    ncse = json.loads(NCSE.read_text(encoding="utf-8"))["features"]
    attrs = pd.DataFrame([{"ine": f["properties"].get("ine_mun"),
                           "ab": decimal(f["properties"].get("aceleracion")),
                           "k": decimal(f["properties"].get("coeficient"))} for f in ncse])
    por_codigo = attrs.dropna(subset=["ine"]).drop_duplicates("ine").set_index("ine")
    out = geo[["ine"]].copy()
    out["ab_ncse02_g"] = out["ine"].map(por_codigo["ab"])
    out["k_ncse02"] = out["ine"].map(por_codigo["k"])
    out["ncse02_asignacion"] = np.where(out["ine"].isin(por_codigo.index), "codigo", None)
    faltan = out["ncse02_asignacion"].isna().to_numpy()
    if faltan.any():
        idx, metodo = asignar_poligonos(geo.loc[faltan, "lat"], geo.loc[faltan, "lon"],
                                        [f["geometry"] for f in ncse])
        out.loc[faltan, "ab_ncse02_g"] = attrs["ab"].to_numpy()[idx]
        out.loc[faltan, "k_ncse02"] = attrs["k"].to_numpy()[idx]
        out.loc[faltan, "ncse02_asignacion"] = metodo
    out["ncse02_listado"] = out["ab_ncse02_g"].notna()
    out["ab_ncse02_g"] = out["ab_ncse02_g"].fillna(0.0).round(3)

    pga = json.loads(PGA.read_text(encoding="utf-8"))["features"]
    idx, metodo = asignar_poligonos(geo["lat"], geo["lon"], [f["geometry"] for f in pga])
    out["pga475_g"] = np.round([decimal(pga[i]["properties"].get("pga0475")) for i in idx], 3)
    out["pga475_asignacion"] = metodo

    log.info("Peligrosidad sísmica: %d municipios; NCSE-02 listados %d (sin código: %d); "
             "PGA fuera de banda: %d; ab máx %.2f g", len(out), int(out["ncse02_listado"].sum()),
             int(faltan.sum()), int((metodo == "cercano").sum()), out["ab_ncse02_g"].max())
    write_parquet_atomic(out, OUTPUT)


if __name__ == "__main__":
    run()
