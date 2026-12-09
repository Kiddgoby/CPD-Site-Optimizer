"""Índice experto y simulación de un proyecto CPD sobre los resultados Gold."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache, partial
import json
from math import isfinite

import pandas as pd

from src.models.costes import coste_operativo
from src.models import entradas
from src.models.supuestos import (IX_KM_VARIOS_OPERADORES, LIMITES, MW_TIPO, PERSONAL, SUELO_INDUSTRIAL_FRACCION, TIER,
                                  TRANSITO_EUR_MBPS_MES, WUE_NUEVAS)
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
WUE = {"aire": 0.2, "agua": 1.8, "liquida": 0.1, **WUE_NUEVAS}  # L/kWh TI, supuestos de la beta y supuestos.py
# Obra por MW IT (M€/MW). Colocation calibrado [D] con Turner & Townsend, Data Centre Construction
# Cost Index 2025: 10,0 US$/W en Madrid ≈ 8,5 M€/MW (a ~1,17 $/€). El resto escala por tamaño [C]:
# los pequeños cuestan más por MW (edge +40 %, empresa +18 %) y el hiperescala menos (−18 %).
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
    # Resto de características del CPD que pide el enunciado; 0 = sin indicar (se calcula como antes).
    superficie_m2: float = 0
    salas: float = 0
    almacenamiento_pb: float = 0
    tflops: float = 0
    trafico_medio_gbps: float = 0
    trafico_pico_gbps: float = 0
    operadores: float = 0
    vida_util: float = 0
    personal: float = 0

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
        nuevos = (self.superficie_m2, self.salas, self.almacenamiento_pb, self.tflops, self.trafico_medio_gbps,
                  self.trafico_pico_gbps, self.operadores, self.vida_util, self.personal)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0 for v in nuevos):
            raise ValueError("Las características del CPD deben ser números positivos o estar vacías.")
        errores = revisar(self)
        if errores:
            raise ValueError(" ".join(errores))

    @property
    def potencia(self) -> dict:
        return entradas.potencia_it(self.mw, self.racks, self.kw_por_rack, self.servidores, self.w_por_servidor)

    @property
    def mw_it(self) -> float:
        return self.potencia["mw"]

    @property
    def potencia_total(self):
        return self.mw_it * self.pue


def _num(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def revisar(p: "Proyecto") -> list[str]:
    """Valores que no corresponden a un CPD real (supuestos.LIMITES y MW_TIPO). Lista vacía si todo cuadra."""
    errores = []
    mw, rango = p.mw_it, MW_TIPO[p.tipo]
    nombre = {"edge": "Un CPD edge", "empresa": "Un CPD de empresa", "colocation": "Un colocation",
              "hiperescala": "Un hiperescala"}[p.tipo]
    if not rango["min"] <= mw <= rango["max"]:
        errores.append(f"{nombre} tiene entre {_num(rango['min'])} y {_num(rango['max'])} MW de potencia IT "
                       f"(has puesto {_num(mw)} MW).")
    for campo, valor, texto in (("pue", p.pue, "El PUE"), ("carga", p.carga, "La carga IT media (%)")):
        lim = LIMITES[campo]
        if not lim["min"] <= valor <= lim["max"]:
            errores.append(f"{texto} debe estar entre {_num(lim['min'])} y {_num(lim['max'])}.")
    if p.racks and not LIMITES["kw_por_rack"]["min"] <= p.kw_por_rack <= LIMITES["kw_por_rack"]["max"]:
        errores.append(f"La potencia por rack debe estar entre {_num(LIMITES['kw_por_rack']['min'])} y "
                       f"{_num(LIMITES['kw_por_rack']['max'])} kW.")
    if p.servidores and not p.racks and not (LIMITES["w_por_servidor"]["min"] <= p.w_por_servidor
                                             <= LIMITES["w_por_servidor"]["max"]):
        errores.append(f"El consumo por servidor debe estar entre {_num(LIMITES['w_por_servidor']['min'])} y "
                       f"{_num(LIMITES['w_por_servidor']['max'])} W.")
    if p.superficie_m2:
        lim = LIMITES["superficie_m2_por_mw"]
        if not lim["min"] * mw <= p.superficie_m2 <= lim["max"] * mw:
            errores.append(f"Para {_num(mw)} MW la superficie construida va de {_num(lim['min'] * mw)} a "
                           f"{_num(lim['max'] * mw)} m² ({_num(lim['min'])}-{_num(lim['max'])} m² por MW).")
    if p.salas:
        minimo = max(1, -(-mw // LIMITES["mw_por_sala"]["max"]))
        if p.salas != int(p.salas) or p.salas < minimo:
            errores.append(f"Con {_num(mw)} MW hacen falta al menos {_num(minimo)} salas "
                           f"(una sala grande tiene hasta {_num(LIMITES['mw_por_sala']['max'])} MW).")
    if p.racks and p.salas and p.salas > p.racks:
        errores.append("No puede haber más salas que racks.")
    lim = LIMITES["trafico_gbps"]
    for valor, texto in ((p.trafico_medio_gbps, "medio"), (p.trafico_pico_gbps, "pico")):
        if valor and not lim["min"] <= valor <= lim["max"]:
            errores.append(f"El tráfico {texto} debe estar entre {_num(lim['min'])} y {_num(lim['max'])} Gbps.")
    if p.trafico_pico_gbps and p.trafico_medio_gbps and p.trafico_pico_gbps < p.trafico_medio_gbps:
        errores.append("El tráfico pico no puede ser menor que el medio.")
    if p.operadores and (p.operadores != int(p.operadores) or not
                         LIMITES["operadores"]["min"] <= p.operadores <= LIMITES["operadores"]["max"]):
        errores.append(f"El número de operadores va de {LIMITES['operadores']['min']} a {LIMITES['operadores']['max']}.")
    if p.vida_util and not LIMITES["vida_util"]["min"] <= p.vida_util <= LIMITES["vida_util"]["max"]:
        errores.append(f"La vida útil va de {LIMITES['vida_util']['min']} a {LIMITES['vida_util']['max']} años.")
    if p.personal:
        minimo = PERSONAL[p.tipo]["minimo"]
        if p.personal != int(p.personal) or p.personal < minimo:
            errores.append(f"{nombre} necesita al menos {minimo} personas para funcionar 24 horas los 7 días.")
    if p.latencia_max_ms and not LIMITES["latencia_ms"]["min"] <= p.latencia_max_ms <= LIMITES["latencia_ms"]["max"]:
        errores.append(f"La latencia máxima va de {_num(LIMITES['latencia_ms']['min'])} a "
                       f"{_num(LIMITES['latencia_ms']['max'])} ms.")
    return errores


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


def inversion(mw: float, tipo: str, tier: int, suelo_eur_m2: float | None, superficie_m2: float = 0) -> float | None:
    """Inversión inicial en M€: obra según tipo y Tier más el suelo comprado (docs/21_retorno_inversion.md).

    El suelo es la superficie construida indicada o, si no se indica, 1.500 m² por MW IT, al precio del
    suelo industrial: el valor tasado de la vivienda × SUELO_INDUSTRIAL_FRACCION (supuestos.py)."""
    if suelo_eur_m2 is None:
        return None
    suelo_m2 = superficie_m2 or SUPERFICIE_MW * mw
    return mw * CAPEX_MW[tipo] * entradas.tier(tier)["capex"] + suelo_m2 * suelo_eur_m2 * SUELO_INDUSTRIAL_FRACCION / 1e6


# El CPD más pequeño que se puede simular: 1 MW (mínimo del formulario) y Tier I (sin equipos de reserva).
MW_MINIMO = 1


def presupuesto_minimo(datos: dict, mw: float, tipo: str, tier: int, ambito: str = "",
                       superficie_m2: float = 0) -> dict | None:
    """Lo mínimo que cuesta construir ese CPD: la inversión en el municipio con el suelo más barato."""
    candidatos = [(fila["razones"]["coste"]["valor_tasado_eur_m2"], fila) for fila in datos["municipios"]
                  if (not ambito or fila["ccaa"] == ambito)
                  and fila["razones"]["coste"].get("valor_tasado_eur_m2") is not None]
    if not candidatos:
        return None
    suelo, fila = min(candidatos, key=lambda par: (par[0], par[1]["ine"]))
    return {"millones": round(inversion(mw, tipo, tier, suelo, superficie_m2), 2), "mw": mw, "tipo": tipo, "tier": tier,
            "ine": fila["ine"], "municipio": fila.get("municipio"), "ccaa": fila.get("ccaa"),
            "suelo_eur_m2": round(suelo * SUELO_INDUSTRIAL_FRACCION, 2)}


def cpd_mas_barato(datos: dict) -> dict | None:
    """Lo mínimo que cuesta cualquier CPD del simulador: el más pequeño de cada tipo (MW_TIPO, como poco
    1 MW, el mínimo del formulario), Tier I y el suelo más barato; se queda con el tipo más barato."""
    opciones = [presupuesto_minimo(datos, max(MW_MINIMO, MW_TIPO[tipo]["min"]), tipo, 1) for tipo in CAPEX_MW]
    opciones = [o for o in opciones if o is not None]
    return min(opciones, key=lambda o: o["millones"]) if opciones else None


def caracteristicas(p: Proyecto, energia_ti_mwh: float, dist_ix_km: float | None) -> dict:
    """Lo que el usuario ha indicado del CPD y lo que se deduce de ello (solo lo indicado)."""
    mw = p.mw_it
    c = {"superficie_m2": p.superficie_m2 or None,
         "m2_por_mw": p.superficie_m2 / mw if p.superficie_m2 else None,
         "salas": int(p.salas) or None, "mw_por_sala": mw / p.salas if p.salas else None,
         "almacenamiento_pb": p.almacenamiento_pb or None,
         "mwh_por_pb": energia_ti_mwh / p.almacenamiento_pb if p.almacenamiento_pb else None,
         "tflops": p.tflops or None,
         "kwh_por_tflops": energia_ti_mwh * 1000 / p.tflops if p.tflops else None,
         "trafico_medio_gbps": p.trafico_medio_gbps or None, "trafico_pico_gbps": p.trafico_pico_gbps or None,
         "operadores": int(p.operadores) or None, "vida_util": int(p.vida_util) or None,
         "personal": int(p.personal) or None, "avisos": []}
    if p.operadores >= 2 and dist_ix_km is not None and dist_ix_km > IX_KM_VARIOS_OPERADORES:
        c["avisos"].append(f"Pides {int(p.operadores)} operadores y el punto neutro más cercano está a "
                           f"{_num(round(dist_ix_km))} km: será difícil o caro tener varios.")
    if p.tier >= 3 and p.operadores == 1:
        c["avisos"].append("Un Tier III o IV suele pedir al menos 2 operadores para no depender de uno solo.")
    return c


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
    capex = inversion(mw, proyecto.tipo, proyecto.tier, suelo, proyecto.superficie_m2)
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
                                                   (historico or {}).get("precio_electricidad"),
                                                   personas=proyecto.personal,
                                                   trafico_medio_gbps=proyecto.trafico_medio_gbps)
    resultado["retorno"] = retorno(capex, resultado["coste_operativo"], mw, proyecto.tipo,
                                    proyecto.pue, proyecto.vida_util)
    resultado["caracteristicas"] = caracteristicas(proyecto, energia_ti, fila["razones"]["conectividad"].get("dist_ix_km"))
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
    minimo = presupuesto_minimo(datos, proyecto.mw_it, proyecto.tipo, proyecto.tier, proyecto.ambito,
                                proyecto.superficie_m2)
    return {"revision": datos.get("revision"), "pesos": pesos,
            "elegibles": sum(fila["elegible"] for fila in resultados), "municipios": resultados,
            "presupuesto": {"pedido": proyecto.presupuesto, "minimo": minimo,
                            "suficiente": minimo is None or proyecto.presupuesto >= minimo["millones"],
                            "alcanza": sum(1 for f in resultados if f["simulacion"]["capex_millones"] is not None
                                           and f["simulacion"]["capex_millones"] <= proyecto.presupuesto)}}
