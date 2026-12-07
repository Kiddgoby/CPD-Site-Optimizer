"""Publica en Gold los indicadores de movilidad con las claves del warehouse."""
from __future__ import annotations

import pandas as pd

from config.settings import WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.movilidad import COLUMNAS, SALIDA
from src.ingest.common import DataValidationError, log

MUNICIPIOS = WAREHOUSE_DIR / "features.parquet"
MOVILIDAD = WAREHOUSE_DIR / "features_movilidad.parquet"


@logged_etl("export_movilidad", "silver", [SALIDA, MUNICIPIOS], [MOVILIDAD])
def run() -> None:
    municipios = pd.read_parquet(MUNICIPIOS, columns=["ine"])
    movilidad = pd.read_parquet(SALIDA, columns=["ine", *COLUMNAS])
    for tabla in (municipios, movilidad):
        if not tabla["ine"].str.fullmatch(r"[0-9]{5}").fillna(False).all():
            raise DataValidationError("La movilidad requiere códigos INE de cinco dígitos")
    sin_geografia = (~movilidad["ine"].isin(municipios["ine"])).sum()
    resultado = municipios.merge(movilidad, on="ine", how="left", validate="one_to_one")
    write_parquet_atomic(resultado, MOVILIDAD)
    log.info("Movilidad Gold: %d municipios, %d fuera de la geografía, cobertura %s",
             len(resultado), sin_geografia, resultado[COLUMNAS].count().to_dict())


if __name__ == "__main__":
    run()
