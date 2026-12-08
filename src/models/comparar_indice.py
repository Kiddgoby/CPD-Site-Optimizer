"""Compara el índice experto de la aplicación con una mezcla de CatBoost."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from config.settings import WAREHOUSE_DIR
from src.ingest.common import DataValidationError, file_sha256
from src.models import catboost_yixin, split
from src.models.escenarios import Proyecto, evaluar, puntuar
from src.warehouse.export_movilidad import MOVILIDAD
from src.warehouse.export_resultados import construir

PROYECTOS = (
    Proyecto(mw=20),
    Proyecto(mw=50),
    Proyecto(mw=20, prioridad="agua"),
)
PARAMETROS = {"depth": 4, "auto_class_weights": None}


def _candidatos(movilidad: Path, gold: Path) -> pd.DataFrame:
    """Calcula puntuaciones fuera de provincia para municipios sin CPD operativo."""
    tabla = catboost_yixin.unir_movilidad(split.cargar_modelo().reset_index(drop=True), movilidad)
    etiqueta = split.ETIQUETA
    etiquetas_gold = pd.read_parquet(gold, columns=["ine", etiqueta, "n_cpd_cartera"])
    pares = tabla[["ine", etiqueta, "n_cpd_cartera"]].merge(
        etiquetas_gold, on="ine", how="outer", validate="one_to_one", indicator=True, suffixes=("_modelo", "_gold"),
    )
    if not pares["_merge"].eq("both").all():
        raise DataValidationError("El modelo y los resultados Gold deben cubrir los mismos INE")
    for campo in (etiqueta, "n_cpd_cartera"):
        if not pares[f"{campo}_modelo"].fillna(0).gt(0).eq(pares[f"{campo}_gold"].fillna(0).gt(0)).all():
            raise DataValidationError(f"El modelo y Gold no coinciden en el indicador {campo}")

    y = tabla[etiqueta].astype(int)
    x = tabla.drop(columns=[*split.FUGA, *split.NO_PREDICTORAS, etiqueta], errors="ignore")
    puntuaciones = catboost_yixin._fuera_de_muestra(x, y, tabla[split.GRUPO], PARAMETROS)
    candidatos = tabla.loc[y.eq(0), ["ine", "municipio", "n_cpd_cartera", "log_poblacion"]].copy()
    candidatos["cartera"] = candidatos.pop("n_cpd_cartera").fillna(0).gt(0)
    candidatos["poblacion"] = candidatos.pop("log_poblacion").fillna(0)
    candidatos["catboost"] = puntuaciones[candidatos.index]
    return candidatos


def _resumir(tabla: pd.DataFrame, puntuacion: str) -> dict:
    # El puesto de la aplicación conserva el desempate de su ranking experto.
    if puntuacion == "experto":
        orden = tabla.sort_values("puesto_experto")
    else:
        orden = tabla.sort_values([puntuacion, "ine"], ascending=[False, True])
    top = orden.head(50)[["ine", "municipio", "cartera"]].reset_index(drop=True)
    top["puesto"] = top.index + 1
    return {
        **catboost_yixin.metricas(orden["cartera"], orden[puntuacion]),
        "municipios_top50_con_cartera": top.loc[top["cartera"], ["puesto", "ine", "municipio"]].to_dict("records"),
    }


def comparar(movilidad: Path = MOVILIDAD) -> dict:
    """Aplica el mismo filtro territorial de la aplicación a las cuatro ordenaciones."""
    gold = WAREHOUSE_DIR / "dash_municipios.parquet"
    datos = construir(WAREHOUSE_DIR, None)
    criterios = puntuar(datos)
    candidatos = _candidatos(movilidad, gold)

    escenarios = []
    for proyecto in PROYECTOS:
        filas = evaluar(datos, proyecto, criterios)["municipios"]
        elegibles = pd.DataFrame.from_records(
            [{"ine": f["ine"], "puesto_experto": f["puesto"],
              "experto": sum(v for v in f["contribuciones"].values() if v is not None)}
             for f in filas if f["elegible"]],
            columns=["ine", "puesto_experto", "experto"],
        )
        orden = candidatos.merge(elegibles, on="ine", validate="one_to_one")
        experto_pct = orden["experto"].rank(pct=True)
        catboost_pct = orden["catboost"].rank(pct=True)
        orden["mixto"] = (experto_pct + catboost_pct) / 2
        orden["mixto_catboost_25"] = 0.75 * experto_pct + 0.25 * catboost_pct
        escenarios.append({
            "mw_it": proyecto.mw,
            "pue": proyecto.pue,
            "mw_red": proyecto.potencia_total,
            "prioridad": proyecto.prioridad,
            "elegibles": len(orden),
            "proyectos_elegibles": int(orden["cartera"].sum()),
            "metodos": {m: _resumir(orden, m) for m in ("experto", "mixto", "catboost", "poblacion", "mixto_catboost_25")},
        })
    return {
        "municipios_sin_cpd": len(candidatos),
        "municipios_con_cartera": int(candidatos["cartera"].sum()),
        "sha256": {ruta.name: file_sha256(ruta) for ruta in (gold, split.DATOS_MODELO, movilidad)},
        "escenarios": escenarios,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movilidad", type=Path, default=MOVILIDAD, help="Parquet Gold de movilidad")
    parser.add_argument("--salida", type=Path, help="fichero JSON de resultados")
    args = parser.parse_args()
    contenido = json.dumps(comparar(args.movilidad), ensure_ascii=False, indent=2, allow_nan=False)
    if args.salida is None:
        print(contenido)
    else:
        args.salida.write_text(contenido + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
