"""
Qué método usa el proyecto en cada tarea, a partir de las dos validaciones.

Lee docs/comparacion/resultados.json (validación oficial y prueba) y
docs/comparacion/robustez.json (validación con varios cortes) y decide:

- Se usa el **mejor modelo** si, en la media de los cortes (que incluye la
  ventana oficial), no es peor que la mejor referencia sin modelo. Si predice
  igual, preferimos el modelo: sigue la tendencia y se puede reentrenar.
- Si además mejora un 5 % en las dos validaciones, se marca como «gana claro».
- Si todos los modelos son peores (o no se pueden entrenar), se usa la mejor
  referencia sin modelo de los cortes.

Escribe docs/comparacion/elegidos.json, que es lo que lee
src/previsiones/finales.py para generar las previsiones de la aplicación.

    python -m src.models.eleccion
"""
from __future__ import annotations

import json
from pathlib import Path

from src.models import comparar as cmp

ELEGIDOS = cmp.SALIDA / "elegidos.json"


def _clave(f: dict) -> tuple[str, str]:
    return f["candidato"], f["autor"]


def decidir(oficial: dict, cortes: dict, mejora_minima: float = cmp.MEJORA_MINIMA) -> dict:
    """oficial y cortes: la entrada de una tarea en resultados.json y en robustez.json."""
    ofi = {_clave(f): f for f in oficial["filas"]}
    ok = [f for f in cortes["filas"] if "valor" in f]
    mayor = cortes["tipo"] == "clasificacion"
    orden = sorted(ok, key=lambda f: -f["valor"] if mayor else f["valor"])
    refs = [f for f in orden if f["sin_modelo"]]
    mods = [f for f in orden if not f["sin_modelo"]]
    ref = refs[0] if refs else None
    salida = {"tarea": oficial["tarea"], "tipo": oficial["tipo"], "referencia": ref and ref["candidato"]}
    if mods and (ref is None or mods[0].get("mejora_pct", 0) >= 0):
        m = mods[0]
        mej_ofi = ofi.get(_clave(m), {}).get("mejora_pct")
        claro = (m.get("mejora_pct") or 0) >= 100 * mejora_minima and (mej_ofi or 0) >= 100 * mejora_minima
        salida.update(metodo=m["candidato"], autor=m["autor"], es_modelo=True,
                      mejora_cortes_pct=m.get("mejora_pct"), mejora_oficial_pct=mej_ofi,
                      veredicto="gana claro" if claro else "empate: se usa el modelo")
    else:
        fallan = [f["candidato"] for f in cortes["filas"] if "error" in f and not f["sin_modelo"]]
        salida.update(metodo=ref["candidato"], autor=ref["autor"], es_modelo=False,
                      mejor_modelo=mods[0]["candidato"] if mods else None,
                      mejora_cortes_pct=mods[0].get("mejora_pct") if mods else None,
                      veredicto="los modelos son peores" if mods else
                      ("el modelo no se puede entrenar con estos datos" if fallan else "no hay modelos"))
    return salida


def run(directorio: Path = cmp.SALIDA, guardar: bool = True) -> list[dict]:
    oficial = json.loads((directorio / "resultados.json").read_text(encoding="utf-8"))
    cortes = {t["tarea"]: t for t in json.loads((directorio / "robustez.json").read_text(encoding="utf-8"))["tareas"]}
    res = [decidir(t, cortes[t["tarea"]]) for t in oficial["tareas"] if t["tarea"] in cortes]
    if guardar:
        (directorio / ELEGIDOS.name).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


if __name__ == "__main__":
    for r in run():
        print(f"{r['tarea']:<15} {r['metodo']:<26} {r['autor']:<11} {r['veredicto']}")
