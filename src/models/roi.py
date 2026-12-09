"""Retorno de la inversión de un CPD como horquilla: escenario pesimista y optimista.

Flujos de caja anuales en euros constantes (sin inflación):
    año 0      −inversión (construcción y suelo)
    años 1..N  renta + electricidad refacturada − coste operativo
con N = vida útil. Los ingresos son la potencia IT comercializada × precio de
mercado del kW IT al mes × 12; la ocupación comercial se aplica a la potencia.

- Pesimista: ingresos al mínimo (precio y ocupación bajos), coste operativo al
  máximo de su horquilla (que ya lleva el margen de seguridad), vida útil corta
  y tasa de descuento alta.
- Optimista: lo contrario.

Devuelve, para cada escenario, el flujo anual, el VAN con la tasa de descuento,
la TIR, el plazo de recuperación y el ROI = (suma de flujos netos − inversión) ÷ inversión.
No es una previsión de negocio: sirve para comparar municipios con las mismas reglas.
Detalle en docs/21_retorno_inversion.md.
"""
from __future__ import annotations

from src.models.supuestos import DESCUENTO_PCT, OCUPACION_PCT, PRECIO_KW_MES, VIDA_UTIL_ANIOS


def flujos(inversion: float, neto_anual: float, anios: int) -> list[float]:
    return [-inversion, *[neto_anual] * anios]


def van(caja: list[float], tasa_pct: float) -> float:
    return sum(valor / (1 + tasa_pct / 100) ** anio for anio, valor in enumerate(caja))


def tir(caja: list[float]) -> float | None:
    """Tasa (%) que hace el VAN cero, por bisección. None si no hay cambio de signo."""
    bajo, alto = -99.0, 1000.0
    if van(caja, bajo) * van(caja, alto) > 0:
        return None
    for _ in range(200):
        medio = (bajo + alto) / 2
        if van(caja, bajo) * van(caja, medio) <= 0:
            alto = medio
        else:
            bajo = medio
    return round((bajo + alto) / 2, 2)


def recuperacion(inversion: float, neto_anual: float, anios: int) -> float | None:
    """Años hasta recuperar la inversión; None si no se recupera dentro de la vida útil."""
    if neto_anual <= 0 or inversion / neto_anual > anios:
        return None
    return inversion / neto_anual


def ingresos(mw_it: float, precio: float, ocupacion_pct: float) -> float:
    return mw_it * 1000 * ocupacion_pct / 100 * precio * 12


def escenario(inversion: float, ingreso: float, refacturado: float, coste: float, anios: int,
              tasa_pct: float) -> dict:
    neto = ingreso + refacturado - coste
    caja = flujos(inversion, neto, anios)
    return {"ingresos": ingreso, "electricidad_refacturada": refacturado, "coste_operativo": coste,
            "flujo_anual": neto, "van": van(caja, tasa_pct), "tir": tir(caja),
            "recuperacion_anios": recuperacion(inversion, neto, anios),
            "roi_pct": 100 * (neto * anios - inversion) / inversion}


def retorno(capex_millones: float | None, coste: dict | None, mw_it: float, tipo: str,
            pue: float = 1.0, vida_util: float = 0) -> dict | None:
    """Escenarios pesimista y optimista; None si falta la inversión o el coste operativo.

    La renta por kW de mercado no incluye la energía: se refactura al cliente [C].
    Pesimista: solo la parte de los equipos IT (factura × 1/PUE); el operador paga
    la refrigeración y las pérdidas. Optimista: la factura entera.
    """
    if capex_millones is None or not coste or coste.get("total") is None:
        return None
    electricidad = coste["partidas"]["electricidad"]
    inversion = capex_millones * 1e6
    # Vida útil indicada por el usuario: la misma en los dos escenarios.
    vida = {"min": int(vida_util), "max": int(vida_util)} if vida_util else VIDA_UTIL_ANIOS
    precio, ocupacion = PRECIO_KW_MES[tipo], OCUPACION_PCT
    return {
        "vida_util": vida, "descuento_pct": DESCUENTO_PCT, "inversion": inversion,
        "precio_kw_mes": precio, "ocupacion_pct": ocupacion,
        "pesimista": escenario(inversion, ingresos(mw_it, precio["min"], ocupacion["min"]),
                               electricidad["max"] / pue, coste["total"]["max"],
                               vida["min"], DESCUENTO_PCT["max"]),
        "optimista": escenario(inversion, ingresos(mw_it, precio["max"], ocupacion["max"]),
                               electricidad["min"], coste["total"]["min"],
                               vida["max"], DESCUENTO_PCT["min"]),
    }
