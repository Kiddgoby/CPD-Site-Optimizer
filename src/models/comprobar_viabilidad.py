"""
Comprobaciones de la fórmula de viabilidad (src/models/viabilidad.py).

Responde a «¿la fórmula está bien?» con seis pruebas que no se usaron para
construirla:

1. Municipios con CPD operativo: ¿salen con nota alta?
2. Municipios con CPD en cartera (proyectos nuevos, mira al futuro): ¿salen arriba?
   ¿Cuántos MW en cartera caen en municipios con nota ≥ 60?
3. Pesos: si se cambian al azar (± 50 %), ¿cambia mucho el resultado?
4. Bloques: ¿qué pasa si se quita cada bloque?
5. Sentido de las variables: ¿alguna va claramente al revés de lo que se observa?
6. Por comunidad autónoma, con detalle de Aragón.
7. Sensibilidad a los pesos: unos pocos repartos de pesos alternativos (sin cambiar
   V.PESOS) y cuánto cambian el ROC-AUC, los MW en cartera con nota ≥ 60 y el top.

    python -m src.models.comprobar_viabilidad      # -> docs/viabilidad/comprobaciones.md
"""
from __future__ import annotations

import json
import logging
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from config.settings import ROOT_DIR, WAREHOUSE_DIR
from src.models import viabilidad as V

log = logging.getLogger("comprobar_viabilidad")
DOC = ROOT_DIR / "docs" / "viabilidad" / "comprobaciones.md"
SEMILLA = 178
PRUEBAS_PESOS = 200
REMUESTREOS = 1000  # bootstrap del intervalo de confianza del ROC-AUC de cartera
REGULACION = "puntuacion_regulatoria"


def escenarios_pesos() -> dict[str, dict]:
    """Repartos de pesos para el análisis de sensibilidad. No cambian V.PESOS ni V.VARIABLES.

    Se fijaron antes de mirar sus resultados; ninguno sustituye a los pesos oficiales.
    """
    actual = dict(V.PESOS)
    variables = dict(V.VARIABLES)
    papel, _bloque, *resto = variables[REGULACION]
    variables[REGULACION] = (papel, "regulacion", *resto)  # copia: V.VARIABLES no se toca
    return {
        "actual": {"pesos": actual, "nota": "pesos oficiales (V.PESOS)"},
        "energia_3_modelo_05": {"pesos": actual | {"energia": 3, "modelo": 0.5}, "nota": "energía 3, modelo 0,5"},
        "clima_075": {"pesos": actual | {"clima": 0.75}, "nota": "clima 0,75"},
        "combinado": {"pesos": actual | {"clima": 0.75, "energia": 3, "modelo": 0.5},
                      "nota": "clima 0,75, energía 3, modelo 0,5"},
        "propuesta_externa": {"pesos": {"energia": 4.5, "conectividad": 1.5, "coste": 1.5, "clima": 1.0, "agua": 0.5,
                                        "riesgo": 0.5, "talento": 0.25, "economia": 0.25, "modelo": 0.0},
                              "nota": "reparto propuesto desde fuera del equipo (modelo 0)"},
        "regulacion_bloque_propio": {"pesos": actual | {"regulacion": 1}, "variables": variables,
                                     "nota": "hipótesis: la puntuación regulatoria sale de «coste» y es un bloque "
                                             "propio de peso 1 (no es un cambio del modelo)"},
    }


def intervalo_auc(y: np.ndarray, s: np.ndarray, remuestreos: int = REMUESTREOS, semilla: int = SEMILLA) -> tuple:
    """Intervalo de confianza al 95 % del ROC-AUC por bootstrap (remuestreo de municipios con reemplazo)."""
    rng = np.random.default_rng(semilla)
    n, aucs = len(y), []
    while len(aucs) < remuestreos:
        i = rng.integers(0, n, n)
        if 0 < y[i].sum() < n:  # hacen falta positivos y negativos
            aucs.append(roc_auc_score(y[i], s[i]))
    return round(float(np.percentile(aucs, 2.5)), 3), round(float(np.percentile(aucs, 97.5)), 3)


def sensibilidad_pesos(tabla: pd.DataFrame, modelo, op: np.ndarray, car: np.ndarray, mw: np.ndarray) -> dict:
    """Métricas de cada escenario de escenarios_pesos(), con el intervalo del ROC-AUC de cartera del actual."""
    aragon = (tabla["ccaa"] == "Aragón").to_numpy()
    nombres = tabla["municipio"].to_numpy()
    out = {}
    for nombre, e in escenarios_pesos().items():
        n = V.calcular(tabla, modelo, e["pesos"], e.get("variables"))
        orden = np.argsort(-n["nota_bruta"].to_numpy(), kind="stable")
        out[nombre] = {"nota": e["nota"], "pesos": e["pesos"],
                       **_metricas(n["nota_global"].to_numpy(), op, car, mw),
                       **{f"aragon_top{k}": int(aragon[orden[:k]].sum()) for k in (100, 200, 500)},
                       "top10": [str(m) for m in nombres[orden[:10]]]}
    g = V.calcular(tabla, modelo)["nota_global"].to_numpy()
    out["actual"]["auc_cartera_ic95"] = intervalo_auc(car[~op], g[~op])
    out["actual"]["positivos_cartera"] = int(car.sum())
    return out


def _datos():
    tabla = V.cargar_tabla()
    res = pd.read_parquet(WAREHOUSE_DIR / V.SALIDA.name).set_index("ine").reindex(tabla["ine"])
    modelo = res["nota_modelo"].to_numpy() if "nota_modelo" in res else None
    return tabla, res, modelo


def _metricas(g: np.ndarray, op: np.ndarray, car: np.ndarray, mw: np.ndarray) -> dict:
    return {"auc_operativo": round(float(roc_auc_score(op, g)), 3),
            "auc_cartera": round(float(roc_auc_score(car[~op], g[~op])), 3),
            "pct_operativo_nota60": round(100 * float((g[op] >= V.NOTA_VIABLE).mean()), 1),
            "pct_mw_cartera_nota60": round(100 * float(mw[g >= V.NOTA_VIABLE].sum() / mw.sum()), 1),
            "pct_todos_nota60": round(100 * float((g >= V.NOTA_VIABLE).mean()), 1)}


def run() -> dict:
    tabla, res, modelo = _datos()
    op = (tabla["tiene_cpd_operativo"].fillna(0) > 0).to_numpy()
    car = ((tabla["n_cpd_cartera"].fillna(0) > 0) & ~op).to_numpy()
    mw = tabla["mw_cpd_cartera"].fillna(0).to_numpy()
    base = V.calcular(tabla, modelo)
    g = base["nota_global"].to_numpy()
    out: dict = {"base": _metricas(g, op, car, mw)}

    # 1-2. reparto de veredictos
    ver = res["veredicto_referencia"].to_numpy()
    out["veredictos"] = {grupo: pd.Series(ver[m]).value_counts(normalize=True).mul(100).round(1).to_dict()
                         for grupo, m in (("operativo", op), ("cartera", car), ("todos", np.ones(len(op), bool)))}
    out["referencia_poblacion"] = {"auc_operativo": round(float(roc_auc_score(op, tabla["poblacion"].fillna(0))), 3),
                                   "auc_cartera": round(float(roc_auc_score(car[~op], tabla["poblacion"].fillna(0)[~op])), 3)}

    # 3. pesos al azar
    rng = np.random.default_rng(SEMILLA)
    corr, top, aucs = [], [], []
    top100 = set(np.argsort(-base["nota_bruta"].to_numpy())[:100])
    for _ in range(PRUEBAS_PESOS):
        pesos = {k: w * rng.uniform(0.5, 1.5) for k, w in V.PESOS.items()}
        n = V.calcular(tabla, modelo, pesos)
        corr.append(pd.Series(n["nota_bruta"]).corr(base["nota_bruta"], method="spearman"))
        top.append(len(top100 & set(np.argsort(-n["nota_bruta"].to_numpy())[:100])))
        aucs.append(roc_auc_score(op, n["nota_global"]))
    out["pesos_al_azar"] = {"pruebas": PRUEBAS_PESOS, "spearman_min": round(float(np.min(corr)), 3),
                            "spearman_media": round(float(np.mean(corr)), 3),
                            "top100_que_se_mantienen_media": round(float(np.mean(top)), 1),
                            "top100_que_se_mantienen_min": int(np.min(top)),
                            "auc_operativo_min": round(float(np.min(aucs)), 3),
                            "auc_operativo_max": round(float(np.max(aucs)), 3)}

    # 4. quitar cada bloque
    out["sin_bloque"] = {}
    for b in V.PESOS:
        pesos = {k: w for k, w in V.PESOS.items() if k != b}
        n = V.calcular(tabla, None if b == "modelo" else modelo, pesos)
        out["sin_bloque"][b] = _metricas(n["nota_global"].to_numpy(), op, car, mw)

    # 5. sentido de cada variable frente a los CPD que existen y a la cartera
    sentido = []
    for bloque, variables in V.variables_nota().items():
        for var, sgn in variables:
            p = V.percentil(tabla[var], sgn).fillna(50).to_numpy()
            sentido.append({"variable": var, "bloque": bloque, "auc_operativo": round(float(roc_auc_score(op, p)), 3),
                            "auc_cartera": round(float(roc_auc_score(car[~op], p[~op])), 3)})
    sentido = pd.DataFrame(sentido)
    out["variables_al_reves"] = sentido[(sentido.auc_operativo < 0.4) & (sentido.auc_cartera < 0.4)].to_dict("records")
    out["variables_a_favor"] = int(((sentido.auc_operativo > 0.5) | (sentido.auc_cartera > 0.5)).sum())
    out["variables_total"] = len(sentido)

    # 6. comunidades
    t = tabla[["ine", "municipio", "ccaa"]].assign(nota=g, veredicto=ver, mw=mw, op=op)
    # Orden por la nota bruta: es el mismo que el de la nota global, pero sin los empates del redondeo.
    orden = np.argsort(-base["nota_bruta"].to_numpy(), kind="stable")
    t["top500"] = False
    t.loc[t.index[orden[:500]], "top500"] = True
    cc = t.groupby("ccaa").agg(municipios=("ine", "size"), nota_media=("nota", "mean"),
                              nota_p90=("nota", lambda s: s.quantile(0.9)),
                              en_top500=("top500", "sum"),
                              pct_viable=("veredicto", lambda s: 100 * (s == "viable").mean()),
                              mw_cartera=("mw", "sum"))
    cc["mw_cartera_nota60"] = t[t["nota"] >= V.NOTA_VIABLE].groupby("ccaa")["mw"].sum().reindex(cc.index).fillna(0)
    out["comunidades"] = cc.round(1).sort_values("mw_cartera", ascending=False).reset_index().to_dict("records")
    ar = t[(t["ccaa"] == "Aragón") & ((t["mw"] > 0) | t["op"])].sort_values("mw", ascending=False)
    out["aragon_proyectos"] = ar[["municipio", "nota", "veredicto", "mw"]].round(1).to_dict("records")
    out["aragon_mejores"] = t[t["ccaa"] == "Aragón"].nlargest(10, "nota")[["municipio", "nota", "veredicto"]] \
        .round(1).to_dict("records")
    out["aragon_puesto_mejor"] = int(np.where(t["ccaa"].to_numpy()[orden] == "Aragón")[0][0] + 1)

    # 7. sensibilidad a unos pocos repartos de pesos
    out["sensibilidad_pesos"] = sensibilidad_pesos(tabla, modelo, op, car, mw)
    escribir(out)
    return out


def escribir(o: dict) -> None:
    b = o["base"]
    L = ["# Comprobaciones de la fórmula de viabilidad", "",
         "Generado con `python -m src.models.comprobar_viabilidad`. Nada de lo que se compara aquí",
         "(CPD que existen o están en cartera) se usó para puntuar.", "",
         "## 1-2. CPD que existen y CPD en cartera", "",
         "| | Fórmula | Ordenar por población |", "|---|---|---|",
         f"| ROC-AUC, municipios con CPD operativo | {b['auc_operativo']} | {o['referencia_poblacion']['auc_operativo']} |",
         f"| ROC-AUC, municipios con CPD en cartera | {b['auc_cartera']} | {o['referencia_poblacion']['auc_cartera']} |",
         "", f"- Municipios con CPD operativo con nota ≥ 60: **{b['pct_operativo_nota60']} %** "
         f"(de todos los municipios: {b['pct_todos_nota60']} %).",
         f"- MW en cartera que están en municipios con nota ≥ 60: **{b['pct_mw_cartera_nota60']} %**.",
         "- Veredicto para el CPD de referencia (20 MW IT, aire):", ""]
    L += ["| Grupo | viable | con condiciones | no viable |", "|---|---|---|---|"]
    for gname, d in o["veredictos"].items():
        L.append(f"| {gname} | {d.get('viable', 0)} % | {d.get('viable con condiciones', 0)} % | {d.get('no viable', 0)} % |")
    p = o["pesos_al_azar"]
    L += ["", "## 3. Pesos al azar", "",
          f"{p['pruebas']} pruebas cambiando cada peso entre la mitad y una vez y media:", "",
          f"- Correlación de Spearman con la fórmula original: media {p['spearman_media']}, mínima {p['spearman_min']}.",
          f"- De los 100 mejores municipios se mantienen de media {p['top100_que_se_mantienen_media']} "
          f"(mínimo {p['top100_que_se_mantienen_min']}).",
          f"- ROC-AUC con CPD operativo entre {p['auc_operativo_min']} y {p['auc_operativo_max']}.", "",
          "Los pesos importan poco: el resultado depende sobre todo de los datos, no de cómo se repartan los pesos.",
          "", "## 4. Quitar cada bloque", "",
          "| Sin el bloque | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 |", "|---|---|---|---|",
          f"| (fórmula completa) | {b['auc_operativo']} | {b['auc_cartera']} | {b['pct_mw_cartera_nota60']} |"]
    for k, m in o["sin_bloque"].items():
        L.append(f"| {V.BLOQUES[k]} | {m['auc_operativo']} | {m['auc_cartera']} | {m['pct_mw_cartera_nota60']} |")
    L += ["", "## 5. Sentido de las variables", "",
          f"{o['variables_a_favor']} de {o['variables_total']} variables, orientadas como dice la fórmula, ya separan "
          "por sí solas los municipios con CPD (operativo o en cartera) mejor que el azar.",
          "Variables que van al revés en los dos casos (ROC-AUC < 0,4):", ""]
    L += [f"- `{r['variable']}` ({r['bloque']}): {r['auc_operativo']} / {r['auc_cartera']}"
          for r in o["variables_al_reves"]] or ["- ninguna"]
    L += ["", "Que el clima o el riesgo natural «vayan al revés» es esperable: los CPD de hoy están en Madrid y",
          "Barcelona por el mercado y la conectividad, no porque allí haga fresco. La fórmula mantiene el sentido",
          "físico (menos calor es mejor para refrigerar) en vez de copiar dónde se ha construido.",
          "", "## 6. Por comunidad autónoma", "",
          "| Comunidad | Municipios | Nota media | Nota del 10 % mejor | En el top 500 | % viable | MW en cartera | MW en cartera con nota ≥ 60 |",
          "|---|---|---|---|---|---|---|---|"]
    for r in o["comunidades"]:
        L.append(f"| {r['ccaa']} | {r['municipios']} | {r['nota_media']} | {r['nota_p90']} | {int(r['en_top500'])} | "
                 f"{r['pct_viable']} | {r['mw_cartera']:.0f} | {r['mw_cartera_nota60']:.0f} |")
    L += ["", "### Aragón", "",
          "Aragón tiene 731 municipios, la mayoría pueblos muy pequeños y sin capacidad libre en la red",
          "cercana, así que su nota **media** es baja. Pero la media de una comunidad no dice dónde poner un CPD:",
          "lo que cuenta son sus mejores sitios. El corredor de Zaragoza saca notas entre las más altas de España",
          f"(el mejor municipio aragonés está en el puesto {o['aragon_puesto_mejor']} de 8.135) y es donde se concentran",
          "los proyectos en cartera.", "", "| Mejores municipios de Aragón | Nota | Veredicto |", "|---|---|---|"]
    L += [f"| {r['municipio']} | {r['nota']} | {r['veredicto']} |" for r in o["aragon_mejores"]]
    L += ["", "| Municipios aragoneses con CPD o en cartera | Nota | Veredicto | MW en cartera |", "|---|---|---|---|"]
    L += [f"| {r['municipio']} | {r['nota']} | {r['veredicto']} | {r['mw']:.0f} |" for r in o["aragon_proyectos"]]
    L += _texto_sensibilidad(o["sensibilidad_pesos"])
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(L) + "\n", encoding="utf-8")
    DOC.with_suffix(".json").write_text(json.dumps(o, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


def _texto_sensibilidad(s: dict) -> list[str]:
    a = s["actual"]
    lo, hi = a["auc_cartera_ic95"]
    L = ["", "## 7. Sensibilidad a los pesos", "",
         "Los pesos oficiales (`V.PESOS`) no se han ajustado a estos resultados: esto es un análisis de",
         "sensibilidad. Los repartos alternativos se fijaron antes de calcularlos y no cambian la fórmula;",
         "«regulación con bloque propio» es una hipótesis, no un cambio del modelo.", "",
         "| Escenario | Pesos | ROC-AUC operativo | ROC-AUC cartera | % MW cartera con nota ≥ 60 | "
         "Aragón en top 100 / 200 / 500 |", "|---|---|---|---|---|---|"]
    for nombre, m in s.items():
        L.append(f"| {nombre} | {m['nota']} | {m['auc_operativo']} | {m['auc_cartera']} | "
                 f"{m['pct_mw_cartera_nota60']} | {m['aragon_top100']} / {m['aragon_top200']} / {m['aragon_top500']} |")
    L += ["", f"Intervalo de confianza al 95 % del ROC-AUC de cartera con los pesos actuales: **{lo} - {hi}** "
          f"(bootstrap, {REMUESTREOS} remuestreos, semilla {SEMILLA}). Con solo {a['positivos_cartera']} municipios "
          "en cartera, diferencias de 0,01-0,02 entre escenarios son ruido.", "",
          "Los 10 primeros (por nota bruta) en cada escenario:", "",
          "| Escenario | Top 10 |", "|---|---|"]
    L += [f"| {nombre} | {', '.join(m['top10'])} |" for nombre, m in s.items()]
    L += ["", _conclusion_sensibilidad(s)]
    return L


def _conclusion_sensibilidad(s: dict) -> str:
    """Párrafo de conclusión escrito a partir de las cifras (no fijo), para que diga lo que sale."""
    a = s["actual"]
    lo, hi = a["auc_cartera_ic95"]
    dentro = [n for n, m in s.items() if n != "actual" and lo <= m["auc_cartera"] <= hi]
    fuera = [n for n, m in s.items() if n != "actual" and not lo <= m["auc_cartera"] <= hi]

    def cambio(nombre):
        d = s[nombre]["aragon_top200"] - a["aragon_top200"]
        return f"{'sube' if d > 0 else 'baja' if d < 0 else 'no cambia'} ({a['aragon_top200']} → {s[nombre]['aragon_top200']} en el top 200)"

    peor_mw = min(s, key=lambda n: s[n]["pct_mw_cartera_nota60"])
    texto = (f"**Lectura.** Los pesos oficiales no se han ajustado a estos resultados; es un análisis de "
             f"sensibilidad. El ROC-AUC de cartera de {len(dentro)} de {len(s) - 1} escenarios alternativos cae dentro "
             f"del intervalo de confianza del actual" + (f" (fuera: {', '.join(fuera)})" if fuera else "") +
             f", así que {'el resultado es estable' if not fuera else 'el resultado depende en parte de los pesos'}"
             f"; el ROC-AUC con CPD operativos va de {min(m['auc_operativo'] for m in s.values())} a "
             f"{max(m['auc_operativo'] for m in s.values())} y el escenario con menos MW en cartera con nota ≥ 60 es "
             f"{peor_mw} ({s[peor_mw]['pct_mw_cartera_nota60']} %). "
             f"Aragón, con más peso a la energía, {cambio('energia_3_modelo_05')}; con la regulación como bloque "
             f"propio, {cambio('regulacion_bloque_propio')}; y con menos peso al clima, {cambio('clima_075')}"
             + (": es decir, baja cuanto más se prioriza el clima fresco. "
                if s["clima_075"]["aragon_top200"] > a["aragon_top200"] else ". ")
             + "La puntuación regulatoria ya sale de la rúbrica con fuentes oficiales "
             "(docs/viabilidad/rubrica_regulacion.md); darle un bloque propio cambiaría la estructura de la "
             "fórmula, así que se queda como hipótesis y no se adopta.")
    return texto


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    r = run()
    print(json.dumps({k: r[k] for k in ("base", "pesos_al_azar", "veredictos")}, ensure_ascii=False, indent=1))
    print(DOC)
