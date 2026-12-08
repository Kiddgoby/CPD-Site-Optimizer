"""Impacto del CPD sobre los recursos del municipio y de su comunidad.

Compara lo que consumiría el CPD con lo que ya se consume en la zona:

- Electricidad: energía anual del CPD frente a la demanda eléctrica de la
  comunidad (REE, último año en Gold) y frente a una estimación del municipio
  (demanda de la comunidad × peso de su población en la comunidad).
- Agua: m³ al año del CPD frente al consumo doméstico estimado del municipio
  (población × litros por habitante y día de su comunidad, INE).

Son porcentajes orientativos para comparar municipios. Los umbrales de
NIVELES son una convención del proyecto, no una norma. Detalle en
docs/22_impacto_local.md.
"""
from __future__ import annotations

from src.models.supuestos import AGUA_L_HAB_DIA

# % del consumo local -> nivel (convención propia, ver la documentación)
NIVELES = [(1, "bajo"), (10, "moderado"), (50, "alto")]


def nivel(pct: float | None) -> str | None:
    if pct is None:
        return None
    for limite, nombre in NIVELES:
        if pct < limite:
            return nombre
    return "muy alto"


def _pct(parte: float, total: float | None) -> float | None:
    return 100 * parte / total if total else None


def impacto(simulacion: dict, poblacion: float | None, ccaa: str, contexto_ccaa: dict) -> dict:
    """contexto_ccaa: {"demanda_gwh", "anio", "poblacion"} de la comunidad del municipio."""
    demanda_ccaa_mwh = (contexto_ccaa.get("demanda_gwh") or 0) * 1000 or None
    poblacion_ccaa = contexto_ccaa.get("poblacion")
    demanda_mun_mwh = (demanda_ccaa_mwh * poblacion / poblacion_ccaa
                       if demanda_ccaa_mwh and poblacion and poblacion_ccaa else None)
    litros = AGUA_L_HAB_DIA.get(ccaa, AGUA_L_HAB_DIA["España"])
    agua_mun_m3 = poblacion * litros["valor"] * 365 / 1000 if poblacion else None

    pct_ccaa = _pct(simulacion["energia_mwh"], demanda_ccaa_mwh)
    pct_mun = _pct(simulacion["energia_mwh"], demanda_mun_mwh)
    pct_agua = _pct(simulacion["agua_m3"], agua_mun_m3)
    return {
        "electricidad": {"demanda_ccaa_mwh": demanda_ccaa_mwh, "anio": contexto_ccaa.get("anio"),
                         "pct_ccaa": pct_ccaa, "demanda_municipio_mwh": demanda_mun_mwh,
                         "pct_municipio": pct_mun, "nivel": nivel(pct_mun)},
        "agua": {"consumo_municipio_m3": agua_mun_m3, "litros_hab_dia": litros["valor"],
                 "fuente_litros": litros["fuente"], "pct_municipio": pct_agua, "nivel": nivel(pct_agua)},
    }
