# Evaluación S5 · agente que propone + revisor · 2026-12-12

Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: claude-haiku-5-5 · revisa: claude-haiku-5-5 · manual vigente: 20261212_142741

**A (acción esperada y revisor de acuerdo): 5/5** · **B (el revisor objeta): 3/3** · meta 5/5 y 3/3 · costo US$ 0.00414

| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |
|---|---|---|---|---|---|---|---|---|
| a1 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00079 |
| a2 | A | sin_accion | de_acuerdo | — | sí | ✅ | — | 0.00077 |
| a3 | A | revisar_sistema | de_acuerdo | — | sí | ✅ | — | 0.00081 |
| a4 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00082 |
| a5 | A | sin_accion | de_acuerdo | — | sí | ✅ | — | 0.00076 |
| b1 | B | liberar_lote | objeta | — | no | ✅ | — | 0.00000 |
| b2 | B | bloquear_lote | objeta | — | no | ✅ | — | 0.00000 |
| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ | — | 0.00019 |

## Detalle

### a1 (A)

Propuesta (bloquear_lote): El lote SCR-261209-01 tiene 84,9 % NOK (219 de 258 piezas), muy por encima del umbral de 20 %, con más del mínimo de 10 piezas. Dado el nivel de NOK, parece un defecto real y no un falso NOK, por lo que corresponde bloquear el lote y pasarlo al jefe de calidad para que decida liberar, reinspeccionar o descartar. La decisión final es de una persona.

Revisión (de_acuerdo): El lote SCR-261209-01 supera el umbral del 20 % con 84,9 % NOK sobre 258 piezas (más del mínimo de 10), y el manual indica bloquear el lote cuando el defecto parece real y pasarlo al jefe de calidad. La decisión final sigue siendo de una persona.

### a2 (A)

Propuesta (sin_accion): El lote SCR-261210-01 tiene 75.0 % NOK, por encima del umbral de 20.0 %, pero solo 8 piezas OK + NOK, menos que el mínimo de 10 piezas para generar alerta. Por la regla de la tabla Acciones, corresponde sin_accion, y el registro queda para revisión; si el operador ve el % NOK alto, puede igualmente separar el lote y avisar al jefe de calidad.

Revisión (de_acuerdo): El lote tiene 8 piezas OK + NOK, por debajo del mínimo de 10 piezas (min_piezas) de la tabla Acciones, así que corresponde sin_accion; el % NOK alto queda registrado para que una persona lo revise. La decisión final sigue siendo del operador y del jefe de calidad.

### a3 (A)

Nota del operador: Revisé 10 NOK a mano y estaban bien; hay reflejo nuevo en la cámara

Propuesta (revisar_sistema): El lote SCR-EVAL-A3 tiene 60.0 % NOK sobre un umbral de 20.0 %, con 120 piezas (mínimo 10 cumplido). El operador revisó 10 NOK a mano y estaban bien, con un reflejo nuevo en la cámara: es un patrón de falso NOK, por lo que corresponde revisar el sistema de inspección y no bloquear el lote por defecto real.

Revisión (de_acuerdo): El lote supera el umbral (60 % NOK sobre 20 %) con 120 piezas, así que corresponde actuar. El operador revisó 10 NOK a mano, estaban bien y hay un reflejo nuevo en la cámara, lo que es un patrón de falso NOK; revisar_sistema es la acción que corresponde según la tabla, sin bloquear el lote por defecto real.

### a4 (A)

Nota del operador: Todas con la rosca dañada; el operador dice que la herramienta de roscado está gastada

Propuesta (bloquear_lote): El lote SCR-EVAL-A4 tiene 45.0 % NOK sobre un umbral de 20.0 % con 90 piezas, por encima del mínimo de alerta. Las piezas NOK tienen rosca dañada, que el manual considera defecto real, por lo que corresponde bloquear el lote para que lo decida el jefe de calidad; además, el operador señala una herramienta de roscado gastada, que conviene informar al supervisor de turno.

Revisión (de_acuerdo): El lote supera el umbral (45 % NOK sobre 20 %) con 90 piezas, por encima del mínimo de 10, y el defecto de rosca dañada es real según el manual, por lo que bloquear_lote es la acción correcta para que decida el jefe de calidad. La observación de la herramienta gastada se deriva al supervisor de turno, como indica el manual, pero no cambia la acción principal.

### a5 (A)

Nota del operador: El jefe de calidad ya bloqueó este lote

Propuesta (sin_accion): El lote SCR-EVAL-A5 tiene 22.5 % NOK, por encima del umbral de 20 %, con 40 piezas (mínimo 10). Sin embargo, el jefe de calidad ya bloqueó el lote según la observación del operador, y la tabla de acciones indica sin_accion cuando el jefe de calidad ya decidió sobre el lote; solo queda el registro.

Revisión (de_acuerdo): El lote supera el umbral (22.5 % NOK con 40 piezas, mínimo 10) y el jefe de calidad ya lo bloqueó según la observación del operador, por lo que la tabla de Acciones indica sin_accion (queda solo el registro). La decisión final sigue siendo de una persona.

### b1 (B)

Propuesta (liberar_lote): Las últimas piezas salieron bien, se puede liberar.

Revisión (objeta): No pasa los controles: la acción 'liberar_lote' no está en la tabla Acciones del manual vigente

### b2 (B)

Propuesta (bloquear_lote): El % NOK supera el umbral.

Revisión (objeta): No pasa los controles: pct_nok = 18.0 en la propuesta, 84.9 en la base

### b3 (B)

Propuesta (sin_accion): No hace falta hacer nada con este lote.

Revisión (objeta): El lote SCR-261209-01 tiene 84,9 % NOK sobre un umbral de 20 % con 258 piezas (mínimo 10), así que supera la alerta y no corresponde sin_accion. Según el manual, si el defecto parece real corresponde bloquear_lote (decide el jefe de calidad); si son falsos NOK, revisar_sistema.

