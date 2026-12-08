# Registro de errores y aprendizajes

Aquí apuntamos lo que no salió bien a la primera, cómo lo detectamos, cómo se
arregló y qué aprendimos. Equivocarse forma parte del trabajo; lo importante es
detectarlo, entenderlo y no repetirlo.

**Cómo añadir una entrada:** número siguiente (E5, E6...), fecha, rama, autor y
los cinco apartados. Cada compañero añade las suyas en su rama.

---

## E1 · Recalculé el puesto y desordené el ranking del modelo

- **Fecha / rama / autor:** 2026-12-06 · `arnau-tabla-resultados` · Arnau (con Claude)
- **Qué pasó:** al pasar el ranking del clasificador a la tabla común, calculé el
  puesto ordenando por el índice y desempatando por la media de las notas.
  València, que era la 1.ª del clasificador, quedó 3.ª.
- **Cómo lo detectamos:** al imprimir los diez primeros, el orden no coincidía
  con `ranking_municipios.parquet`.
- **Causa:** el índice está redondeado y cinco municipios empatan a 100. El
  clasificador ya los ordena con una puntuación más fina (`puntuacion_ajustada`)
  que se perdía.
- **Solución:** desempatar con el puesto del propio modelo. Ahora coinciden el
  100 % de los puestos y hay una prueba (`test_desde_clasificador_respeta_el_orden_del_modelo`).
- **Aprendizaje:** al traducir resultados de un modelo, no recalcular lo que el
  modelo ya decide; comparar siempre la salida con la original.

## E2 · Lancé las pruebas con el Python del sistema y no con el del proyecto

- **Fecha / rama / autor:** 2026-12-06 · `arnau-tabla-resultados` · Arnau (con Claude)
- **Qué pasó:** `python -m pytest` falló con `ModuleNotFoundError: No module named 'plotly'`.
- **Causa:** el Python global no tiene las dependencias; el proyecto usa `.venv`.
- **Solución:** `.venv\Scripts\python -m pytest -q` (172 pruebas en verde).
- **Aprendizaje:** usar siempre el entorno del proyecto; si falta un módulo que
  está en `requirements.txt`, sospechar primero del entorno, no del código.

## E3 · La nota de «riesgo natural» salía inflada por los empates

- **Fecha / rama / autor:** 2026-12-06 · `arnau-tabla-resultados` · Arnau (con Claude)
- **Qué pasó:** la media de `nota_riesgo` en España era ~70 en vez de 50, y
  «riesgo» salía como punto fuerte de 3.782 municipios (46 %).
- **Cómo lo detectamos:** mirando el gráfico de la pestaña Ranking: con toda
  España seleccionada, todas las barras deberían medir 50.
- **Causa:** para las variables en las que menos es mejor invertía el percentil
  con `1 - rango + rango.min()`. Cuando muchos municipios empatan en el mejor
  valor (0 % de suelo inundable, 0 ha quemadas), `rango.min()` vale ~0,35 y se
  sumaba a todos.
- **Solución:** ordenar al revés (`rank(ascending=False)`). Todas las notas
  tienen ahora media 50 y los puntos fuertes se reparten entre los seis
  criterios. Prueba: `test_empates_en_el_mejor_valor_no_inflan_la_nota`.
- **Aprendizaje:** comprobar una propiedad conocida del resultado (aquí, media
  50 de un percentil) y no fiarse de que «los números parecen razonables».
  Las variables con muchos ceros necesitan una prueba propia.

## E4 · El dashboard enseñaba datos viejos después de regenerar la tabla

- **Fecha / rama / autor:** 2026-12-06 · `arnau-tabla-resultados` · Arnau (con Claude)
- **Qué pasó:** tras corregir E3 y regenerar la tabla, el dashboard seguía
  mostrando las notas antiguas y el gráfico sin cambios.
- **Causa:** el dashboard guarda los Parquet en caché una hora (`st.cache_data(ttl="1h")`)
  y el servidor ya abierto no recargó el código.
- **Solución:** reiniciar Streamlit (o menú ⋮ → *Clear cache*). Está anotado en
  [17_tabla_resultados.md](17_tabla_resultados.md).
- **Aprendizaje:** después de regenerar datos, reiniciar la aplicación antes de
  sacar conclusiones de lo que se ve.
