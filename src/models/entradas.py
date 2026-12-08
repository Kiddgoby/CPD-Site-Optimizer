"""Entradas avanzadas del simulador y cómo cambian el resultado.

- Nivel Tier (Uptime Institute): multiplica la inversión de construcción por MW
  y da la disponibilidad de referencia. No cambia el PUE ni la plantilla (sin fuente).
- Racks y servidores: si se indican, la potencia IT sale de ellos
  (racks × kW por rack; si no, servidores × W por servidor) en lugar del valor
  del formulario.
- Generación propia: kWp fotovoltaicos × producción de la ciudad PVGIS más
  cercana, y MW eólicos × factor de capacidad × 8.760 h. Esa energía deja de
  comprarse a la red: baja la factura eléctrica y las emisiones. Su inversión
  no se suma (sin fuente propia en el proyecto).
- Latencia máxima: ida y vuelta al punto neutro de intercambio (IX) más
  cercano = 2 × distancia × factor de ruta ÷ 200 km/ms. Se excluye el municipio
  si hasta la estimación optimista supera el máximo; si solo la pesimista lo
  supera, se avisa.

Detalle en docs/23_entradas_simulador.md.
"""
from __future__ import annotations

from math import cos, radians

from src.models.supuestos import (EOLICA_FACTOR_CAPACIDAD, FACTOR_RUTA, FIBRA_KM_POR_MS, SOLAR_FUENTE,
                                  SOLAR_KWH_KWP, TIER)


def potencia_it(mw: float, racks: float = 0, kw_por_rack: float = 0,
                servidores: float = 0, w_por_servidor: float = 0) -> dict:
    """MW IT a usar y de dónde salen: racks, después servidores, después el formulario."""
    if racks and kw_por_rack:
        return {"mw": racks * kw_por_rack / 1000, "origen": "racks"}
    if servidores and w_por_servidor:
        return {"mw": servidores * w_por_servidor / 1e6, "origen": "servidores"}
    return {"mw": mw, "origen": "formulario"}


def produccion_solar(lat: float | None, lon: float | None) -> dict:
    """kWh/kWp·año de la ciudad PVGIS más cercana (o la media si no hay coordenadas)."""
    if lat is None or lon is None:
        media = sum(c["valor"] for c in SOLAR_KWH_KWP.values()) / len(SOLAR_KWH_KWP)
        return {"valor": media, "ciudad": None, "fuente": SOLAR_FUENTE}

    def distancia(c):  # aproximación plana, suficiente para elegir la más cercana
        return ((c["lat"] - lat) ** 2 + ((c["lon"] - lon) * cos(radians(lat))) ** 2)

    ciudad, dato = min(SOLAR_KWH_KWP.items(), key=lambda par: distancia(par[1]))
    return {"valor": dato["valor"], "ciudad": ciudad, "fuente": SOLAR_FUENTE}


def autoconsumo(solar_kwp: float, eolica_mw: float, lat: float | None, lon: float | None) -> dict:
    """MWh al año de generación propia, con horquilla por el factor eólico."""
    solar = produccion_solar(lat, lon)
    fv = solar_kwp * solar["valor"] / 1000
    eolica = {k: eolica_mw * EOLICA_FACTOR_CAPACIDAD[k] * 8760 for k in ("min", "max")}
    return {"solar_mwh": fv, "eolica_mwh": eolica, "min": fv + eolica["min"], "max": fv + eolica["max"],
            "solar": solar}


def latencia(dist_ix_km: float | None, maximo_ms: float = 0) -> dict | None:
    """Ida y vuelta estimada en ms y si cumple el máximo pedido (0 = sin límite)."""
    if dist_ix_km is None:
        return None
    rango = {k: 2 * dist_ix_km * FACTOR_RUTA[k] / FIBRA_KM_POR_MS for k in ("min", "max")}
    if not maximo_ms:
        estado = None
    elif rango["min"] > maximo_ms:
        estado = "excluye"
    elif rango["max"] > maximo_ms:
        estado = "aviso"
    else:
        estado = "cumple"
    return {**rango, "maximo": maximo_ms or None, "estado": estado}


def tier(nivel: int) -> dict:
    return TIER[nivel]
