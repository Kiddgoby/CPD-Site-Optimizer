"""
Validación con varios cortes: comprueba si la elección de la prueba común se
mantiene cuando se valida en más de una ventana.

La prueba común (comparar.py) valida en un solo bloque: el 20 % que sigue al
60 % de entrenamiento. Con series cortas o con pocos municipios con CPD, un solo
bloque puede dar un ganador por suerte (por ejemplo, un modelo que acierta la
crisis de precios de 2022 y nada más). Aquí se repite la validación en varios
cortes, siempre dentro del 80 % que ya se usaba para validar: el 20 % de prueba
no se toca, así que la prueba sigue siendo una prueba.

- Series y población: 3 orígenes repartidos entre el 40 % y el 60 % de la serie.
  En cada uno se entrena con todo lo anterior y se predice el mismo número de
  pasos que la validación oficial, sin entrar en la prueba. El último origen es
  el de la prueba común. Se compara el RMSE medio de los 3 cortes.
- Viabilidad: los 4 grupos de provincias que no son prueba (split.py) se turnan
  como validación; se entrena con los otros 3. Se junta la puntuación de los 4
  turnos y se calcula una sola PR-AUC con los 64 municipios con CPD, en vez de
  con los 16 de la validación oficial.

La regla es la misma que en la prueba común: un modelo se queda si mejora a la
mejor referencia sin modelo al menos un 5 %.

    python -m src.models.robustez                         # todas las tareas
    python -m src.models.robustez --tarea demanda --movilidad data/gold/features_movilidad.parquet
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import warnings
from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from src.models import comparar as cmp

log = logging.getLogger("robustez")
SALIDA = cmp.SALIDA
CORTES = 3
DESDE = 0.40          # primer origen: con el 40 % de la serie


def origenes(n: int, cortes: int = CORTES) -> tuple[list[int], int]:
    """Orígenes (fin del entrenamiento) y horizonte; el último coincide con la prueba común."""
    tr, va, _ = cmp.particion_temporal(n)
    h = va.stop - va.start
    primero = int(round(DESDE * n))
    o = sorted({int(round(x)) for x in np.linspace(primero, tr.stop, cortes)})
    return [x for x in o if x + h <= va.stop], h


def _serie_o_panel(t, cands, tareas) -> tuple[dict, list[dict]]:
    datos = t.cargar()
    if t.tipo == "serie":
        s = datos.dropna()
        n = len(s)
        corte = lambda o: s.iloc[:o]                                    # noqa: E731
        real = lambda o, h: s.iloc[o:o + h]                             # noqa: E731
        etiqueta = lambda o: str(s.index[o - 1].date())                # noqa: E731
    else:
        H = datos.to_numpy(float)
        anios = list(datos.columns)
        n = H.shape[1]
        corte = lambda o: H[:, :o]                                      # noqa: E731
        real = lambda o, h: H[:, o:o + h]                               # noqa: E731
        etiqueta = lambda o: str(anios[o - 1])                         # noqa: E731
    o, h = origenes(n)
    info = {"cortes": [etiqueta(x) for x in o], "horizonte": h}
    filas = []
    for c in cands:
        fila = {"candidato": c.nombre, "autor": c.autor, "sin_modelo": c.sin_modelo}
        ini = time.perf_counter()
        try:
            rmse = []
            for x in o:
                p = cmp._llamar(c, t, tareas, corte(x), h)
                rmse.append(cmp.metricas_regresion(real(x, h), p)["rmse"])
            fila["por_corte"] = rmse
            fila["valor"] = float(np.mean(rmse))
        except Exception as e:  # noqa: BLE001
            fila["error"] = f"{type(e).__name__}: {e}"
        fila["segundos"] = round(time.perf_counter() - ini, 2)
        filas.append(fila)
    return info, filas


def _clasificacion(t, cands) -> tuple[dict, list[dict]]:
    from src.models import split
    datos = t.cargar()
    X, y, bloque = datos["X"], datos["y"].to_numpy(), datos["bloque"].to_numpy()
    df = split.cargar_modelo()
    skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=split.SEMILLA)
    fold = np.full(len(df), -1)
    for i, (_, idx) in enumerate(skf.split(df, df[split.ETIQUETA], groups=df[split.GRUPO])):
        fold[idx] = i
    if not ((fold == 0) == (bloque == "test")).all():
        raise ValueError("los grupos de provincias no coinciden con la partición de split.py")
    turnos = [k for k in range(1, 5)]
    info = {"turnos": len(turnos), "positivos": int(y[fold != 0].sum())}
    filas = []
    for c in cands:
        fila = {"candidato": c.nombre, "autor": c.autor, "sin_modelo": c.sin_modelo}
        ini = time.perf_counter()
        try:
            punt = np.full(len(y), np.nan)
            por_turno = []
            for k in turnos:
                ent, ev = (fold != 0) & (fold != k), fold == k
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    p = np.asarray(c.predecir(X[ent].copy(), pd.Series(y[ent]), X[ev].copy()), float).ravel()
                # cada turno se pasa a rangos (0-1) para poder juntar puntuaciones de modelos distintos
                punt[ev] = pd.Series(p).rank(pct=True).to_numpy()
                por_turno.append(float(average_precision_score(y[ev], p)))
            m = fold != 0
            fila["valor"] = float(average_precision_score(y[m], punt[m]))
            fila["roc_auc"] = float(roc_auc_score(y[m], punt[m]))
            fila["por_corte"] = por_turno
        except Exception as e:  # noqa: BLE001
            fila["error"] = f"{type(e).__name__}: {e}"
        fila["segundos"] = round(time.perf_counter() - ini, 2)
        filas.append(fila)
    return info, filas


def decidir(tipo: str, filas: list[dict]) -> dict:
    mayor = tipo == "clasificacion"
    ok = [f for f in filas if "valor" in f]
    clave = (lambda f: -f["valor"]) if mayor else (lambda f: f["valor"])
    for i, f in enumerate(sorted(ok, key=clave), 1):
        f["puesto"] = i
    refs = [f for f in ok if f["sin_modelo"]]
    mods = [f for f in ok if not f["sin_modelo"]]
    if not refs or not mods:
        return {"ganador": (min(refs or mods, key=clave)["candidato"] if ok else None), "es_modelo": not refs}
    ref = min(refs, key=clave)
    for f in mods:
        r, v = ref["valor"], f["valor"]
        f["mejora_pct"] = round(100 * ((v - r) / abs(r) if mayor else (r - v) / abs(r)), 2)
    mejor = min(mods, key=clave)
    gana = mejor["mejora_pct"] >= 100 * cmp.MEJORA_MINIMA
    return {"ganador": mejor["candidato"] if gana else ref["candidato"],
            "autor": mejor["autor"] if gana else "referencia", "es_modelo": gana,
            "referencia": ref["candidato"], "mejor_modelo": mejor["candidato"],
            "autor_mejor_modelo": mejor["autor"], "mejora_pct": mejor["mejora_pct"]}


def run(tareas_pedidas=None, movilidad: Path | None = None, guardar: bool = True) -> dict:
    cmp._CACHE.clear()
    tareas, candidatos, errores = cmp.descubrir()
    if movilidad is not None and "viabilidad" in tareas:
        tareas["viabilidad"] = replace(tareas["viabilidad"], cargar=partial(cmp.cargar_viabilidad, movilidad))
    res = []
    for nombre, t in tareas.items():
        if tareas_pedidas and nombre not in tareas_pedidas:
            continue
        cands = [c for c in candidatos if c.tarea == nombre]
        if not any(c.autor != "referencia" for c in cands):
            continue
        log.info("Robustez de %s: %d candidatos", nombre, len(cands))
        try:
            info, filas = (_clasificacion(t, cands) if t.tipo == "clasificacion"
                           else _serie_o_panel(t, cands, tareas))
        except Exception as e:  # noqa: BLE001
            errores.append({"tarea": nombre, "error": f"sin datos: {e!r}"})
            log.warning("No se puede evaluar %s: %s", nombre, e)
            continue
        res.append({"tarea": nombre, "tipo": t.tipo, "unidad": t.unidad, "info": info, "filas": filas,
                    "decision": decidir(t.tipo, filas)})
    salida = {"cortes": CORTES, "desde": DESDE, "mejora_minima": cmp.MEJORA_MINIMA, "tareas": res,
              "errores": errores}
    if movilidad is not None:
        salida["movilidad"] = movilidad.name
    if guardar:
        SALIDA.mkdir(parents=True, exist_ok=True)
        (SALIDA / "robustez.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2, default=str),
                                              encoding="utf-8")
        (SALIDA / "robustez.md").write_text(informe(res), encoding="utf-8")
        log.info("Robustez guardada en %s", SALIDA)
    return salida


def informe(res: list[dict]) -> str:
    f = cmp._f
    out = ["# Validación con varios cortes", "",
           "Generado por `python -m src.models.robustez`. Repite la validación de la prueba común en varios",
           "cortes dentro del 80 % de validación (la prueba no se toca). Series y población: RMSE medio de 3",
           "orígenes entre el 40 % y el 60 % de la serie; viabilidad: PR-AUC juntando los 4 grupos de",
           "provincias que no son prueba. Misma regla: un modelo se queda si mejora la mejor referencia un 5 %.",
           "", "| Tarea | Gana | De quién | Mejor modelo | Mejora del mejor modelo |", "|---|---|---|---|---|"]
    for r in res:
        d = r["decision"]
        out.append(f"| {r['tarea']} | {d.get('ganador')} | {d.get('autor', '')} | "
                   f"{d.get('mejor_modelo', '')} ({d.get('autor_mejor_modelo', '')}) | "
                   f"{f(d.get('mejora_pct'), 1)} % |")
    for r in res:
        cl = r["tipo"] == "clasificacion"
        met = "PR-AUC" if cl else "RMSE medio"
        cab = (f"Turnos: {r['info']['turnos']} ({r['info']['positivos']} municipios con CPD)." if cl else
               f"Cortes: {', '.join(r['info']['cortes'])}; horizonte {r['info']['horizonte']} pasos.")
        out += ["", f"## {r['tarea']}", "", cab, "",
                f"| # | Candidato | De quién | {met} | Mejora | Por corte |", "|---|---|---|---|---|---|"]
        for x in sorted(r["filas"], key=lambda x: x.get("puesto", 99)):
            if "error" in x:
                out.append(f"| – | {x['candidato']} | {x['autor']} | error: {x['error'][:80]} | | |")
                continue
            mej = "ref." if x["sin_modelo"] else f"{f(x.get('mejora_pct'), 1)} %"
            gana = "**" if x["candidato"] == r["decision"]["ganador"] and (
                x["autor"] == r["decision"].get("autor") or (x["sin_modelo"] and not r["decision"]["es_modelo"])) else ""
            out.append(f"| {x['puesto']} | {gana}{x['candidato']}{gana} | {x['autor']} | {f(x['valor'], 3)} | {mej} | "
                       f"{' · '.join(f(v, 3 if cl else 2) for v in x['por_corte'])} |")
    return "\n".join(out) + "\n"


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tarea", action="append")
    ap.add_argument("--movilidad", type=Path)
    a = ap.parse_args(argv)
    for r in run(a.tarea, a.movilidad)["tareas"]:
        d = r["decision"]
        print(f"{r['tarea']:<15} gana {d.get('ganador')} ({d.get('autor', '')}); mejor modelo "
              f"{d.get('mejor_modelo')} {d.get('mejora_pct')} %")


if __name__ == "__main__":
    main()
