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
