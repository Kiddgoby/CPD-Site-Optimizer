# Especificación del prototipo CPD-Site-Optimizer

## Alcance y usuarios

El cliente configura un proyecto, recibe una ordenación municipal y puede
comparar ubicaciones. El analista explora fuentes, riesgos y contexto
territorial en el Dashboard. El personal de mantenimiento actualiza las
fuentes, valida Gold y publica una instantánea coherente.

## Arquitectura

```mermaid
flowchart LR
    A[Fuentes públicas y ficheros manuales] --> B[Bronze]
    B --> C[ETL Silver]
    C --> D[DuckDB y Parquet Gold]
    D --> E[Modelo, índice y previsiones]
    D --> F[Dashboard exploratorio]
    E --> G[Contrato de resultados por INE]
    G --> H[Web de cliente]
    G --> I[Recomendaciones de Streamlit]
```

| Bloque de la especificación | Evidencia y archivos |
| --- | --- |
| Fuentes, acceso, frecuencia y límites | [Fuentes](01_origen_datos.md), [calidad y cobertura](04_calidad_datos.md) |
| Gestión, almacenamiento y claves | [Modelo estrella y DuckDB](02_data_warehouse.md), [diccionario de CPD](06_dataset_cpd.md) |
| Análisis, limpieza y visualización | [Análisis exploratorio](03_analisis_exploratorio.md), [limpieza](05_limpieza_modelo.md); seis pestañas exploratorias y una de recomendaciones |
| Clasificador y validación | [Clasificador](07_modelo_viabilidad.md), [protocolo común](09_comparar_modelos.md), [evaluación con movilidad](comparacion/evaluacion_yixin.md) |
| Índice y simulación | [Reglas, pesos, unidades y supuestos](08_indice_simulacion.md), [contrato web](../src/web_cliente/README.md) |
| Previsión | [Demanda nacional a diez años](12_demanda_yixin.md); el índice experto usa indicadores territoriales |
| Instalación, operación y uso | [Instalación y despliegue](14_instalacion_despliegue.md), [manual de usuario](15_manual_usuario.md) |
| Pruebas y demostración | [Guion, resultados esperados y evidencias](16_pruebas_demo.md) |

## Requisitos verificables

- **Cobertura y coherencia.** Un municipio por código INE de cinco caracteres.
  La experiencia de recomendación usa la misma publicación para los datos,
  el mapa y las puntuaciones. Un filtro siempre usa las unidades del indicador.
- **Trazabilidad.** Mostrar de dónde procede el ranking de referencia, los
  criterios que forman el nuevo índice, y los periodos y unidades de los
  factores de simulación cuando consten.
- **Reproducibilidad.** Documentar los comandos desde la raíz, las fuentes
  necesarias y las condiciones de la evaluación común. La aplicación arranca
  con una instantánea Gold preparada y el entorno de Python instalado.
- **Comportamiento ante datos faltantes.** El usuario puede seguir consultando
  indicadores municipales cuando el proveedor de mapas no está disponible.
  Los datos faltantes permanecen visibles como tales y se refleja su efecto
  sobre la cobertura del índice.

## Límites de la entrega

El prototipo compara municipios. El índice experto es un cribado del ámbito
municipal y el clasificador aprende de la presencia de CPD operativos. La
viabilidad de una parcela concreta requiere comprobaciones de conexión,
agua, terreno y regulación. Quedan por validar un despliegue en un equipo
limpio, la disponibilidad de factores previstos de precio y emisiones
para el horizonte de explotación, y la grabación final.
