"""Compara dos previsiones mensuales y publica un horizonte de diez años."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib
import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

from config.settings import ROOT_DIR, WAREHOUSE_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, file_sha256, log

matplotlib.use("Agg")
from matplotlib import pyplot as plt

ENTRADA = WAREHOUSE_DIR / "dash_demanda_mensual.parquet"
PREVISION = WAREHOUSE_DIR / "prevision_demanda_yixin.parquet"
PRUEBA = WAREHOUSE_DIR / "prueba_demanda_yixin.parquet"
METRICAS = WAREHOUSE_DIR / "metricas_demanda_yixin.json"
FIGURA = ROOT_DIR / "docs" / "img" / "demanda_yixin.png"
HORIZONTE = 120
MESES_BLOQUE = 24
N_VALIDACIONES = 3
REFERENCIA = "estacional"
SARIMA = "sarima"
ORDEN = (1, 0, 1)
ORDEN_ESTACIONAL = (0, 1, 1, 12)


def cargar_serie(tabla: pd.DataFrame, corte: pd.Period) -> pd.Series:
    """Conserva los meses confirmados y comprueba unidad, fechas y continuidad."""
    meses = pd.PeriodIndex(tabla["mes"], freq="M", name="mes")
    gwh = pd.to_numeric(tabla["demanda_mwh"], errors="coerce").to_numpy(dtype=float) / 1000
    serie = pd.Series(gwh, index=meses, name="demanda_gwh").sort_index()
    if meses.hasnans or corte not in meses:
        raise DataValidationError("La fecha de corte debe existir en la serie mensual")
    serie = serie.loc[serie.index <= corte]
    esperado = pd.period_range(serie.index[0], corte, freq="M")
    if not serie.index.equals(esperado):
        raise DataValidationError("La serie mensual tiene huecos o fechas duplicadas")
    if not (np.isfinite(serie).all() and serie.gt(0).all()):
        raise DataValidationError("La demanda mensual debe ser positiva y finita")
    return serie


def estacional(historia: pd.Series, meses: int) -> np.ndarray:
    """Repite los doce últimos meses conocidos en orden cronológico."""
    return np.resize(historia.to_numpy()[-12:], meses)


def sarima(historia: pd.Series, meses: int) -> np.ndarray:
    """Ajusta un SARIMA estacional en logaritmos y devuelve la previsión en GWh."""
    modelo = SARIMAX(np.log(historia), order=ORDEN, seasonal_order=ORDEN_ESTACIONAL)
    ajuste = modelo.fit(method="powell", maxiter=150, disp=False)
    if not ajuste.mle_retvals.get("converged", False):
        raise DataValidationError("SARIMA no convergió para el bloque temporal")
    prediccion = np.exp(np.asarray(ajuste.forecast(meses)))
    if not (np.isfinite(prediccion).all() and (prediccion > 0).all()):
        raise DataValidationError("SARIMA devolvió una previsión no válida")
    return prediccion


METODOS = {REFERENCIA: estacional, SARIMA: sarima}
ETIQUETAS = {REFERENCIA: "Referencia estacional", SARIMA: "SARIMA"}


def metricas(real: np.ndarray, previsto: np.ndarray) -> dict:
    error = previsto - real
    return {
        "mae_gwh": float(np.mean(np.abs(error))),
        "rmse_gwh": float(np.sqrt(np.mean(error**2))),
        "mape_pct": float(100 * np.mean(np.abs(error) / real)),
        "sesgo_gwh": float(np.mean(error)),
    }


def evaluar(serie: pd.Series) -> tuple[dict, pd.DataFrame]:
    """Elige por RMSE en tres bloques sin solapamiento y reserva el último para prueba."""
    inicio = len(serie) - MESES_BLOQUE * (N_VALIDACIONES + 1)
    if inicio < 36:
        raise DataValidationError("Se requieren al menos 132 meses completos para esta evaluación")
    bloques = []
    filas = []
    for offset in range(0, MESES_BLOQUE * N_VALIDACIONES, MESES_BLOQUE):
        limite = inicio + offset
        historia, real = serie.iloc[:limite], serie.iloc[limite:limite + MESES_BLOQUE]
        previstos = {nombre: funcion(historia, len(real)) for nombre, funcion in METODOS.items()}
        bloques.append({
            "ultimo_mes_entrenamiento": str(historia.index[-1]),
            "validacion_desde": str(real.index[0]),
            "validacion_hasta": str(real.index[-1]),
            "metricas": {nombre: metricas(real.to_numpy(), p) for nombre, p in previstos.items()},
        })
        filas.append(pd.DataFrame({"real": real.to_numpy(), **previstos}))

    validacion = pd.concat(filas, ignore_index=True)
    resultados = {nombre: metricas(validacion["real"].to_numpy(), validacion[nombre].to_numpy())
                  for nombre in METODOS}
    elegido = min(resultados, key=lambda nombre: resultados[nombre]["rmse_gwh"])

    historia, real = serie.iloc[:-MESES_BLOQUE], serie.iloc[-MESES_BLOQUE:]
    previstos = {nombre: funcion(historia, len(real)) for nombre, funcion in METODOS.items()}
    prueba = pd.DataFrame({
        "mes": real.index.to_timestamp(), "real_gwh": real.to_numpy(),
        **{f"{nombre}_gwh": vector for nombre, vector in previstos.items()},
    })
    return {
        "metodo_elegido": elegido,
        "validacion": {"bloques": bloques, "global": resultados},
        "prueba": {nombre: metricas(real.to_numpy(), p) for nombre, p in previstos.items()},
        "prueba_desde": str(real.index[0]),
        "prueba_hasta": str(real.index[-1]),
    }, prueba


def graficar(serie: pd.Series, futuro: pd.DataFrame, prueba: pd.DataFrame,
            metodo: str, destino: Path) -> None:
    """Muestra el contraste en prueba y los 120 meses que quedan fuera de la historia."""
    figura, (ax_prueba, ax_futuro) = plt.subplots(2, 1, figsize=(11, 6.7), layout="constrained")
    colores = {REFERENCIA: "#07846f", SARIMA: "#c06628"}

    ax_prueba.plot(prueba["mes"], prueba["real_gwh"], label="Demanda observada", color="#182c49", lw=2)
    for nombre in METODOS:
        ax_prueba.plot(prueba["mes"], prueba[f"{nombre}_gwh"], label=ETIQUETAS[nombre],
                       color=colores[nombre], lw=1.5, linestyle="--")
    ax_prueba.set_title("Comparación en los 24 meses de prueba", loc="left")
    ax_prueba.legend(loc="best", ncols=3, frameon=False, fontsize=9)

    fechas = serie.index.to_timestamp()
    ax_futuro.plot(fechas, serie, label="Demanda observada", color="#182c49", lw=1.35)
    ax_futuro.plot(futuro["mes"], futuro["demanda_prevista_gwh"], label=ETIQUETAS[metodo],
                   color=colores[metodo], lw=1.45)
    ax_futuro.axvspan(futuro["mes"].iloc[0], futuro["mes"].iloc[-1], color="#e1ece9", alpha=0.65)
    ax_futuro.set_title("Proyección de los 120 meses siguientes", loc="left")
    ax_futuro.legend(loc="best", ncols=2, frameon=False, fontsize=9)

    for eje in (ax_prueba, ax_futuro):
        eje.set_ylabel("Demanda (GWh)")
        eje.grid(axis="y", alpha=0.22)
        eje.spines[["top", "right"]].set_visible(False)
    figura.suptitle("Demanda eléctrica mensual de España · REE", fontsize=17, fontweight="bold")
    figura.savefig(destino, dpi=150)
    plt.close(figura)


@logged_etl("demanda_yixin", "gold", [ENTRADA], [PREVISION, PRUEBA, METRICAS, FIGURA])
def run(corte: pd.Period) -> None:
    serie = cargar_serie(pd.read_parquet(ENTRADA), corte)
    resultados, prueba = evaluar(serie)
    metodo = resultados["metodo_elegido"]
    meses = pd.period_range(corte + 1, periods=HORIZONTE, freq="M").to_timestamp()
    futuro = pd.DataFrame({
        "mes": meses,
        "demanda_prevista_gwh": METODOS[metodo](serie, HORIZONTE),
        "metodo": metodo,
    })
    resultados.update({
        "ambito": "España",
        "fuente": ENTRADA.name,
        "sha256_entrada": file_sha256(ENTRADA),
        "serie_desde": str(serie.index[0]),
        "corte": str(corte),
        "meses_utilizados": len(serie),
        "horizonte_meses": HORIZONTE,
        "sarima": {"orden": ORDEN, "orden_estacional": ORDEN_ESTACIONAL,
                   "optimizador": "powell", "maxiter": 150, "transformacion": "log"},
        "total_previsto_gwh": float(futuro["demanda_prevista_gwh"].sum()),
    })

    FIGURA.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=WAREHOUSE_DIR) as directorio:
        tmp = Path(directorio)
        write_parquet_atomic(futuro, tmp / PREVISION.name)
        write_parquet_atomic(prueba, tmp / PRUEBA.name)
        graficar(serie, futuro, prueba, metodo, tmp / FIGURA.name)
        (tmp / METRICAS.name).write_text(json.dumps(resultados, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
        for destino in (PREVISION, PRUEBA, FIGURA, METRICAS):
            (tmp / destino.name).replace(destino)
    log.info("Demanda: %s, %d meses proyectados tras %s", metodo, HORIZONTE, corte)


def _mes(valor: str) -> pd.Period:
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", valor):
        raise argparse.ArgumentTypeError("usa el formato AAAA-MM")
    return pd.Period(valor, freq="M")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corte", type=_mes, required=True, help="último mes completo verificado")
    run(parser.parse_args().corte)
