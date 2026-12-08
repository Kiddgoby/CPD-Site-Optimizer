"""Coste operativo anual de un CPD como horquilla (mínimo y máximo), nunca una cifra exacta.

Suma cuatro partidas: electricidad, agua, personal y mantenimiento. Cada una sale
de un cálculo directo con supuestos publicados (src/models/supuestos.py, con su fuente):

- Electricidad = energía anual × (precio de mercado + peajes y cargos de una
  empresa). El precio va del año más barato al más caro entre la previsión de
  12 meses y los tres últimos años de REE.
- Agua = m³ al año × precio del agua de la comunidad (rango).
- Personal = plantilla (personas por MW IT, con un mínimo por turno) × coste
  anual por persona con cotizaciones, ajustado por el nivel salarial de la comunidad.
- Mantenimiento = % anual de la inversión en construcción (sin el suelo).

Al máximo de cada partida se le suma MARGEN_MAXIMO para cubrir lo que no recogen
los supuestos: preferimos que el coste real quede por debajo del máximo que dar
una cifra que el cliente supere. Detalle en docs/20_coste_operativo.md.
"""
from __future__ import annotations

from math import ceil

from src.models.supuestos import (AGUA_EUR_M3, DIFERENCIAL_EMPRESA_EUR_MWH, MANTENIMIENTO_PCT_CAPEX, MARGEN_MAXIMO, PERSONAL, SALARIO_EUR,
                                  SALARIO_INDICE_CCAA, TRANSITO_EUR_MBPS_MES)


def horquilla(minimo: float | None, maximo: float | None, margen: float = MARGEN_MAXIMO) -> dict | None:
    """{"min", "max"} con el margen de seguridad sumado al máximo."""
    if minimo is None or maximo is None:
        return None
    bajo, alto = sorted((minimo, maximo))
    return {"min": bajo, "max": alto * (1 + margen)}


def _sumar(partes: list[dict | None]) -> dict | None:
    if any(parte is None for parte in partes):
        return None
    return {"min": sum(p["min"] for p in partes), "max": sum(p["max"] for p in partes)}


def electricidad(energia_mwh: float, precio: dict | None, historico: dict | None = None,
                 margen: float = MARGEN_MAXIMO) -> dict | None:
    """Energía × precio anual más bajo y más alto que se consideran creíbles.

    Candidatos: el precio que usa el simulador (previsión de 12 meses o histórico) y
    el precio medio de cada uno de los tres últimos años de REE. A los dos extremos se
    les suma lo que paga una empresa por encima del mercado (peajes y cargos).
    La banda p10-p90 mensual de la previsión no se usa aquí: sumada mes a mes da
    extremos que no ocurren a la vez en un año entero y la horquilla no serviría.
    """
    if not precio or precio.get("valor") is None:
        return None
    candidatos = [precio["valor"], *((historico or {}).get("anuales") or [])]
    bajo, alto = min(candidatos) + DIFERENCIAL_EMPRESA_EUR_MWH, max(candidatos) + DIFERENCIAL_EMPRESA_EUR_MWH
    return horquilla(energia_mwh * bajo, energia_mwh * alto, margen)


def agua(agua_m3: float, ccaa: str, margen: float = MARGEN_MAXIMO) -> dict | None:
    precio = AGUA_EUR_M3.get(ccaa, AGUA_EUR_M3["España"])
    return horquilla(agua_m3 * precio["min"], agua_m3 * precio["max"], margen)


def plantilla(mw_it: float, tipo: str, personas: float = 0) -> dict:
    """Personas necesarias: ratio por MW IT, nunca por debajo del mínimo para cubrir 24×7.
    Si el usuario indica la plantilla, se usa esa."""
    if personas:
        return {"min": int(personas), "max": int(personas), "indicada": True}
    regla = PERSONAL[tipo]
    return {"min": max(regla["minimo"], ceil(mw_it * regla["por_mw"]["min"])),
            "max": max(regla["minimo"], ceil(mw_it * regla["por_mw"]["max"]))}


def personal(mw_it: float, tipo: str, ccaa: str = "", margen: float = MARGEN_MAXIMO, indicada: float = 0) -> dict:
    """Plantilla × coste por persona, ajustado por el nivel salarial de la comunidad."""
    personas = plantilla(mw_it, tipo, indicada)
    indice = SALARIO_INDICE_CCAA.get(ccaa, 1.0)
    return horquilla(personas["min"] * SALARIO_EUR["min"] * indice,
                     personas["max"] * SALARIO_EUR["max"] * indice, margen)


def mantenimiento(capex_millones: float | None, margen: float = MARGEN_MAXIMO) -> dict | None:
    if capex_millones is None:
        return None
    capex = capex_millones * 1e6
    return horquilla(capex * MANTENIMIENTO_PCT_CAPEX["min"] / 100, capex * MANTENIMIENTO_PCT_CAPEX["max"] / 100, margen)


def conectividad(trafico_medio_gbps: float, margen: float = MARGEN_MAXIMO) -> dict | None:
    """Tránsito IP: tráfico medio contratado × precio por Mbps al mes × 12. None si no se indica tráfico."""
    if not trafico_medio_gbps:
        return None
    mbps = trafico_medio_gbps * 1000
    return horquilla(mbps * TRANSITO_EUR_MBPS_MES["min"] * 12, mbps * TRANSITO_EUR_MBPS_MES["max"] * 12, margen)


def coste_operativo(simulacion: dict, mw_it: float, tipo: str, ccaa: str, historico: dict | None = None,
                    margen: float = MARGEN_MAXIMO, personas: float = 0, trafico_medio_gbps: float = 0) -> dict:
    """Partidas y total en €/año. El total es None si falta alguna partida."""
    partidas = {
        # Se paga la energía comprada a la red; la generación propia ya está descontada.
        "electricidad": electricidad(simulacion.get("energia_red_mwh", simulacion["energia_mwh"]),
                                     simulacion["precio"], historico, margen),
        "agua": agua(simulacion["agua_m3"], ccaa, margen),
        "personal": personal(mw_it, tipo, ccaa, margen, personas),
        # Solo la obra: el suelo no se mantiene.
        "mantenimiento": mantenimiento(mw_it * simulacion["capex_por_mw"], margen),
    }
    transito = conectividad(trafico_medio_gbps, margen)
    if transito:
        partidas["conectividad"] = transito
    return {"partidas": partidas, "total": _sumar(list(partidas.values())),
            "plantilla": plantilla(mw_it, tipo, personas), "margen": margen}
