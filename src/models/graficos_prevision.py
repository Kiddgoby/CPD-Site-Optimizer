"""
Gráficos de la documentación de los modelos de previsión (docs/11_modelos_explicados.md).

Lee las salidas de src/models/prevision.py y dibuja, siempre con el mismo código de colores:
dato real en AZUL, lo que predijo el modelo en ROJO, la referencia sin modelo en GRIS DISCONTINUO.

Uso (después de python -m src.models.prevision):
    python -m src.models.graficos_prevision
Salida: docs/img/prevision/*.png
"""
from __future__ import annotations

import json

import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from config.settings import ROOT_DIR
from src.ingest.common import log
from src.models.forecasting import cargar_demanda
from src.models.prevision import METRICAS, SALIDA_CALENDARIO, SALIDA_CLIMA_PRUEBA, SALIDA_SERIES

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch  # noqa: E402

CARPETA = ROOT_DIR / "docs" / "img" / "prevision"
REAL, MODELO, REFERENCIA = "#257de0", "#ec4647", "#666666"
BLOQUES = {"entrenamiento": ("#e6e6e6", "Entrenamiento 60 %"), "validacion": ("#fdf0cc", "Validación 20 %"),
           "prueba": ("#e4def9", "Prueba 20 %")}
TEXTO, TEXTO_2 = "#191919", "#666666"
CIUDADES = {"Sevilla": (37.39, -5.98), "Córdoba": (37.88, -4.78), "Madrid": (40.42, -3.70),
            "Zaragoza": (41.65, -0.88), "Valencia": (39.47, -0.38), "Barcelona": (41.39, 2.17),
            "Bilbao": (43.26, -2.93), "A Coruña": (43.36, -8.41), "Las Palmas": (28.12, -15.43)}
NOMBRES = {"F1_demanda": "F1 · Demanda eléctrica de España", "F2_precio_electricidad": "F2 · Precio de la luz (spot)",
           "F3_co2": "F3 · CO₂ por MWh generado", "F4_agua": "F4 · Precio del agua (IPC)",
           "F5_gas": "F5 · Precio del gas (MIBGAS)"}
METODOS = {"gradient_boosting": "modelo de IA", "ingenuo_estacional": "repetir el año anterior",
           "media_mensual_3a": "media de cada mes en 3 años", "climatologia_tendencia": "clima medio + tendencia"}

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXTO_2, "xtick.color": TEXTO_2,
                     "ytick.color": TEXTO_2, "axes.grid": True, "grid.color": "#eeeeee", "grid.linewidth": 0.8,
                     "legend.frameon": False, "figure.dpi": 150})


def _guardar(fig, nombre: str) -> None:
    CARPETA.mkdir(parents=True, exist_ok=True)
    fig.savefig(CARPETA / nombre, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    log.info("  %s", nombre)


def _sombrear_bloques(ax, bloques: dict) -> None:
    for clave, (color, texto) in BLOQUES.items():
        b = bloques[clave]
        x0 = pd.Timestamp(b["desde"])
        x1 = pd.Timestamp(b["hasta"]) + pd.offsets.MonthEnd(1)
        ax.axvspan(x0, x1, color=color, zorder=0, lw=0)
        ax.text(x0 + (x1 - x0) / 2, 1.0, texto, transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=8, color=TEXTO_2)


# ---------------------------------------------------------------- cómo se reparte y cómo aprende
def particion(met: dict) -> None:
    filas = [(NOMBRES[k], m["bloques"]) for k, m in met["series"].items()]
    filas.append(("F6 · Clima (150 puntos)", next(iter(met["clima"].values()))["bloques"]))
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for i, (nombre, b) in enumerate(reversed(filas)):
        for clave, (color, _) in BLOQUES.items():
            x0, x1 = pd.Timestamp(b[clave]["desde"]), pd.Timestamp(b[clave]["hasta"]) + pd.offsets.MonthEnd(1)
            ax.barh(i, x1 - x0, left=x0, height=0.62, color=color, edgecolor="white", linewidth=2)
            ax.text(x0 + (x1 - x0) / 2, i, f"{b[clave]['n']} meses", ha="center", va="center", fontsize=7.5,
                    color=TEXTO)
        ax.text(pd.Timestamp(b["entrenamiento"]["desde"]) - pd.DateOffset(months=3), i, nombre, ha="right",
                va="center", fontsize=9, color=TEXTO)
    ax.set_yticks([])
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.legend(handles=[Patch(color=c, label=t) for c, t in BLOQUES.values()], loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=3)
    ax.set_title("Cómo se reparten los datos: siempre por orden de tiempo (el pasado entrena, el futuro examina)",
                 loc="left", fontsize=11, color=TEXTO)
    _guardar(fig, "particion_60_20_20.png")


def como_aprende() -> None:
    """Gradient boosting en pequeño: cada árbol nuevo corrige lo que los anteriores aún fallan."""
    s = cargar_demanda().loc[:"2021-08-01"]               # solo el 60 % de entrenamiento de F1
    X = np.column_stack([np.arange(len(s)), s.index.month])
    y = s.to_numpy() / 1000
    fig, ejes = plt.subplots(1, 4, figsize=(12, 3), sharey=True)
    for ax, n in zip(ejes, (1, 5, 30, 300)):
        m = HistGradientBoostingRegressor(max_iter=n, learning_rate=0.1, max_leaf_nodes=7, min_samples_leaf=5,
                                          random_state=0, early_stopping=False).fit(X, y)
        pred = m.predict(X)
        ax.plot(s.index, y, color=REAL, lw=1.6, label="real")
        ax.plot(s.index, pred, color=MODELO, lw=1.6, label="modelo")
        err = np.mean(np.abs(pred - y) / y) * 100
        ax.set_title(f"{n} árbol{'es' if n > 1 else ''} · error {err:.1f} %", fontsize=10, color=TEXTO)
        ax.tick_params(axis="x", labelsize=8)
        ax.xaxis.set_major_locator(mdates.YearLocator(3))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ejes[0].set_ylabel("Demanda (TWh al mes)")
    ejes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("Cómo aprende gradient boosting: cada árbol nuevo corrige el error que dejan los anteriores "
                 "(demanda eléctrica, solo datos de entrenamiento)", x=0.01, ha="left", fontsize=11, color=TEXTO)
    fig.tight_layout()
    _guardar(fig, "como_aprende_gradient_boosting.png")


def flujo() -> None:
    pasos = [
        ("1 · Repartir", "60 % entrenar\n20 % validar\n20 % prueba\npor orden de tiempo", "#e6e6e6"),
        ("2 · Elegir ajustes", "8 combinaciones\nprobadas DENTRO\ndel 60 %\n(3 cortes de 12 meses)", "#e6e6e6"),
        ("3 · Entrenar", "300 árboles\npequeños, uno tras\notro; cada uno\ncorrige al anterior", "#e6e6e6"),
        ("4 · Validar", "Predice ~30 meses\nsin mirarlos.\n¿Mejora un 5 %\na la referencia?", "#fdf0cc"),
        ("5 · Calibrar", "Ajusta la banda\np10-p90 para que\ncubra el 80 %\nen validación", "#fdf0cc"),
        ("6 · Examen", "Predice la prueba\nUNA vez con el\nmodelo del 60 %.\nNo se toca después", "#e4def9"),
        ("7 · Prever", "Hasta 2036,\ncon su banda de\nincertidumbre", "#fbe0e0"),
    ]
    fig, ax = plt.subplots(figsize=(15, 3.0))
    ax.set_xlim(0, len(pasos))
    ax.set_ylim(0, 1)
    ax.axis("off")
    for i, (titulo, texto, color) in enumerate(pasos):
        ax.add_patch(FancyBboxPatch((i + 0.06, 0.05), 0.82, 0.8, boxstyle="round,pad=0.01,rounding_size=0.04",
                                    facecolor=color, edgecolor="#bbbbbb"))
        ax.text(i + 0.47, 0.76, titulo, ha="center", va="center", fontsize=10, weight="bold", color=TEXTO)
        ax.text(i + 0.47, 0.4, texto, ha="center", va="center", fontsize=8.5, color=TEXTO, linespacing=1.4)
        if i < len(pasos) - 1:
            ax.annotate("", xy=(i + 1.06, 0.45), xytext=(i + 0.88, 0.45),
                        arrowprops=dict(arrowstyle="->", color=TEXTO_2, lw=1.4))
    ax.set_title("El entrenamiento paso a paso (igual para las seis previsiones)", loc="left", fontsize=11,
                 color=TEXTO)
    _guardar(fig, "flujo_entrenamiento.png")


def recursivo() -> None:
    fig, ax = plt.subplots(figsize=(10, 2.2))
    ax.set_xlim(-0.5, 18.5)
    ax.set_ylim(-0.8, 1.6)
    ax.axis("off")
    for i in range(18):
        real = i < 12
        ax.add_patch(FancyBboxPatch((i - 0.4, 0), 0.8, 0.8, boxstyle="round,pad=0.01,rounding_size=0.08",
                                    facecolor=REAL if real else MODELO, edgecolor="white"))
        ax.text(i, 0.4, "real" if real else f"+{i - 11}", ha="center", va="center", color="white", fontsize=8)
    for i in range(12, 16):
        ax.annotate("", xy=(i, 0.85), xytext=(i - 1, 0.85),
                    arrowprops=dict(arrowstyle="->", color=TEXTO_2, connectionstyle="arc3,rad=-0.6"))
    ax.text(5.5, -0.45, "los 12 últimos meses conocidos", ha="center", color=TEXTO_2, fontsize=9)
    ax.text(14.5, -0.45, "meses previstos: cada uno usa los anteriores,\naunque también sean previstos",
            ha="center", va="top", color=TEXTO_2, fontsize=9)
    ax.set_title("Previsión recursiva: el modelo predice un mes, lo da por bueno y con él predice el siguiente",
                 loc="left", fontsize=11, color=TEXTO)
    _guardar(fig, "prevision_recursiva.png")


# ---------------------------------------------------------------- real frente a previsto
def serie(d: pd.DataFrame, clave: str, m: dict) -> None:
    d = d[d["serie"] == clave]
    real = d[d["tipo"] == "real"]
    fig, ax = plt.subplots(figsize=(11, 3.8))
    _sombrear_bloques(ax, m["bloques"])
    ax.plot(real["fecha"], real["valor"], color=REAL, lw=1.8, label="Dato real")
    for bloque in ("validacion", "prueba"):
        e = d[d["tipo"] == bloque]
        ax.plot(e["fecha"], e["modelo"], color=MODELO, lw=1.8,
                label="Predicho por el modelo de IA" if bloque == "validacion" else None)
        ax.plot(e["fecha"], e["referencia"], color=REFERENCIA, lw=1.4, ls="--",
                label=f"Referencia sin modelo ({METODOS[m['referencia']]})" if bloque == "validacion" else None)
    fut = d[(d["tipo"] == "prevision") & (d["fecha"] <= "2031-12-01")]
    ax.fill_between(fut["fecha"], fut["p10"], fut["p90"], color=MODELO, alpha=0.12, lw=0,
                    label="Previsión: banda probable (80 %)")
    ax.plot(fut["fecha"], fut["valor"], color=MODELO, lw=1.4, ls=":",
            label=f"Previsión que usa la app ({METODOS[m['metodo_app']]})")
    gb, rf = m["prueba"]["gradient_boosting"]["mape"], m["prueba"][m["referencia"]]["mape"]
    ax.set_title(f"{NOMBRES[clave]} — error en la prueba: modelo {gb:.1f} %, referencia {rf:.1f} %",
                 loc="left", fontsize=11, color=TEXTO, pad=16)
    ax.set_ylabel(m["unidad"])
    evaluado = d[d["tipo"].isin(["validacion", "prueba"])]
    valores = pd.concat([real["valor"], fut["valor"], evaluado["modelo"], evaluado["referencia"]])
    minimo, maximo = valores.min(), valores.max()
    ax.set_ylim(0 if minimo < 0.4 * maximo else 0.8 * minimo, maximo * 1.3)
    ax.legend(loc="upper left", fontsize=8, ncol=2)
    _guardar(fig, f"serie_{clave}.png")


def volatilidad(d: pd.DataFrame) -> None:
    """Todas las series en la misma escala: base 100 = media de 2019."""
    colores = {"F1_demanda": "#257de0", "F4_agua": "#00b894", "F3_co2": "#6a4ce2", "F5_gas": "#f47230",
               "F2_precio_electricidad": "#ec4647"}
    etiquetas = {"F1_demanda": "Demanda eléctrica", "F4_agua": "Precio del agua", "F3_co2": "CO₂ por MWh",
                 "F5_gas": "Precio del gas", "F2_precio_electricidad": "Precio de la luz"}
    fig, ax = plt.subplots(figsize=(11, 4.4))
    for desde, hasta, texto in (("2020-03-01", "2020-06-30", "COVID"),
                                ("2021-07-01", "2023-06-30", "crisis energética: gas caro en Europa\n"
                                                             "e invasión de Ucrania (feb. 2022)")):
        ax.axvspan(pd.Timestamp(desde), pd.Timestamp(hasta), color="#f1f1f1", lw=0, zorder=0)
        ax.text(pd.Timestamp(desde), 790, texto, fontsize=8, color=TEXTO_2, va="top", zorder=5,
                bbox=dict(facecolor="white", alpha=0.85, lw=0, pad=1.5))
    finales = {}
    for clave, color in colores.items():
        r = d[(d["serie"] == clave) & (d["tipo"] == "real")].set_index("fecha")["valor"].loc["2015-01-01":]
        idx = 100 * r / r.loc["2019-01-01":"2019-12-01"].mean()
        ax.plot(idx.index, idx, color=color, lw=1.6, label=etiquetas[clave])
        finales[clave] = (idx.index[-1], idx.iloc[-1])
    y_previa = None                                  # etiquetas al final de cada línea, sin pisarse
    for clave, (x, y) in sorted(finales.items(), key=lambda kv: kv[1][1]):
        y = y if y_previa is None else max(y, y_previa + 30)
        ax.text(x + pd.DateOffset(months=2), y, etiquetas[clave], color=TEXTO, fontsize=8, va="center")
        y_previa = y
    ax.axhline(100, color="#bbbbbb", lw=0.8)
    ax.set_ylabel("Índice (media de 2019 = 100)")
    ax.set_ylim(0, 800)
    ax.legend(loc="upper left", fontsize=8)
    ax.set_title("Por qué unas series se predicen bien y otras no: en 2022 la luz y el gas llegaron a multiplicarse "
                 "por más de 5",
                 loc="left", fontsize=11, color=TEXTO)
    _guardar(fig, "volatilidad_comparada.png")


def _punto_mas_cercano(tabla: pd.DataFrame, lat: float, lon: float) -> str:
    p = tabla.drop_duplicates("punto")
    return p.loc[((p["lat"] - lat) ** 2 + (p["lon"] - lon) ** 2).idxmin(), "punto"]


def clima(prueba: pd.DataFrame, met: dict) -> None:
    v = prueba[prueba["variable"] == "temp_max_mes_c"]
    fig, ejes = plt.subplots(1, 2, figsize=(12, 3.6), sharey=True)
    for ax, ciudad in zip(ejes, ("Sevilla", "Bilbao")):
        p = v[v["punto"] == _punto_mas_cercano(v, *CIUDADES[ciudad])].sort_values("fecha")
        ax.fill_between(p["fecha"], p["p10"], p["p90"], color=MODELO, alpha=0.15, lw=0,
                        label="Banda prevista (p10-p90)")
        ax.plot(p["fecha"], p["real"], color=REAL, lw=1.6, label="Máxima real del mes")
        ax.plot(p["fecha"], p["valor"], color=MODELO, lw=1.6, label="Prevista (año normal)")
        ax.axhline(35, color=TEXTO_2, lw=0.9, ls="--")
        ax.text(p["fecha"].iloc[0], 35.6, "35 ºC", fontsize=8, color=TEXTO_2)
        ax.set_title(f"{ciudad}: prueba 2020-2025 (datos nunca vistos)", loc="left", fontsize=10, color=TEXTO)
    ejes[0].set_ylabel("Temperatura máxima del mes (ºC)")
    ejes[0].legend(loc="lower left", fontsize=8)
    a = met["clima"]["temp_max_mes_c"]["prueba"]["aviso_meses_mas_35c"]
    reales = f"{a['reales']:,}".replace(",", ".")
    fig.suptitle(f"F6 · Clima: de {reales} meses-punto que pasaron de 35 ºC, la banda alta avisó del "
                 f"{a['recall_pct']:.0f} %", x=0.01, ha="left", fontsize=11, color=TEXTO)
    fig.tight_layout()
    _guardar(fig, "clima_real_frente_a_previsto.png")


def calendario(cal: pd.DataFrame) -> None:
    colores = {"aire_exterior": "#00b894", "adiabatica": "#f2a600", "enfriadoras": "#ec4647"}
    letras = {"aire_exterior": "A", "adiabatica": "Ad", "enfriadoras": "E"}
    nombres = {"aire_exterior": "aire exterior", "adiabatica": "adiabática", "enfriadoras": "enfriadoras"}
    filas = []
    for ciudad, (la, lo) in CIUDADES.items():
        p = cal[cal["punto"] == _punto_mas_cercano(cal, la, lo)].sort_values("mes")
        filas.append((ciudad, p["modo_recomendado"].tolist()))
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(filas) + 1.4))
    for i, (_, modos) in enumerate(filas):
        for j, modo in enumerate(modos):
            ax.add_patch(plt.Rectangle((j, i), 0.94, 0.88, color=colores[modo]))
            ax.text(j + 0.47, i + 0.44, letras[modo], ha="center", va="center", fontsize=8, color="white",
                    weight="bold")
    ax.set_xlim(0, 12)
    ax.set_ylim(len(filas), 0)
    ax.set_xticks(np.arange(12) + 0.47)
    ax.set_xticklabels(["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"])
    ax.set_yticks(np.arange(len(filas)) + 0.44)
    ax.set_yticklabels([f[0] for f in filas])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.legend(handles=[Patch(color=colores[k], label=f"{letras[k]} = {nombres[k]}") for k in colores],
              loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3, fontsize=8)
    ax.set_title("Calendario de refrigeración 2027-2036: el modo más barato que es seguro incluso en un año caluroso",
                 loc="left", fontsize=11, color=TEXTO)
    _guardar(fig, "calendario_refrigeracion.png")


def run() -> None:
    met = json.loads(METRICAS.read_text(encoding="utf-8"))
    d = pd.read_parquet(SALIDA_SERIES)
    log.info("Gráficos en %s", CARPETA)
    particion(met)
    como_aprende()
    flujo()
    recursivo()
    for clave, m in met["series"].items():
        serie(d, clave, m)
    volatilidad(d)
    clima(pd.read_parquet(SALIDA_CLIMA_PRUEBA), met)
    calendario(pd.read_parquet(SALIDA_CALENDARIO))


if __name__ == "__main__":
    run()
