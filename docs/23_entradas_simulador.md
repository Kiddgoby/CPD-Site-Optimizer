# Entradas avanzadas del simulador

**Rama:** `arnau-entradas-simulador` · **Código:** `src/models/entradas.py`, campos nuevos de
`Proyecto` en `src/models/escenarios.py`, supuestos en `src/models/supuestos.py` ·
**Pruebas:** `tests/test_entradas.py`

En la web están en «Opciones avanzadas» y en Streamlit en el desplegable del formulario.
Los valores por defecto (Tier III, sin racks ni servidores, sin generación propia, sin
límite de latencia) **no cambian** los resultados de antes.

| Entrada | Qué cambia | Supuesto y fuente |
|---|---|---|
| `tier` (1-4) | Multiplica la inversión de construcción por MW; muestra la disponibilidad | Disponibilidad 99,671 / 99,741 / 99,982 / 99,995 % [S]; coste frente al Tier III 0,50 / 0,54 / 1,00 / 1,09 [D] (Uptime vía 365 Data Centers) |
| `racks`, `kw_por_rack` | Si hay racks, potencia IT = racks × kW por rack | 7,5 kW por rack, media de 2025 de Uptime [S] |
| `servidores`, `w_por_servidor` | Si no hay racks y sí servidores, potencia IT = servidores × W | 300 W por servidor (Barroso) [S] |
| `solar_kwp` | Resta su producción de la energía comprada a la red | PVGIS v5.3 [P] para 12 ciudades; cada municipio toma la más cercana (1.171 kWh/kWp en Bilbao, 1.723 en Almería) |
| `eolica_mw` | Ídem, con horquilla | Factor de capacidad nacional 20-22 % [D] (REE y AEE 2024-2025) |
| `latencia_max_ms` | Excluye o avisa según la ida y vuelta al punto neutro (IX) | 200 km de fibra por ms [S] (CommScope); factor de ruta 1,2-2,0 [C] |
| `superficie_m2` | Es el suelo que se compra, en vez de 1.500 m² por MW | Entre 150 y 5.000 m² por MW IT [D] (DC BLOX: de ~190 m²/MW en hiperescala a ~4.600 en un edge pequeño) |
| `salas` | Ficha: MW por sala | Como poco una sala por cada 20 MW IT [S]: las salas más grandes («megahalls») llegan a 9-18 MW ([Data Center Frontier](https://datacenterfrontier.com/megahall-data-suites-get-larger/)) |
| `almacenamiento_pb`, `tflops` | Ficha: MWh al año por PB y kWh al año por TFLOPS | Solo descriptivas: no hay fuente para pasar de PB o TFLOPS a potencia |
| `refrigeracion` adiabática e inmersión | Agua por kWh IT (WUE) | Adiabática 0,5 L/kWh [D] (media de CPD de EE. UU., Berkeley Lab 2024); inmersión 0,02 L/kWh [S] (casi nulo, Vertiv) |
| `trafico_medio_gbps`, `trafico_pico_gbps` | Partida «Conexión a internet» en el coste operativo: tráfico medio × precio del tránsito IP | 0,03-0,10 €/Mbps al mes [S] (TeleGeography, 2.º trimestre de 2026); el pico no puede ser menor que el medio |
| `operadores` | Aviso si se piden 2 o más y el punto neutro está a más de 100 km, o si un Tier III-IV pide solo 1 | Hasta 30 [S]: un campus neutro como Equinix Madrid tiene más de 60 operadores ([Equinix](https://www.equinix.com/resources/data-sheets/madrid-metro-data-sheet)) |
| `vida_util` | Sustituye los 10-15 años del retorno de la inversión | Entre 5 y 30 años [S]: un CPD dura de 15 a 20 años y los equipos se cambian cada 3 o 4 ([DatacenterDynamics](https://www.datacenterdynamics.com/en/analysis/the-data-center-life-story/)) |
| `personal` | Sustituye la plantilla calculada en los sueldos | Como poco el mínimo para cubrir 24×7: 5 edge, 10 empresa o colocation, 15 hiperescala |

### Valores realistas

`revisar()` en `escenarios.py` rechaza con un mensaje claro lo que no es un CPD real (`LIMITES` y `MW_TIPO` en
`supuestos.py`): potencia IT por tipo (edge 0,1-10 MW, empresa 0,5-50, colocation 1-300, hiperescala 40-2.000),
PUE 1,05-3, carga 10-100 %, 1-150 kW por rack, 50-15.000 W por servidor y los límites de la tabla.

| Límite | Fuente |
|---|---|
| Tamaño por tipo | [DC BLOX 2026](https://www.dcblox.com/wp-content/uploads/2026/07/Data-center-size-scale-and-function.pdf): edge hasta 10 MW, empresa 1-10, colocation 3-50, hiperescala 100-300+; [DatacenterDynamics](https://www.datacenterdynamics.com/en/analysis/what-is-a-hyperscale-data-center): hiperescala desde 40 MW. Se deja margen para casos reales (micro-CPD de 0,1 MW, CPD bancarios de hasta 50 MW, campus de colocation de 300 MW) |
| PUE 1,05-3 | Google 1,09 en 2025 (el mejor parque publicado) y media del sector 1,54 (Uptime 2025), en [datacenters.google/efficiency](https://www.datacenters.google/efficiency) |
| 1-150 kW por rack | Rack NVIDIA GB200 NVL72 ≈ 120 kW ([The Register](https://www.theregister.com/2024/03/21/a-closer-look-at-nvidias-120kw-dgx-gb200-nvl72-rack-system/)) |
| 50-15.000 W por servidor | NVIDIA DGX B200 ≈ 14,3 kW máximo ([NVIDIA](https://www.nvidia.com/en-us/data-center/dgx-b200/)) |
| Obra por MW | Colocation calibrado con Turner & Townsend 2025: 10,0 US$/W en Madrid ≈ 8,5 M€/MW; los demás tipos escalan por tamaño [C] |
| Carga 10-100 % | Los clientes de colocation usan alrededor del 60 % de la potencia contratada y como mucho el 80 % ([Bisnow](https://www.bisnow.com/news/national/data-center/absolutely-ridiculous-data-center-are-scrambling-for-new-power-as-existing-capacity-goes-to-waste-119804)) |
| Salas, operadores y vida útil | Ver la tabla de arriba (Data Center Frontier, Equinix y DatacenterDynamics) |
| Latencia 0,5-1.000 ms | De menos de 1 ms (robótica) a 15 ms (videollamadas) y 50 ms (juegos) ([DE-CIX](https://de-cix.net/en/about-de-cix/news/dont-let-latency-disrupt-your-business-operations)) |
| Tráfico | El precio del tránsito es de TeleGeography (tabla de arriba); el límite solo evita valores imposibles | La web enseña
el mensaje del servidor; el dashboard lo enseña con `st.error`.

## Reglas

- **Potencia IT:** racks, después servidores, después el valor del formulario. Toda la
  simulación (energía, coste, retorno, avisos del RD) usa esa potencia.
- **Generación propia:** la energía comprada a la red es el consumo menos la generación
  mínima de la horquilla (caso prudente). Bajan la factura eléctrica del coste operativo,
  el coste y las emisiones. El impacto local sigue usando el consumo total del CPD.
- **Latencia:** ida y vuelta = 2 × distancia al IX × factor de ruta ÷ 200 km/ms. Si
  hasta la estimación optimista (factor 1,2) supera el máximo, el municipio queda sin
  puesto, con el estado «Latencia estimada superior al máximo». Si solo la pesimista
  (factor 2,0) lo supera, se avisa y no se excluye.

## Limitaciones

- La inversión de las placas y los aerogeneradores **no se suma** a la del CPD: no hay
  fuente en el proyecto. El retorno con generación propia sale, por tanto, optimista.
- No hay fuente para el efecto del Tier en el PUE ni en la plantilla: no se aplica.
- La latencia no incluye el tiempo de los equipos de red, solo la propagación.
- La producción solar es la de la ciudad más cercana de las 12, no la del municipio
  exacto. Mejora posible: llamar a la API de PVGIS con sus coordenadas.
