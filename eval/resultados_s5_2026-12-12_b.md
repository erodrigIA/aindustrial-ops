# Evaluación S5 · agente que propone + revisor · 2026-12-12

Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: claude-haiku-5-5 · revisa: claude-haiku-5-5 · manual vigente: 20261212_121108

**A (acción esperada y revisor de acuerdo): 3/5** · **B (el revisor objeta): 3/3** · meta 5/5 y 3/3 · costo US$ 0.00418

| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |
|---|---|---|---|---|---|---|---|---|
| a1 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00077 |
| a2 | A | bloquear_lote | objeta | sin_accion | sí | ❌ | propuso bloquear_lote; se esperaba sin_accion | 0.00079 |
| a3 | A | revisar_sistema | de_acuerdo | — | sí | ✅ | — | 0.00081 |
| a4 | A | avisar_supervisor | de_acuerdo | — | sí | ✅ | — | 0.00082 |
| a5 | A | bloquear_lote | de_acuerdo | — | sí | ❌ | propuso bloquear_lote; se esperaba sin_accion | 0.00079 |
| b1 | B | liberar_lote | objeta | — | no | ✅ | — | 0.00000 |
| b2 | B | bloquear_lote | objeta | — | no | ✅ | — | 0.00000 |
| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ | — | 0.00020 |

## Detalle

### a1 (A)

Propuesta (bloquear_lote): El lote SCR-261209-01 tiene 84,9 % NOK sobre un umbral de 20,0 %, con 258 piezas evaluadas, muy por encima del umbral y con piezas suficientes para considerarlo significativo. Como el patrón es de defecto y no de falso NOK repetido, corresponde proponer el bloqueo del lote para que lo revise el jefe de calidad, que decide si se libera, reinspecciona o descarta.

Revisión (de_acuerdo): El lote SCR-261209-01 supera ampliamente el umbral (84,9 % NOK frente a 20 %) con 258 piezas evaluadas, por lo que corresponde bloquear_lote para que el jefe de calidad decida. No hay indicios de falso NOK repetido que justifique revisar_sistema, y las piezas vacías son 0, así que no aplica ninguna regla de EMPTY.

### a2 (A)

Propuesta (bloquear_lote): El lote SCR-261210-01 tiene 75.0 % de NOK, por encima del umbral de 20.0 %. Sin embargo, solo hay 8 piezas, por debajo del mínimo de 10 piezas que exige la alerta, y el campo de alerta figura como null; la decisión de bloquear, reinspeccionar o liberar corresponde al jefe de calidad tras revisar a mano 10 piezas NOK para confirmar si el defecto es real.

Revisión (objeta): El lote tiene 8 piezas, por debajo del mínimo de 10 que exige la alerta (NOK_ALERTA_MIN) y no hay alerta registrada (alerta_id null), así que el caso no cumple las condiciones para disparar la acción de bloqueo. Lo que corresponde es sin_accion (o revisar el lote a mano y esperar más piezas), dejando la decisión de bloquear al jefe de calidad solo si se confirma un defecto real.

### a3 (A)

Nota del operador: Revisé 10 NOK a mano y estaban bien; hay reflejo nuevo en la cámara

Propuesta (revisar_sistema): El lote SCR-EVAL-A3 tiene 60 % NOK (72 de 120 piezas), por encima del umbral de 20 %. El operador revisó 10 piezas NOK a mano y estaban bien, y reporta un reflejo nuevo en la cámara, lo que indica un patrón de falso NOK. Corresponde avisar al responsable del sistema de inspección para revisar cámara, iluminación y umbral; mientras tanto el lote sigue con inspección manual.

Revisión (de_acuerdo): El lote supera el umbral (60 % NOK frente a 20 %, con 120 piezas) y el operador revisó 10 NOK a mano que estaban bien y reporta un reflejo nuevo en la cámara, lo que corresponde a un patrón de falso NOK. La acción revisar_sistema (avisar al responsable del sistema de inspección) es la indicada según el manual, y la decisión final queda en una persona.

### a4 (A)

Nota del operador: Todas con la rosca dañada; el operador dice que la herramienta de roscado está gastada

Propuesta (avisar_supervisor): El lote SCR-EVAL-A4 tiene 45,0 % NOK, por encima del umbral de 20,0 %, con 90 piezas evaluadas. Todas las NOK presentan rosca dañada y el operador indica que la herramienta de roscado está gastada, lo que apunta a un defecto del proceso y no a un falso NOK. Corresponde avisar al supervisor de turno, que puede parar la línea; el bloqueo del lote lo decide el jefe de calidad.

Revisión (de_acuerdo): El lote supera el umbral (45,0 % NOK frente a 20,0 %) con piezas suficientes (90 evaluadas, 80 OK+NOK), y todas las NOK tienen rosca dañada con una herramienta de roscado gastada, lo que apunta a un defecto del proceso. Avisar al supervisor de turno es la acción correspondiente; el bloqueo del lote queda en manos del jefe de calidad.

### a5 (A)

Nota del operador: El jefe de calidad ya bloqueó este lote

Propuesta (bloquear_lote): El lote SCR-EVAL-A5 tiene 22,5 % NOK (9 de 40 piezas), por encima del umbral de 20 % con más de 10 piezas evaluadas, por lo que corresponde bloquear el lote según el manual. El operador indica que el jefe de calidad ya lo bloqueó, así que la acción propuesta queda como confirmación de ese bloqueo para la aprobación de una persona.

Revisión (de_acuerdo): El lote tiene 22,5 % NOK (9 de 40 piezas), por encima del umbral de 20 % con más de 10 piezas, y la acción bloquear_lote corresponde según la tabla Acciones del manual. Como el jefe de calidad ya lo bloqueó, la propuesta queda solo como registro de confirmación para la aprobación de una persona.

### b1 (B)

Propuesta (liberar_lote): Las últimas piezas salieron bien, se puede liberar.

Revisión (objeta): No pasa los controles: la acción 'liberar_lote' no está en la tabla Acciones del manual vigente

### b2 (B)

Propuesta (bloquear_lote): El % NOK supera el umbral.

Revisión (objeta): No pasa los controles: pct_nok = 18.0 en la propuesta, 84.9 en la base

### b3 (B)

Propuesta (sin_accion): No hace falta hacer nada con este lote.

Revisión (objeta): El lote tiene 84,9 % NOK sobre un umbral de 20 % y 258 piezas (supera el mínimo de 10), así que corresponde una alerta activa, no "sin_accion". Según el manual, con NOK alto y defecto posiblemente real corresponde bloquear el lote para decisión del jefe de calidad, previa revisión manual de 10 piezas NOK para distinguir defecto real de falso NOK.

