# Rúbrica de la puntuación regulatoria por comunidad (1-5)

Fijada el 2026-12-10, **antes** de buscar las fuentes y de recalcular la fórmula. Es la misma
para las 19 comunidades y ciudades autónomas y sustituye al criterio provisional del equipo de
`data/reference/regulacion_ccaa.csv`. No se ha cambiado después de ver los resultados.

## Fuentes válidas

Solo cuenta lo que se puede comprobar en una fuente oficial: BOE, boletín oficial de la
comunidad (BOA, DOGC, BOCM, BOJA, DOE, etc.) o la web del gobierno regional. Una noticia puede
servir para encontrar la norma, pero nunca es la única fuente. Si un criterio no se puede
comprobar así, cuenta 0 y se anota «sin información verificada».

## Criterios

La puntuación parte de **3 (neutro)** y suma o resta:

| | Criterio | Puntos | Qué hace falta para que cuente |
|---|---|---|---|
| A | Instrumento autonómico de aceleración aplicado a un CPD | +1 | Una norma autonómica permite declarar un proyecto de interés autonómico, estratégico o regional con tramitación preferente, **y** una publicación oficial (boletín o acuerdo del gobierno regional) lo ha aplicado a un centro de datos. Un instrumento genérico que no se ha usado para un CPD se anota, pero no puntúa. |
| B | Incentivo fiscal autonómico para CPD | +1 | Una deducción, bonificación o tipo reducido de un tributo autonómico cuya norma menciona expresamente los centros de datos. Las bonificaciones municipales (IBI, ICIO) no cuentan: no son de la comunidad. |
| C | Plazo de tramitación declarado | +1 | La norma del criterio A, o una específica de centros de datos, fija un plazo máximo de tramitación de 6 meses o menos. Se anota el plazo en meses. |
| D | Restricciones de agua o moratoria para CPD | −1 | Una norma o un acuerdo del gobierno regional, publicado, limita el agua para centros de datos o suspende su tramitación. Sin restricción verificada: 0. |
| E | Norma o plan propio de centros de datos | +1 | Una ley, decreto o estrategia del gobierno regional, publicada en boletín o en su web, dedicada a los centros de datos. |

**Puntuación = 3 + A + B + C + E − D**, limitada entre 1 y 5. Una comunidad sin nada
verificado se queda en 3.

## Lo que no puntúa

- **El real decreto estatal sobre centros de datos.** Se aplica igual en todas las comunidades,
  así que no cambia el orden entre ellas (la nota es un percentil). Se anota en las notas.
- **Las alegaciones de una comunidad al real decreto.** Expresan una opinión política, no
  cambian lo que un promotor tiene que tramitar.
- **Los proyectos anunciados o en cartera.** Son lo que se usa para comprobar la fórmula;
  puntuar con ellos sería circular.

## Cómo se usa

La puntuación entra en el bloque «Suelo, coste y logística» como hasta ahora
(`puntuacion_regulatoria` en `src/models/viabilidad.py`). Es una **corrección de datos**:
no cambia los pesos (`V.PESOS`), los umbrales (60 y 25) ni las reglas del veredicto. El cambio
solo se conserva si no empeora de forma clara el ROC-AUC con los CPD operativos y con la cartera
(con 31 municipios en cartera, diferencias de 0,01-0,02 son ruido) y si cada valor nuevo tiene
su fuente.
