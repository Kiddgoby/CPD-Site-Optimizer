"""Índice experto y simulación de un proyecto CPD sobre los resultados Gold."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache, partial
import json
from math import isfinite

import pandas as pd

from src.models.costes import coste_operativo
from src.models import entradas
from src.models.supuestos import TIER
from src.models.impacto_local import impacto
from src.models.regulacion import avisos, contexto
from src.models.roi import retorno
from src.models.viabilidad import evaluar_proyecto

# Dirección de cada indicador: True cuando un valor mayor es más favorable.
REGLAS = {
    "energia": {"mw_libres_max_50km": True, "pct_generacion_sin_emisiones": True},
    "agua": {"bws_score": False, "dist_embalse_km": False},
    "clima": {"dias_tmax_mayor_30_anual": False},
    "conectividad": {"pct_ftth": True, "dist_ix_km": False},
    "riesgo": {"pct_inundable_t100": False, "pga475_g": False},
    "coste": {"valor_tasado_eur_m2": False},
    "regulacion": {"n_espacios_protegidos_10km": False, "nudo_cercano_en_concurso": False,
                   "via_rapida": True, "restriccion_sequia": False},
}
WUE = {"aire": 0.2, "agua": 1.8, "liquida": 0.1}  # L/kWh TI, supuestos de la beta
CAPEX_MW = {"edge": 12, "empresa": 10, "colocation": 8.5, "hiperescala": 7}  # M€/MW TI
SUPERFICIE_MW = 1500  # m²/MW TI, supuesto de la beta


@dataclass(frozen=True)
class Proyecto:
    mw: float = 20
    pue: float = 1.3
    carga: float = 75
    refrigeracion: str = "aire"
    prioridad: str = "equilibrado"
    ambito: str = ""
    renovable: float = 0
    tipo: str = "empresa"
    presupuesto: float = 350
    # Entradas avanzadas (docs/23_entradas_simulador.md); por defecto no cambian nada.
    tier: int = 3
    racks: float = 0
    kw_por_rack: float = 7.5
    servidores: float = 0
    w_por_servidor: float = 300
    solar_kwp: float = 0
    eolica_mw: float = 0
    latencia_max_ms: float = 0

    def __post_init__(self):
        dominios = ((self.mw, 0.1, 2000), (self.pue, 1, 5), (self.carga, 0, 100),
                    (self.renovable, 0, 100), (self.presupuesto, 0, 1_000_000),
                    (self.racks, 0, 1_000_000), (self.kw_por_rack, 0, 200),
                    (self.servidores, 0, 10_000_000), (self.w_por_servidor, 0, 20_000),
                    (self.solar_kwp, 0, 5_000_000), (self.eolica_mw, 0, 5_000),
                    (self.latencia_max_ms, 0, 1_000))
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
               not isfinite(v) or not minimo <= v <= maximo for v, minimo, maximo in dominios):
            raise ValueError("Revisa la potencia, PUE, carga, presupuesto y porcentaje sin emisiones.")
        if isinstance(self.tier, bool) or self.tier not in TIER:
            raise ValueError("El nivel Tier debe ser 1, 2, 3 o 4.")
        if not 0.1 <= self.mw_it <= 2000:
            raise ValueError("La potencia IT de los racks o servidores debe estar entre 0,1 y 2.000 MW.")
        if (self.refrigeracion not in WUE or self.tipo not in CAPEX_MW or
                self.prioridad not in ("equilibrado", *REGLAS) or not isinstance(self.ambito, str)):
            raise ValueError("Revisa el tipo de proyecto, la refrigeración, la prioridad y el ámbito.")

    @property
    def potencia(self) -> dict:
        return entradas.potencia_it(self.mw, self.racks, self.kw_por_rack, self.servidores, self.w_por_servidor)

    @property
    def mw_it(self) -> float:
        return self.potencia["mw"]

    @property
    def potencia_total(self):
        return self.mw_it * self.pue


def puntuar(datos: dict) -> pd.DataFrame:
    """Calcula los percentiles nacionales 0–100 de cada criterio."""
    filas = {fila["ine"]: fila["razones"] for fila in datos["municipios"]}
    puntuaciones = {}
    for criterio, indicadores in REGLAS.items():
        # Un JSON publicado antes de añadir un criterio no lo trae: queda sin dato.
        tabla = pd.DataFrame.from_dict({ine: r.get(criterio) or {} for ine, r in filas.items()}, orient="index")
        tabla = tabla.reindex(columns=indicadores).astype(float)
        columnas = []
        for campo, ascendente in indicadores.items():
            serie = tabla[campo]
            n = serie.count()
            if n < 2:
                columnas.append(serie.where(serie.isna(), 50))
            else:
                columnas.append(100 * (serie.rank(ascending=ascendente) - 1) / (n - 1))
        puntuaciones[criterio] = pd.concat(columnas, axis=1).mean(axis=1, skipna=False)
    return pd.DataFrame(puntuaciones)


@lru_cache(maxsize=1)
def cargar_resultados(ruta, modificacion):
    """Reutiliza la normalización mientras no cambie el fichero publicado."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if datos.get("version") != 1:
        raise ValueError("Versión de resultados incompatible")
    return datos, puntuar(datos)


def _prevision_anual(datos: dict, clave: str, ambito: str, unidad: str):
    prevision = datos.get("previsiones", {}).get(clave, {}).get(ambito, {})
    if prevision.get("ambito") != ambito or prevision.get("unidad") != unidad:
        return None
    serie = sorted(prevision.get("serie", []), key=lambda fila: fila["mes"])[:12]
    meses = [pd.Period(fila["mes"], freq="M") for fila in serie]
    if len(meses) != 12 or any(b != a + 1 for a, b in zip(meses, meses[1:])):
        return None
    valores = [fila["valor"] for fila in serie]
    if any(v is None or not isfinite(v) for v in valores):
        return None
    horas = [mes.days_in_month * 24 for mes in meses]

    def media(clave):
        datos = [fila.get(clave) for fila in serie]
        if any(v is None or not isfinite(v) for v in datos):
            return None
        return sum(v * h for v, h in zip(datos, horas)) / sum(horas)

    return {"valor": media("valor"), "p10": media("p10"), "p90": media("p90"),
            "origen": f"Previsión · {prevision['origen']}", "periodo": f"{meses[0]} a {meses[-1]}",
            "ambito": ambito}


def inversion(mw: float, tipo: str, tier: int, suelo_eur_m2: float | None) -> float | None:
    """Inversión inicial en M€: obra según tipo y Tier más el suelo comprado (docs/21_retorno_inversion.md)."""
    if suelo_eur_m2 is None:
        return None
    return mw * (CAPEX_MW[tipo] * entradas.tier(tier)["capex"] + SUPERFICIE_MW * suelo_eur_m2 / 1e6)


# El CPD más pequeño que se puede simular: 1 MW (mínimo del formulario) y Tier I (sin equipos de reserva).
MW_MINIMO = 1


def presupuesto_minimo(datos: dict, mw: float, tipo: str, tier: int, ambito: str = "") -> dict | None:
    """Lo mínimo que cuesta construir ese CPD: la inversión en el municipio con el suelo más barato."""
    candidatos = [(fila["razones"]["coste"]["valor_tasado_eur_m2"], fila) for fila in datos["municipios"]
                  if (not ambito or fila["ccaa"] == ambito)
                  and fila["razones"]["coste"].get("valor_tasado_eur_m2") is not None]
    if not candidatos:
        return None
    suelo, fila = min(candidatos, key=lambda par: (par[0], par[1]["ine"]))
    return {"millones": round(inversion(mw, tipo, tier, suelo), 2), "mw": mw, "tipo": tipo, "tier": tier,
            "ine": fila["ine"], "municipio": fila.get("municipio"), "ccaa": fila.get("ccaa"),
            "suelo_eur_m2": round(suelo, 2)}


def cpd_mas_barato(datos: dict) -> dict | None:
    """Lo mínimo que cuesta cualquier CPD del simulador: 1 MW, Tier I, el tipo y el suelo más baratos."""
    opciones = [presupuesto_minimo(datos, MW_MINIMO, tipo, 1) for tipo in CAPEX_MW]
    opciones = [o for o in opciones if o is not None]
    return min(opciones, key=lambda o: o["millones"]) if opciones else None


def simular(fila: dict, proyecto: Proyecto, precio: dict | None, factor: dict | None,
            historico: dict | None = None, comunidad: dict | None = None) -> dict:
    """Estima consumos, coste y emisiones con supuestos y factores trazables."""
    energia = fila["razones"]["energia"]
    if factor is None and energia["co2_kg_mwh"] is not None:
        factor = {"valor": energia["co2_kg_mwh"], "origen": f"Gold · estimación REE · {fila['ccaa']}",
                  "periodo": None}
    mw = proyecto.mw_it
    energia_ti = mw * proyecto.carga / 100 * 8760
    energia_total = energia_ti * proyecto.pue
    propia = entradas.autoconsumo(proyecto.solar_kwp, proyecto.eolica_mw, fila.get("lat"), fila.get("lon"))
    # Lo que se compra a la red, con la generación propia más baja de la horquilla.
    energia_red = max(0.0, energia_total - propia["min"])
    nivel = entradas.tier(proyecto.tier)
    capex_mw = CAPEX_MW[proyecto.tipo] * nivel["capex"]
    suelo = fila["razones"]["coste"]["valor_tasado_eur_m2"]
    capex = inversion(mw, proyecto.tipo, proyecto.tier, suelo)
    capacidad = energia["mw_libres_max_50km"]
    resultado = {
        "potencia_mw": proyecto.potencia_total, "potencia_it": proyecto.potencia, "energia_mwh": energia_total,
        "autoconsumo": propia, "energia_red_mwh": energia_red,
        "agua_m3": energia_ti * WUE[proyecto.refrigeracion], "wue": WUE[proyecto.refrigeracion],
        "coste_eur": energia_red * precio["valor"] if precio else None, "precio": precio,
        "co2_t": energia_red * factor["valor"] / 1000 if factor else None, "factor": factor,
        "tier": {"nivel": proyecto.tier, **nivel},
        "latencia": entradas.latencia(fila["razones"]["conectividad"].get("dist_ix_km"), proyecto.latencia_max_ms),
        "margen_mw": capacidad - proyecto.potencia_total if capacidad is not None else None,
        "capex_millones": capex, "presupuesto_millones": proyecto.presupuesto,
        "capex_por_mw": capex_mw, "superficie_por_mw": SUPERFICIE_MW,
    }
    resultado["coste_operativo"] = coste_operativo(resultado, mw, proyecto.tipo, fila["ccaa"],
                                                   (historico or {}).get("precio_electricidad"))
    resultado["retorno"] = retorno(capex, resultado["coste_operativo"], mw, proyecto.tipo,
                                    proyecto.pue)
    resultado["avisos_regulatorios"] = avisos(mw, proyecto.potencia_total, proyecto.pue,
                                              WUE[proyecto.refrigeracion], proyecto.renovable)
    resultado["regulacion_ccaa"] = contexto(fila["ccaa"])
    resultado["impacto_local"] = impacto(resultado, fila["razones"].get("contexto", {}).get("poblacion"),
                                         fila["ccaa"], comunidad or {})
    return resultado


def evaluar(datos: dict, proyecto: Proyecto, puntuaciones: pd.DataFrame) -> dict:
    """Filtra por ámbito y capacidad histórica; ordena por contribuciones trazables."""
    pesos = dict.fromkeys(REGLAS, 1)
    if proyecto.prioridad in pesos:
        pesos[proyecto.prioridad] = 2
    pesos = {clave: peso / sum(pesos.values()) for clave, peso in pesos.items()}
    prevision = partial(_prevision_anual, datos)
    comunidades = {fila["ccaa"] for fila in datos["municipios"]}
    # Orden de preferencia: previsión de la comunidad, previsión nacional, histórico.
    precio_nacional = (prevision("precio_electricidad", "España", "€/MWh")
                       or datos.get("historico", {}).get("precio_electricidad"))
    precios = {ccaa: prevision("precio_electricidad", ccaa, "€/MWh") or precio_nacional for ccaa in comunidades}
    factores = {ccaa: prevision("factor_emision", ccaa, "kg CO2/MWh") for ccaa in comunidades}
    resultados = []
    for fila in datos["municipios"]:
        if proyecto.ambito and fila["ccaa"] != proyecto.ambito:
            continue
        ine = fila["ine"]
        calculo = simular(fila, proyecto, precios[fila["ccaa"]], factores[fila["ccaa"]], datos.get("historico"),
                          datos.get("comunidades", {}).get(fila["ccaa"]))
        pct = fila["razones"]["energia"]["pct_generacion_sin_emisiones"]
        valores = puntuaciones.loc[ine]
        cobertura = sum(pesos[clave] for clave in REGLAS if pd.notna(valores[clave]))
        contribuciones = {
            clave: round(float(valor) * pesos[clave] / cobertura, 6) if pd.notna(valor) else None
            for clave, valor in valores.items()
        }
        indice = sum(valor for valor in contribuciones.values() if valor is not None) if cobertura else None
        margen = calculo["margen_mw"]
        if margen is None:
            estado = "Capacidad eléctrica sin dato"
        elif margen < -1e-9:
            estado = "Capacidad eléctrica insuficiente"
        elif proyecto.renovable and (pct is None or pct < proyecto.renovable):
            estado = "Generación sin emisiones inferior al mínimo o sin dato"
        elif (calculo["latencia"] or {}).get("estado") == "excluye":
            estado = "Latencia estimada superior al máximo"
        elif indice is None:
            estado = "Sin criterios evaluables"
        else:
            estado = "Pasa el filtro territorial"
        viabilidad = evaluar_proyecto(fila, calculo, proyecto.potencia_total, proyecto.refrigeracion)
        resultados.append({"ine": ine, "indice": indice, "puesto": None, "estado": estado,
                           "viabilidad": viabilidad,
                           "elegible": estado == "Pasa el filtro territorial",
                           "puntuaciones": {k: round(float(v), 4) if pd.notna(v) else None for k, v in valores.items()},
                           "contribuciones": contribuciones, "cobertura": round(cobertura, 4), "simulacion": calculo})
    resultados.sort(key=lambda f: (not f["elegible"], f["indice"] is None, -(f["indice"] or 0), f["ine"]))
    for i, fila in enumerate(resultados, 1):
        if fila["elegible"]:
            fila["puesto"] = i
        if fila["indice"] is not None:
            fila["indice"] = round(fila["indice"], 4)
    minimo = presupuesto_minimo(datos, proyecto.mw_it, proyecto.tipo, proyecto.tier, proyecto.ambito)
    return {"revision": datos.get("revision"), "pesos": pesos,
            "elegibles": sum(fila["elegible"] for fila in resultados), "municipios": resultados,
            "presupuesto": {"pedido": proyecto.presupuesto, "minimo": minimo,
                            "suficiente": minimo is None or proyecto.presupuesto >= minimo["millones"],
                            "alcanza": sum(1 for f in resultados if f["simulacion"]["capex_millones"] is not None
                                           and f["simulacion"]["capex_millones"] <= proyecto.presupuesto)}}
