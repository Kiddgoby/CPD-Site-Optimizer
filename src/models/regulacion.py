"""Riesgo regulatorio: contexto autonómico y avisos del RD 1032/2026.

El criterio «regulación» del índice experto usa cuatro indicadores (ver
escenarios.REGLAS): espacios protegidos a 10 km, nudo cercano en concurso de
capacidad, vía rápida autonómica y restricción de agua por sequía. Aquí están
las funciones que no son puntuación: el contexto de la comunidad y los avisos
que el RD aplicaría al proyecto simulado. Detalle en docs/24_riesgo_regulatorio.md.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

from config.settings import DATA_DIR
from src.models.supuestos import RD_CPD, SEQUIA_CCAA

REGULACION_CSV = DATA_DIR / "reference" / "regulacion_ccaa.csv"
RUBRICA = ("criterio_a_instrumento_aplicado", "criterio_b_incentivo_fiscal", "criterio_c_plazo_6_meses",
           "criterio_d_restriccion_agua", "criterio_e_norma_propia")


def puntuacion_rubrica(fila: dict) -> int:
    """Puntuación 1-5 de docs/viabilidad/rubrica_regulacion.md: 3 + A + B + C + E − D."""
    a, b, c, d, e = (int(fila[k]) for k in RUBRICA)
    return max(1, min(5, 3 + a + b + c + e - d))


@lru_cache(maxsize=None)
def via_rapida_ccaa(ruta: Path = REGULACION_CSV) -> dict[str, dict]:
    """Comunidades con vía rápida: las que cumplen el criterio A de la rúbrica (un instrumento
    autonómico de aceleración ya aplicado a un CPD, con fuente oficial). Sale del mismo CSV que la
    puntuación regulatoria, así que el simulador y la fórmula no pueden contradecirse."""
    with open(ruta, encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    return {f["ccaa"]: {"instrumento": f["ley_agilizacion_proyectos"],
                        "fuente": f["fuente_url"].split(" ; ")[0]}
            for f in filas if int(f["criterio_a_instrumento_aplicado"]) == 1}


def indicadores_ccaa(ccaa: str) -> dict:
    """Indicadores 0/1 de la comunidad para el criterio de regulación."""
    return {"via_rapida": ccaa in via_rapida_ccaa(), "restriccion_sequia": ccaa in SEQUIA_CCAA}


def contexto(ccaa: str) -> dict:
    return {"via_rapida": via_rapida_ccaa().get(ccaa), "sequia": SEQUIA_CCAA.get(ccaa)}


def _n(valor: float) -> str:
    return f"{valor:g}".replace(".", ",")


def avisos(potencia_it_mw: float, potencia_total_mw: float, pue: float, wue: float,
           renovable_pct: float) -> list[str]:
    """Obligaciones del RD 1032/2026 que alcanzarían al proyecto. No excluyen municipios."""
    rd = RD_CPD["norma"]
    salida = []
    if potencia_total_mw * 1000 > RD_CPD["informe_kw"]:
        salida.append(f"{rd}: por encima de {RD_CPD['informe_kw']} kW hay que informar al MITECO de la eficiencia.")
    if potencia_total_mw * 1000 > RD_CPD["codigo_conducta_kw"]:
        salida.append(f"{rd}: por encima de 1 MW hay que declarar si se sigue el Código de Conducta europeo.")
    if potencia_it_mw > RD_CPD["requisitos_mw"] or potencia_total_mw > RD_CPD["requisitos_mw"]:
        salida.append(f"{rd}: por encima de {RD_CPD['requisitos_mw']} MW aplican requisitos de acceso a la red.")
        if pue > RD_CPD["pue_max"]:
            salida.append(f"{rd}: el PUE {_n(pue)} supera el máximo transitorio de {_n(RD_CPD['pue_max'])}.")
        if wue > RD_CPD["wue_max"]:
            salida.append(f"{rd}: el WUE {_n(wue)} L/kWh supera el máximo transitorio de {_n(RD_CPD['wue_max'])}.")
        if renovable_pct < RD_CPD["renovable_min_pct"]:
            salida.append(f"{rd}: se exige un {RD_CPD['renovable_min_pct']} % de consumo renovable con "
                          f"casación horaria; el proyecto pide un {_n(renovable_pct)} %.")
    return salida
