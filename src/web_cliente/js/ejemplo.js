// Resultado de ejemplo para la beta visual: siempre Barcelona.
// Las cifras son ilustrativas; cuando se conecte el modelo saldrán de data/gold.

export const LUGAR = {
  municipio: "Barcelona",
  region: "Barcelona, Cataluña",
  geojson: "datos/cataluna.geojson",
  // Parcela propuesta (zona industrial del litoral sur, ilustrativa).
  parcela: [2.1335, 41.3405],
  indice: 87,
  puesto: 3,
  total: 8135,
  pilares: [
    ["Energía", 0.72], ["Refrigeración", 0.58], ["Agua", 0.41], ["Conectividad", 0.97],
    ["Suelo y coste", 0.35], ["Riesgo natural", 0.81], ["Modelo", 0.92],
  ],
  // Puntos de ejemplo para las capas del mapa.
  nudos: [
    [2.165, 41.36, "Nudo 220 kV"], [2.07, 41.32, "Nudo 400 kV"], [2.21, 41.43, "Nudo 220 kV"],
    [1.98, 41.47, "Nudo 400 kV"], [2.29, 41.52, "Nudo 220 kV"],
  ],
  cpd: [
    [2.18, 41.40, "CPD"], [2.15, 41.37, "CPD"], [2.12, 41.35, "CPD"], [2.2, 41.41, "CPD"],
    [2.09, 41.42, "CPD"], [2.06, 41.36, "CPD"], [2.24, 41.45, "CPD"], [1.99, 41.55, "CPD"],
  ],
  mwLibres50km: 420,
  sueloEurM2: 420,
};

// Cada razón: barras (valor del municipio frente a la mediana de España) y cifras.
// v y m son posiciones en la barra (0-100). mejor indica si conviene más o menos.
export const RAZONES = [
  {
    id: "energia", titulo: "Energía", nota: "72 / 100", capa: "nudos",
    texto: "Hay capacidad libre en los nudos de alta tensión a menos de 50 km, aunque la demanda de nuevos CPD en la zona es alta.",
    barras: [
      { rotulo: "Capacidad libre a 50 km", valor: "420 MW", v: 70, m: 8 },
      { rotulo: "Distancia al nudo más cercano", valor: "4,2 km", v: 12, m: 38 },
      { rotulo: "Electricidad sin emisiones", valor: "51 %", v: 51, m: 58 },
    ],
  },
  {
    id: "clima", titulo: "Refrigeración y clima", nota: "58 / 100",
    texto: "El clima mediterráneo permite enfriar con aire exterior unos siete meses al año. Los veranos húmedos obligan a apoyar con enfriadoras.",
    barras: [
      { rotulo: "Días con media inferior a 18 °C", valor: "212 al año", v: 58, m: 69 },
      { rotulo: "Días por encima de 35 °C", valor: "2 al año", v: 6, m: 25 },
      { rotulo: "Temperatura media (30 años)", valor: "16,4 °C", v: 62, m: 50 },
    ],
  },
  {
    id: "agua", titulo: "Agua", nota: "41 / 100",
    texto: "El estrés hídrico es medio-alto y la cuenca ha tenido sequías largas. Conviene una refrigeración que consuma poca agua.",
    barras: [
      { rotulo: "Riesgo hídrico (0-5)", valor: "3,1", v: 62, m: 50 },
      { rotulo: "Meses en sequía (SPI-12)", valor: "24 %", v: 24, m: 18 },
    ],
    cifras: "agua",
  },
  {
    id: "conectividad", titulo: "Conectividad", nota: "97 / 100",
    texto: "Punto neutro de intercambio a pocos kilómetros, amarre de cables submarinos y fibra en casi todos los hogares.",
    barras: [
      { rotulo: "Distancia al punto neutro (IX)", valor: "3 km", v: 2, m: 42 },
      { rotulo: "Hogares con fibra (FTTH)", valor: "98 %", v: 98, m: 81 },
      { rotulo: "Centros de interconexión a 50 km", valor: "14", v: 70, m: 0 },
    ],
  },
  {
    id: "riesgo", titulo: "Riesgo natural", nota: "81 / 100",
    texto: "Peligrosidad sísmica baja y poca superficie inundable. Los incendios cercanos son escasos.",
    barras: [
      { rotulo: "Aceleración sísmica (475 años)", valor: "0,04 g", v: 17, m: 23 },
      { rotulo: "Suelo inundable (500 años)", valor: "1,8 %", v: 18, m: 28 },
      { rotulo: "Hectáreas quemadas a 10 km al año", valor: "3 ha", v: 5, m: 14 },
    ],
  },
  {
    id: "suelo", titulo: "Suelo y coste", nota: "35 / 100",
    texto: "El suelo es caro, pero hay polígonos industriales y autopista a menos de 2 km.",
    barras: [
      { rotulo: "Valor tasado de la vivienda", valor: "3.900 €/m²", v: 71, m: 35 },
      { rotulo: "Distancia a suelo industrial", valor: "1 km", v: 4, m: 22 },
    ],
    cifras: "coste",
  },
  {
    id: "competencia", titulo: "Otros centros de datos", nota: "18 a 50 km", capa: "cpd",
    texto: "Mercado consolidado: hay clientes, operadores y personal técnico, pero se compite por la potencia de la red.",
    barras: [
      { rotulo: "CPD operativos a 50 km", valor: "18", v: 60, m: 0 },
      { rotulo: "MW en proyecto a 50 km", valor: "310 MW", v: 52, m: 0 },
    ],
  },
];

export const ALTERNATIVAS = [
  ["Madrid", "Comunidad de Madrid", 85],
  ["Zaragoza", "Aragón", 81],
  ["Valencia", "Comunitat Valenciana", 79],
  ["Bilbao", "País Vasco", 76],
];

// Supuestos de la beta para las cifras que dependen del formulario.
export const SUPUESTOS = {
  costeMwMillones: { edge: 12, empresa: 10, colocation: 8.5, hiperescala: 7 },
  m2PorMw: 1500,
  cargaMedia: 0.75,
  precioEurMwh: 95,
  wueLitrosKwh: { aire: 0.2, agua: 1.8, liquida: 0.1 },
};
