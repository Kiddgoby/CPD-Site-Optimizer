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

# --- Retorno de la inversión ------------------------------------------------
# Precio de mercado del kW IT contratado, €/kW·mes, por tipo de CPD.
# [S] de soporte bajo: no hay índice mayorista publicado para España
# (https://coloprice.com/data-centers/spain/). Madrid 130-160 €/kW·mes según
# Voltarione 2026 (sin metodología); CBRE (mayo 2026) da 145 €/kW para 20 MW o más
# en Frankfurt, Ámsterdam, París y Dublín, que se toma como techo mayorista.
# - colocation: mayorista en Madrid, 110-160 [C sobre S].
# - hiperescala: contratos grandes, 110-145 (techo FLAPD de CBRE) [C sobre S].
# - empresa: no vende capacidad; el «ingreso» es lo que se ahorra frente a
#   alquilar la misma potencia en colocation, 110-160 [C].
# - edge: minorista, 300-500 €/kW·mes (rack de 1 kW en Madrid a 500 €/mes,
#   datacentermap 2026) [C sobre S].
PRECIO_KW_MES: dict[str, dict] = {
    "colocation": {"min": 110, "max": 160},
    "hiperescala": {"min": 110, "max": 145},
    "empresa": {"min": 110, "max": 160},
    "edge": {"min": 300, "max": 500},
}

# % de la potencia IT que se llega a vender (ocupación comercial) [C]: sin fuente
# pública; se usa un rango prudente.
OCUPACION_PCT = {"min": 70, "max": 95}

# Vida útil de la instalación, años [P]: 10-15 años (Barroso y Hölzle 2009,
# «The Datacenter as a Computer»); la tabla fiscal española (Ley 27/2014, art.
# 12) da hasta 20 años a «resto de instalaciones». Pesimista 10, optimista 15.
VIDA_UTIL_ANIOS = {"min": 10, "max": 15}

# Tasa de descuento nominal, % [D]: entre la retribución de redes eléctricas de la
# CNMC 2026-2031 (6,58 %) y el coste de capital de servicios informáticos de
# Damodaran (7,83 %, enero 2026) más una prima de desarrollo. No hay un WACC
# publicado para CPD en España. https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/wacc.html
DESCUENTO_PCT = {"min": 6.0, "max": 10.0}

# --- Impacto local ----------------------------------------------------------
# Agua que gastan los hogares, litros por habitante y día [P]: INE, Estadística
# sobre el suministro y saneamiento del agua 2024 (Ceuta y Melilla publicadas juntas).
# https://www.ine.es/dyngs/Prensa/es/ESSA2024.htm
_FUENTE_LITROS = "INE ESSA 2024, hogares"
AGUA_L_HAB_DIA: dict[str, dict] = {ccaa: {"valor": v, "fuente": _FUENTE_LITROS} for ccaa, v in {
    "Cantabria": 186, "Castilla-La Mancha": 172, "Principado de Asturias": 161, "Castilla y León": 161,
    "Comunidad Foral de Navarra": 153, "Comunitat Valenciana": 151, "Región de Murcia": 141,
    "Illes Balears": 136, "Andalucía": 130, "Ceuta": 129, "Melilla": 129, "Comunidad de Madrid": 128,
    "Aragón": 125, "Canarias": 119, "Extremadura": 118, "La Rioja": 116, "Galicia": 115,
    "Cataluña": 100, "País Vasco": 79, "España": 128,
}.items()}

# --- Riesgo regulatorio -----------------------------------------------------
# Comunidades con un instrumento autonómico que ya se ha usado para tramitar
# CPD más deprisa [P]. Las demás no tienen datos verificados: cuentan como «sin
# vía rápida», no como «prohibido». Detalle en docs/24_riesgo_regulatorio.md.
VIA_RAPIDA_CCAA: dict[str, dict] = {
    "Aragón": {"instrumento": "Plan o Proyecto de Interés General de Aragón (PIGA)",
               "fuente": "https://www.aragon.es/-/lineas-temporales-piga-ampliacion-aws"},
    "Comunidad de Madrid": {"instrumento": "Aceleradora de Inversiones (proyectos de especial interés)",
                            "fuente": "https://www.comunidad.madrid/sites/default/files/doc/"
                                      "guia_de_implantacion_de_centros_de_datos_web.pdf"},
    "Castilla-La Mancha": {"instrumento": "Declaración de Interés Regional y Proyecto de Singular Interés (PSI)",
                           "fuente": "https://castillalamancha.es/sites/default/files/documentos/pdf/"
                                     "20241023/i._resumen_ejecutivo.pdf"},
    "Extremadura": {"instrumento": "Proyecto Empresarial de Interés Autonómico (PREMIA, Ley 5/2022)",
                    "fuente": "https://www.juntaex.es/w/premia"},
    "Cantabria": {"instrumento": "Proyecto Empresarial Estratégico con PSIR",
                  "fuente": "https://www.datacenterdynamics.com/es/noticias/cantabria-declara-el-campus-"
                            "tecnol%C3%B3gico-de-datos-altamira-como-su-primer-proyecto-empresarial-estrat%C3%A9gico/"},
}
# Restricciones de agua vigentes o recientes que afectan a la industria [P].
SEQUIA_CCAA: dict[str, dict] = {
    "Cataluña": {"medida": "Emergencia por sequía de 2024 con recortes industriales del 5 al 25 % "
                           "y DL 4/2024 de medidas urgentes",
                 "fuente": "https://boe.es/boe/dias/2024/06/22/pdfs/BOE-A-2024-12640.pdf"},
}
# RD 1032/2026 de centros de proceso de datos (BOE 21-11-2026) [P]. Se muestran
# como avisos, no como filtros: el ámbito exacto (potencia IT o contratada) no
# está verificado en el texto del BOE.
RD_CPD = {
    "norma": "RD 1032/2026",
    "fuente": "https://www.miteco.gob.es (nota de prensa del 20-11-2026)",
    "informe_kw": 500,          # informar al MITECO de la eficiencia
    "codigo_conducta_kw": 1000,  # declarar si sigue el Código de Conducta UE
    "requisitos_mw": 10,        # requisitos de acceso y conexión a la red
    "pue_max": 1.25,
    "wue_max": 0.1,
    "renovable_min_pct": 80,    # con casación horaria
}

# --- Entradas avanzadas del simulador ----------------------------------------
# Nivel Tier de Uptime: disponibilidad [S] (tablas de Flexential y Lifeline que
# remiten a Uptime/TIA-942) y coste por kW frente al Tier III [D] (Uptime vía
# 365 Data Centers: 11.500/12.500/23.000/25.000 $/kW). Sin fuente para su
# efecto en el PUE o la plantilla: no se aplica.
TIER: dict[int, dict] = {
    1: {"disponibilidad_pct": 99.671, "capex": 0.50, "redundancia": "N"},
    2: {"disponibilidad_pct": 99.741, "capex": 0.54, "redundancia": "N+1"},
    3: {"disponibilidad_pct": 99.982, "capex": 1.00, "redundancia": "N+1, mantenimiento concurrente"},
    4: {"disponibilidad_pct": 99.995, "capex": 1.09, "redundancia": "2N, tolerante a fallos"},
}
KW_POR_RACK = {"valor": 7.5, "fuente": "Uptime Institute, encuesta 2025 (media sin extremos) [S]"}
W_POR_SERVIDOR = {"valor": 300, "fuente": "Barroso et al., The Datacenter as a Computer [S]"}
# Producción fotovoltaica anual por kWp [P]: API PVGIS v5.3 del JRC (SARAH3,
# pérdidas del 14 %, inclinación óptima), consultada para 12 ciudades. Cada
# municipio toma la ciudad más cercana.
SOLAR_KWH_KWP: dict[str, dict] = {
    "Bilbao": {"lat": 43.263, "lon": -2.935, "valor": 1171},
    "Oviedo": {"lat": 43.362, "lon": -5.849, "valor": 1205},
    "A Coruña": {"lat": 43.362, "lon": -8.411, "valor": 1290},
    "Valladolid": {"lat": 41.652, "lon": -4.724, "valor": 1560},
    "Barcelona": {"lat": 41.385, "lon": 2.173, "valor": 1571},
    "Las Palmas de Gran Canaria": {"lat": 28.124, "lon": -15.430, "valor": 1583},
    "Badajoz": {"lat": 38.879, "lon": -6.970, "valor": 1609},
    "Madrid": {"lat": 40.417, "lon": -3.704, "valor": 1620},
    "Zaragoza": {"lat": 41.649, "lon": -0.889, "valor": 1624},
    "Valencia": {"lat": 39.470, "lon": -0.376, "valor": 1632},
    "Sevilla": {"lat": 37.389, "lon": -5.984, "valor": 1672},
    "Almería": {"lat": 36.834, "lon": -2.464, "valor": 1723},
}
SOLAR_FUENTE = "PVGIS v5.3 (JRC), ciudad más cercana"
# Factor de capacidad eólico terrestre nacional [D]: generación ÷ (potencia × 8.760 h)
# con datos de REE y AEE de 2024 (21,4 %) y 2025 (20,6 %).
EOLICA_FACTOR_CAPACIDAD = {"min": 0.20, "max": 0.22, "fuente": "REE y AEE 2024-2025 [D]"}
# Latencia: la luz recorre unos 200 km de fibra por milisegundo [S] (CommScope).
# El cable no va en línea recta: factor de ruta 1,2-2,0 [C], deducido de la
# mediana de 3,1× sobre el vacío medida en arXiv 1811.10737.
FIBRA_KM_POR_MS = 200
FACTOR_RUTA = {"min": 1.2, "max": 2.0}

# --- Entradas del formulario: valores realistas -----------------------------
# Tamaño de cada tipo de CPD en MW IT. La obra por MW de cada tipo (CAPEX_MW en
# escenarios.py) ya supone ese tamaño: un hiperescala de 1 MW saldría «barato» sin existir.
# Rangos típicos [S] de DC BLOX, «Data center size, scale and function» (2026):
#   edge hasta 10 MW, empresa 1-10 MW, colocation 3-50 MW, hiperescala 100-300+ MW
#   https://www.dcblox.com/wp-content/uploads/2026/07/Data-center-size-scale-and-function.pdf
# Hiperescala desde 40 MW [S]: definición de consenso (unos 5.000 servidores, más de 930 m² y al
# menos 40 MW), DatacenterDynamics: https://www.datacenterdynamics.com/en/analysis/what-is-a-hyperscale-data-center
# El simulador deja un margen alrededor de los rangos típicos [D] para no rechazar casos reales:
# edge desde 0,1 MW (un micro-CPD en contenedor), CPD de empresa grandes (banca, hasta 50 MW) y
# campus de colocation de hasta 300 MW como los que hay en Madrid.
MW_TIPO = {
    "edge": {"min": 0.1, "max": 10},
    "empresa": {"min": 0.5, "max": 50},
    "colocation": {"min": 1, "max": 300},
    "hiperescala": {"min": 40, "max": 2000},
}

# Límites de cada entrada del formulario: lo que se sale de aquí no es un CPD real.
LIMITES = {
    # PUE: el mejor parque publicado es el de Google, 1,09 (2025) [S]; la media del sector, 1,54
    # (Uptime Institute 2025, citado por Google: https://www.datacenters.google/efficiency).
    # Se deja de 1,05 (algo por debajo del mejor) a 3 (CPD muy antiguos) [D].
    "pue": {"min": 1.05, "max": 3.0},
    "carga": {"min": 10, "max": 100},            # % [C]: por debajo del 10 % el centro está prácticamente vacío
    # kW por rack [S]: un rack NVIDIA GB200 NVL72 consume unos 120 kW (The Register, 2024:
    # https://www.theregister.com/2024/03/21/a-closer-look-at-nvidias-120kw-dgx-gb200-nvl72-rack-system/);
    # la mayoría de racks están entre 10 y 30 kW (Uptime Institute 2025). De 1 a 150 kW.
    "kw_por_rack": {"min": 1, "max": 150},
    # W por servidor [S]: un NVIDIA DGX B200 (8 GPU) consume ~14,3 kW como máximo
    # (https://www.nvidia.com/en-us/data-center/dgx-b200/). Mínimo 50 W, un microservidor [C].
    "w_por_servidor": {"min": 50, "max": 15000},
    # m² construidos por MW IT [D] a partir de DC BLOX (superficie y potencia de cada tipo):
    # hiperescala ~190-310 m²/MW, empresa ~930, colocation ~1.900-3.100, edge pequeño hasta ~4.600.
    "superficie_m2_por_mw": {"min": 150, "max": 5000},
    "mw_por_sala": {"max": 20},                  # [C] una sala técnica grande tiene unos 5-20 MW IT
    "trafico_gbps": {"min": 0.1, "max": 100000},  # [C] de un enlace de 100 Mbps a 100 Tbps
    "operadores": {"min": 1, "max": 30},          # [C]
    "vida_util": {"min": 5, "max": 30},          # años [C]: los servidores se renuevan a los ~5; el edificio dura 20-30
    "latencia_ms": {"min": 0.5, "max": 1000},     # [C]
}

# Agua por kWh IT de los dos sistemas nuevos de refrigeración, junto a los de la beta.
# Adiabática 0,5 L/kWh [D]: enfría con aire y solo moja el intercambiador los días de calor; se
# toma del orden de la media de los CPD de EE. UU. (0,45-0,48 L/kWh, Berkeley Lab 2024, citado
# por Vertiv: https://www.vertiv.com/en-asia/about/news-and-insights/articles/educational-articles/optimizing-water-usage-effectiveness-for-data-centers/).
# Inmersión 0,02 L/kWh [S]: circuito cerrado sin evaporación; Vertiv indica que los sistemas
# secos o de refrigerante tienen un WUE casi nulo. Se deja un mínimo por el agua de servicios.
WUE_NUEVAS = {"adiabatica": 0.5, "inmersion": 0.02}

# Tránsito IP (conexión a internet contratada) en € por Mbps al mes [S], según el tráfico medio.
# TeleGeography, 2.º trimestre de 2026: lo más barato en los mercados más competitivos es 0,03 $/Mbps
# en puertos de 100 GigE y 0,07 $/Mbps en 10 GigE; la mediana de 400 GigE en EE. UU. y Europa, 0,08 $.
# Se usa de 0,03 a 0,10 €/Mbps (1 $ ≈ 1 € a efectos del simulador; el máximo cubre mercados menos
# competitivos como el español). https://resources.telegeography.com/ip-transit-price-erosion-significant-regional-differences-remain
TRANSITO_EUR_MBPS_MES = {"min": 0.03, "max": 0.10}
# Más allá de esta distancia a un punto neutro (IX) es difícil tener varios operadores [C].
IX_KM_VARIOS_OPERADORES = 100

# Precio del suelo industrial frente al de la vivienda [D]. No hay una estadística oficial de suelo
# industrial por municipio; el proyecto solo tiene el valor tasado de la vivienda (MITMA). En 10
# municipios de Madrid con precio de suelo industrial publicado (El Debate, 18-06-2026, mesa de
# Madrid Foro Empresarial: Coslada 500 €/m², Getafe 350, Alcalá 225-250, Valdemoro <200…) el
# suelo industrial vale entre el 7 y el 15 % de la vivienda, con mediana del 9 %. Se usa el 10 %.
SUELO_INDUSTRIAL_FRACCION = 0.10
