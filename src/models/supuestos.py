"""Supuestos del simulador con su fuente. Todos son rangos (mínimo y máximo).

Cambiar un supuesto es cambiar este fichero: la documentación (docs/20 en
adelante) explica cada uno. Leyenda de la fuente: [P] oficial o primaria,
[S] secundaria (consultora, prensa sectorial), [D] cálculo propio a partir de
una fuente, [C] convención del proyecto sin fuente publicada.
"""
from __future__ import annotations

# Margen de seguridad sumado al máximo de cada partida de coste [C].
# Preferimos que el coste real quede por debajo del máximo que dar una cifra
# que el cliente supere. Valor a decidir por el grupo (5 % o 10 %).
MARGEN_MAXIMO = 0.10

# --- Electricidad ----------------------------------------------------------
# Lo que paga una empresa grande sobre el precio mayorista (peajes, cargos e
# impuestos sin IVA), €/MWh [D]: Eurostat nrg_pc_205, banda MWH70000-149999
# (consumo de un CPD de 10-20 MW), sin IVA, 2024-S2 a 2026-S1 (88,0 a 101,0 €/MWh),
# menos el precio spot medio de REE de los mismos semestres.
# https://ec.europa.eu/eurostat/databrowser/view/nrg_pc_205/default/table
DIFERENCIAL_EMPRESA_EUR_MWH = 27.68

# --- Agua -------------------------------------------------------------------
# Coste unitario medio del agua (suministro + saneamiento), €/m³, por comunidad.
# [P] INE, Estadística sobre el Suministro y Saneamiento del Agua: mínimo y
# máximo de los años 2022 y 2024. https://www.ine.es/dyngs/Prensa/es/ESSA2024.htm
# y https://www.ine.es/dyngs/Prensa/es/ESSA2022.htm. El INE avisa de que es un
# coste medio de todos los usuarios, no una tarifa industrial (no hay precio
# industrial oficial por comunidad).
_FUENTE_AGUA = "INE ESSA 2022 y 2024 (coste unitario medio)"
AGUA_EUR_M3: dict[str, dict] = {ccaa: {"min": a, "max": b, "fuente": _FUENTE_AGUA} for ccaa, (a, b) in {
    "Andalucía": (1.86, 1.92), "Aragón": (1.69, 1.84), "Principado de Asturias": (1.27, 1.43),
    "Illes Balears": (2.52, 2.80), "Canarias": (2.27, 2.32), "Cantabria": (1.53, 1.57),
    "Castilla y León": (1.24, 1.29), "Castilla-La Mancha": (1.60, 1.62), "Cataluña": (2.72, 2.98),
    "Comunitat Valenciana": (1.94, 2.63), "Extremadura": (1.52, 1.71), "Galicia": (1.29, 1.96),
    "Comunidad de Madrid": (1.74, 1.80), "Región de Murcia": (2.43, 2.60),
    "Comunidad Foral de Navarra": (1.56, 1.63), "País Vasco": (2.32, 2.51), "La Rioja": (1.26, 1.46),
    "Ceuta": (1.46, 1.74), "Melilla": (1.46, 1.74),  # el INE las publica juntas
    "España": (1.92, 2.02),
}.items()}

# --- Personal ---------------------------------------------------------------
# Personas (equivalentes a jornada completa) por MW IT.
# [S] Hamm Institute (2025) 0,15-0,35; hiperescala 0,15-0,30 y enterprise
# 0,30-0,35 (USC, citado por Chmura, 2025); operación en Reino Unido 1,2 por MW
# (Verdant/techUK, 2026). https://www.chmura.com/blog/the-real-bottleneck-for-data-centers-isnt-power-its-people
# Mínimo por turnos [D]: por debajo de ~20 MW manda cubrir 24×7, no los MW.
# Un puesto 24×7 son 8.760 h ÷ ~1.800 h/año por persona ≈ 5 personas. Cuántos
# puestos necesita cada tipo de CPD es [C].
PERSONAL: dict[str, dict] = {
    "edge": {"por_mw": {"min": 0.30, "max": 1.20}, "minimo": 5},        # 1 puesto 24×7
    "empresa": {"por_mw": {"min": 0.30, "max": 1.20}, "minimo": 10},    # operación + seguridad
    "colocation": {"por_mw": {"min": 0.30, "max": 1.20}, "minimo": 10},
    "hiperescala": {"por_mw": {"min": 0.15, "max": 0.30}, "minimo": 15},
}

# Coste anual para la empresa por persona, España [D]: ganancia bruta INE EAES 2024
# de técnicos de apoyo (34.917 €) a otros técnicos científicos (45.514 €) y su
# dispersión, × 1,3065 de cotizaciones a cargo de la empresa en 2026 (30,65 %).
# https://www.ine.es/dyngs/Prensa/es/EAES2024.htm
SALARIO_EUR = {"min": 39_000, "max": 72_000}

# Índice salarial de cada comunidad sobre la media nacional (29.540 €) [D],
# INE EAES 2024, ganancia media anual por trabajador. Ceuta y Melilla no se
# publican: se usa la media (1,0).
SALARIO_INDICE_CCAA: dict[str, float] = {ccaa: round(valor / 29_540, 3) for ccaa, valor in {
    "Andalucía": 26_090, "Aragón": 28_062, "Principado de Asturias": 28_562, "Illes Balears": 29_075,
    "Canarias": 25_120, "Cantabria": 27_097, "Castilla y León": 26_177, "Castilla-La Mancha": 26_062,
    "Cataluña": 31_730, "Comunitat Valenciana": 26_817, "Extremadura": 24_979, "Galicia": 26_547,
    "Comunidad de Madrid": 34_410, "Región de Murcia": 26_349, "Comunidad Foral de Navarra": 32_605,
    "País Vasco": 35_170, "La Rioja": 27_855,
}.items()}

# --- Mantenimiento ----------------------------------------------------------
# % anual de la inversión en construcción [S], regla práctica sin fuente
# primaria publicada. Coherente con Barroso y Hölzle (2009, «The Datacenter as a
# Computer»): 240-960 $/kW·año de opex de instalación sin electricidad, y con
# 10 US$/W de construcción en Madrid (Turner & Townsend 2025) × 2-4 %.
MANTENIMIENTO_PCT_CAPEX = {"min": 2.0, "max": 4.0}
