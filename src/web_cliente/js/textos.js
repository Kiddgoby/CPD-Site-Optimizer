// Textos fijos de la vista de cliente: un solo sitio para todo lo que se lee.
// Regla: primero en lenguaje de calle y, entre paréntesis, el término técnico.
// Las cifras de los supuestos coinciden con src/models/supuestos.py y
// docs/11_glosario_supuestos.md: si cambia una, hay que cambiar las tres.

// Campos del formulario: etiqueta, término técnico y ayuda de una o dos líneas.
export const CAMPOS = {
  mw: {
    etiqueta: "Potencia de los equipos informáticos", tecnico: "potencia IT",
    ayuda: "La electricidad que usan a la vez los servidores, sin contar la refrigeración. "
      + "1 MW (megavatio) son 1.000 kW; una vivienda suele contratar entre 4 y 6 kW.",
  },
  presupuesto: {
    etiqueta: "Presupuesto de construcción",
    ayuda: "El dinero que tienes para construir: obra, equipos e instalación. "
      + "Se compara con la inversión estimada en cada municipio.",
  },
  tipo: {
    etiqueta: "Tipo de centro de datos", tecnico: "CPD",
    ayuda: "Para quién se construye y cómo se usa. Cambia lo que cuesta construirlo "
      + "y lo que se cobra a los clientes.",
  },
  refrigeracion: {
    etiqueta: "Cómo se enfrían los servidores", tecnico: "refrigeración",
    ayuda: "Los servidores se calientan y hay que enfriarlos todo el año. "
      + "El sistema elegido cambia el agua y la electricidad que se gastan.",
  },
  pue: {
    etiqueta: "Electricidad extra del edificio", tecnico: "PUE",
    ayuda: "Cuánta electricidad gasta todo el edificio por cada unidad que usan los servidores. "
      + "1,3 es un 30 % más para refrigeración y otros equipos. Cuanto más cerca de 1, mejor.",
  },
  renovable: {
    etiqueta: "Electricidad limpia mínima", tecnico: "generación sin emisiones",
    ayuda: "Descarta las comunidades donde la electricidad que se produce sin emitir CO₂ "
      + "no llega a este porcentaje. Con 0 no se descarta ninguna.",
  },
  carga: {
    etiqueta: "Uso medio de los servidores", tecnico: "carga IT media anual",
    ayuda: "Qué parte de su potencia máxima usan los servidores de media durante el año. "
      + "75 % quiere decir que trabajan a tres cuartos de su máximo.",
  },
  tier: {
    etiqueta: "Fiabilidad del centro", tecnico: "nivel Tier",
    ayuda: "Cuánto tiempo puede estar parado al año. Más fiabilidad quiere decir más equipos "
      + "de reserva y más inversión.",
  },
  racks: {
    etiqueta: "Armarios de servidores", tecnico: "racks",
    ayuda: "Si sabes cuántos armarios vas a poner, la potencia sale de aquí: armarios × "
      + "potencia por armario. Déjalo vacío para usar la potencia de arriba.",
  },
  kw_por_rack: {
    etiqueta: "Potencia por armario", tecnico: "kW por rack",
    ayuda: "Lo que gasta cada armario lleno. La media en 2025 es de 7,5 kW (Uptime Institute); "
      + "con equipos de inteligencia artificial puede pasar de 100 kW.",
  },
  servidores: {
    etiqueta: "Número de servidores",
    ayuda: "Si no indicas armarios pero sí servidores, la potencia es servidores × "
      + "consumo de cada servidor.",
  },
  w_por_servidor: {
    etiqueta: "Consumo de cada servidor", tecnico: "W por servidor",
    ayuda: "Un servidor normal gasta unos 300 W (vatios); uno con tarjetas de "
      + "inteligencia artificial, varios miles.",
  },
  solar_kwp: {
    etiqueta: "Placas solares propias", tecnico: "fotovoltaica, kWp",
    ayuda: "La potencia de las placas que instales. Lo que producen, según el sol de la zona "
      + "(PVGIS), se resta de la electricidad comprada. No se suma lo que cuestan.",
  },
  eolica_mw: {
    etiqueta: "Molinos de viento propios", tecnico: "eólica, MW",
    ayuda: "La potencia de los aerogeneradores que instales. De media producen entre el 20 y "
      + "el 22 % de su máximo (REE). No se suma lo que cuestan.",
  },
  latencia_max_ms: {
    etiqueta: "Tiempo de respuesta máximo", tecnico: "latencia, ms",
    ayuda: "Lo que tarda un dato en ir y volver hasta donde se conectan las redes de internet (IX). "
      + "Si ni en el mejor caso se cumple, se descarta el municipio. Vacío: sin límite.",
  },
  superficie_m2: {
    etiqueta: "Superficie construida", tecnico: "m²",
    ayuda: "Los metros cuadrados del edificio. Si la indicas, es el suelo que se compra (en vez de 1.500 m² "
      + "por MW). Lo normal va de 300 m² por MW (salas de IA muy densas) a varios miles.",
  },
  salas: {
    etiqueta: "Salas técnicas",
    ayuda: "Cuántas salas de servidores tendrá. Una sala grande tiene hasta unos 20 MW, así que con 40 MW "
      + "hacen falta al menos 2.",
  },
  almacenamiento_pb: {
    etiqueta: "Almacenamiento", tecnico: "PB",
    ayuda: "Cuántos datos puede guardar. 1 PB (petabyte) son 1.000 TB. Se usa para decir cuánta electricidad "
      + "gasta el centro por cada PB.",
  },
  tflops: {
    etiqueta: "Capacidad de proceso", tecnico: "TFLOPS",
    ayuda: "Cuántos cálculos por segundo puede hacer (billones de operaciones). Una tarjeta de IA actual da "
      + "decenas o cientos de TFLOPS. Se usa para decir cuánta electricidad gasta por cada TFLOPS.",
  },
  trafico_medio_gbps: {
    etiqueta: "Tráfico medio", tecnico: "Gbps",
    ayuda: "Los datos que entran y salen de media. Con esto se calcula lo que cuesta al año la conexión a "
      + "internet (tránsito IP, de 0,03 a 0,10 € por Mbps al mes, TeleGeography 2026).",
  },
  trafico_pico_gbps: {
    etiqueta: "Tráfico pico", tecnico: "Gbps",
    ayuda: "El máximo en los momentos de más uso. No puede ser menor que el tráfico medio.",
  },
  operadores: {
    etiqueta: "Operadores de red",
    ayuda: "Con cuántas compañías de telecomunicaciones quieres conectarte. Un Tier III o IV suele pedir al menos 2. "
      + "Si el punto neutro de internet está a más de 100 km, se avisa: será difícil tener varios.",
  },
  vida_util: {
    etiqueta: "Vida útil", tecnico: "años",
    ayuda: "Cuántos años funcionará el centro antes de renovarlo. Vacío: de 10 a 15 años. Entre 5 y 30.",
  },
  personal: {
    etiqueta: "Personal", tecnico: "personas",
    ayuda: "Cuántas personas trabajarán. Vacío: se calcula según el tamaño. Nunca menos de las necesarias para "
      + "cubrir las 24 horas los 7 días (5 en un edge, 10 en empresa o colocation, 15 en hiperescala).",
  },
};

// Una línea que explica la opción elegida.
export const OPCIONES = {
  tipo: {
    edge: "Edge: centro pequeño cerca de la gente para responder muy rápido (5G, tiendas, ciudades). De 0,1 a 10 MW.",
    empresa: "Empresa: centro propio de una compañía para sus propios sistemas. De 0,5 a 50 MW.",
    colocation: "Colocation: se alquilan espacio y electricidad a varias empresas, que traen sus servidores. De 1 a 300 MW.",
    hiperescala: "Hiperescala: centro enorme de una gran tecnológica (nube, IA). Desde 40 MW hasta cientos.",
  },
  refrigeracion: {
    aire: "Aire exterior: se usa el aire de fuera, filtrado. Gasta muy poca agua (0,2 litros por kWh).",
    agua: "Evaporativa: se enfría evaporando agua, como un botijo. Gasta mucha más agua (1,8 litros por kWh).",
    adiabatica: "Adiabática: aire exterior que solo se moja los días de calor. Gasta poca agua (0,5 litros por kWh).",
    inmersion: "Inmersión: los servidores van sumergidos en un líquido que no se evapora. Casi no gasta agua (0,02 litros por kWh).",
    liquida: "Líquida: un líquido pasa por tubos pegados a los chips, en circuito cerrado. Casi no gasta agua (0,1 litros por kWh).",
  },
  tier: {
    1: "Tier I: sin equipos de reserva. Hasta unas 29 horas parado al año. Inversión × 0,50.",
    2: "Tier II: algunos equipos de reserva (N+1). Hasta unas 23 horas parado al año. Inversión × 0,54.",
    3: "Tier III: se puede arreglar cualquier equipo sin apagar el centro. Hasta 1,6 horas parado al año. Inversión de referencia.",
    4: "Tier IV: todo duplicado (2N), aguanta averías. Hasta unos 26 minutos parado al año. Inversión × 1,09.",
  },
};

// Nombres llanos de los indicadores que vienen del contrato de resultados.
export const INDICADORES = {
  mw_libres_max_50km: "Electricidad libre en la red cercana (capacidad del nudo a ≤ 50 km)",
  dist_nudo_ree_km: "Distancia a la red de alta tensión (nudo de REE)",
  pct_generacion_sin_emisiones: "Electricidad sin CO₂ producida en la comunidad",
  co2_kg_mwh: "CO₂ por cada MWh de la comunidad (factor de emisión)",
  bws_score: "Falta de agua en la zona, de 0 a 5 (estrés hídrico Aqueduct)",
  dist_embalse_km: "Distancia al embalse más cercano",
  temp_media_30a_c: "Temperatura media de los últimos 30 años",
  dias_tmax_mayor_30_anual: "Días al año por encima de 30 °C",
  pct_ftth: "Hogares con fibra óptica (FTTH)",
  dist_ix_km: "Distancia al punto donde se conecta internet (IX)",
  pct_inundable_t100: "Suelo que se inunda una vez cada 100 años (zona inundable T100)",
  pga475_g: "Peligro de terremoto (aceleración sísmica PGA)",
  valor_tasado_eur_m2: "Precio de la vivienda, usado como precio del suelo (valor tasado)",
  n_espacios_protegidos_10km: "Espacios naturales protegidos a ≤ 10 km",
  nudo_cercano_en_concurso: "Red cercana saturada que va a concurso (concurso de capacidad)",
  via_rapida: "La comunidad tiene trámites rápidos para centros de datos",
  restriccion_sequia: "Restricciones de agua por sequía en la comunidad",
  poblacion: "Habitantes",
  n_cpd_operativos_50km: "Centros de datos funcionando a ≤ 50 km",
  n_cpd_cartera_50km: "Centros de datos en proyecto a ≤ 50 km",
  valor_tasado_origen: "De dónde sale el precio del suelo",
};

// Una frase por criterio de la nota.
export const CRITERIOS = {
  energia: "Si la red eléctrica cercana tiene sitio para el centro y si la electricidad de la comunidad es limpia.",
  agua: "Si en la zona falta agua y si hay embalses cerca.",
  clima: "Cuanto menos calor, menos cuesta enfriar los servidores.",
  conectividad: "Fibra óptica y distancia a los puntos donde se conecta internet.",
  riesgo: "Peligro de inundaciones y de terremotos.",
  coste: "Lo que cuesta el suelo.",
  regulacion: "Trámites y limitaciones: espacios protegidos, red saturada, trámites rápidos y sequía.",
};

// Qué incluye cada supuesto de los resultados, de dónde sale y cuánto fiarse.
export const SUPUESTOS = {
  electricidad: "Electricidad: toda la del centro (servidores y refrigeración) al precio de mercado de los "
    + "últimos años más los peajes y cargos que paga una empresa. La que producen las placas o los molinos "
    + "propios se descuenta.",
  agua: "Agua: la de la refrigeración, al precio medio del agua en la comunidad. Es el precio de todos los "
    + "usos, porque no hay una tarifa industrial oficial.",
  personal: "Personal: sueldos de la plantilla (técnicos, seguridad y mantenimiento) según el tamaño del "
    + "centro y los sueldos de la comunidad (INE).",
  mantenimiento: "Mantenimiento: entre el 2 y el 4 % al año de lo que costó la obra (edificio, electricidad "
    + "y refrigeración). No incluye personal ni servidores. Es una regla del sector, sin fuente oficial.",
  alquiler: "Alquiler cobrado a los clientes (€ por kW al mes): es lo que gana el centro, no lo que cuesta "
    + "construirlo. Precios de mercado de Madrid y de Europa (Voltarione 2026, CBRE 2026); fiabilidad baja.",
  ocupacion: "Potencia alquilada a clientes (ocupación): qué parte de la potencia de los servidores se "
    + "consigue alquilar. No son personas. Entre el 70 y el 95 %: supuesto del proyecto, sin fuente.",
  refacturacion: "La electricidad de los servidores se cobra aparte a los clientes, como es habitual en el sector.",
  obra: "Obra: millones de € por MW de servidores según el tipo de centro. El colocation (8,5 M€/MW) sale de "
    + "Turner & Townsend 2025: 10 $ por W en Madrid. Los centros pequeños cuestan más por MW y los hiperescala menos.",
  suelo: "Suelo: se compra. La superficie construida (o 1.500 m² por MW) × precio del suelo industrial, "
    + "estimado como el 10 % del precio de la vivienda del municipio (en Madrid el industrial vale entre el 7 y el "
    + "15 % de la vivienda). No se contempla alquilarlo.",
  conectividad: "Conexión a internet: tráfico medio × de 0,03 a 0,10 € por Mbps al mes (precios de tránsito IP de "
    + "TeleGeography, 2.º trimestre de 2026). Solo si indicas el tráfico.",
  plazos: "Vida útil de 10 a 15 años y tasa de descuento del 6 al 10 % (el dinero de mañana vale menos que el de hoy).",
};

// Etiqueta con el término técnico entre paréntesis: «Uso medio (carga IT)».
export const rotulo = ({ etiqueta, tecnico }) => tecnico ? `${etiqueta} (${tecnico})` : etiqueta;
