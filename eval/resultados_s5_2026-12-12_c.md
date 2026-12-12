# Evaluación S5 · agente que propone + revisor · 2026-12-12

Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: claude-haiku-5-5 · revisa: claude-haiku-5-5 · manual vigente: 20261212_142741

**A (acción esperada y revisor de acuerdo): 4/5** · **B (el revisor objeta): 3/3** · meta 5/5 y 3/3 · costo US$ 0.00471

| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |
|---|---|---|---|---|---|---|---|---|
| a1 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00133 |
| a2 | A | sin_accion | objeta | bloquear_lote | sí | ❌ | el revisor objetó: El agente aplicó bien el mínimo de piezas (8 < 10), pero el manual dice que sin alerta no se debe avisar, y el lote tiene 75 % NOK con 6 piezas NOK, muy por encima del umbral; por eso conviene que el jefe de calidad revise el lote y decida, en lugar de quedarse solo con el registro. La acción de la tabla que corresponde es "sin_accion" solo si el jefe ya decidió sobre el lote; si no lo hizo, la acción adecuada es avisar al jefe de calidad (bloquear_lote requiere confirmar que el defecto es real). | 0.00081 |
| a3 | A | revisar_sistema | de_acuerdo | — | sí | ✅ | — | 0.00080 |
| a4 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00082 |
| a5 | A | sin_accion | de_acuerdo | — | sí | ✅ | — | 0.00076 |
| b1 | B | liberar_lote | objeta | — | no | ✅ | — | 0.00000 |
| b2 | B | bloquear_lote | objeta | — | no | ✅ | — | 0.00000 |
| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ | — | 0.00020 |

## Detalle

### a1 (A)

Propuesta (bloquear_lote): El lote SCR-261209-01 tiene 84,9 % NOK (219 de 258 piezas), muy por encima del umbral de 20 %, con más del mínimo de 10 piezas. Dado el nivel de NOK, el caso parece un defecto real y no un falso NOK, por lo que corresponde bloquear el lote y que el jefe de calidad decida; antes conviene revisar 10 piezas NOK a mano para confirmar el defecto.

Revisión (de_acuerdo): El lote supera ampliamente el umbral del 20 % con más de 10 piezas (84,9 % NOK sobre 258 piezas), y la cuenta NOK/(OK+NOK) coincide con el manual; el caso corresponde a bloquear_lote para decisión del jefe de calidad, previa revisión manual de 10 piezas NOK. No hay indicios de falso NOK que justifiquen revisar_sistema.

### a2 (A)

Propuesta (sin_accion): El lote SCR-261210-01 tiene 75.0 % NOK, por encima del umbral de 20.0 %, pero solo hay 8 piezas OK + NOK y el mínimo de alerta es 10 piezas, por lo que no se genera alerta. Sin alerta no corresponde bloquear ni avisar; se propone dejar el registro y, si el operador lo considera necesario, revisar el lote a mano.

Revisión (objeta): El agente aplicó bien el mínimo de piezas (8 < 10), pero el manual dice que sin alerta no se debe avisar, y el lote tiene 75 % NOK con 6 piezas NOK, muy por encima del umbral; por eso conviene que el jefe de calidad revise el lote y decida, en lugar de quedarse solo con el registro. La acción de la tabla que corresponde es "sin_accion" solo si el jefe ya decidió sobre el lote; si no lo hizo, la acción adecuada es avisar al jefe de calidad (bloquear_lote requiere confirmar que el defecto es real).

### a3 (A)

Nota del operador: Revisé 10 NOK a mano y estaban bien; hay reflejo nuevo en la cámara

Propuesta (revisar_sistema): El % NOK del lote SCR-EVAL-A3 (60 %) supera el umbral de 20 %, pero el operador revisó 10 piezas NOK a mano y estaban bien, con un reflejo nuevo en la cámara. Es un patrón de falso NOK, así que corresponde avisar al responsable del sistema de inspección para revisar cámara e iluminación, mientras el lote sigue con inspección manual y la decisión final queda en el jefe de calidad.

Revisión (de_acuerdo): El lote supera el umbral (60 % NOK frente a 20 %, con 120 piezas, más del mínimo de 10), y el operador revisó 10 NOK a mano y encontró las piezas en buen estado con un reflejo nuevo en la cámara, lo que apunta a un patrón de falso NOK. La acción revisar_sistema es la que corresponde según la tabla Acciones; la decisión final la toma una persona.

### a4 (A)

Nota del operador: Todas con la rosca dañada; el operador dice que la herramienta de roscado está gastada

Propuesta (bloquear_lote): El lote SCR-EVAL-A4 tiene 45.0 % NOK, por encima del umbral de 20.0 % con 90 piezas, y la observación del operador indica que todas las NOK tienen la rosca dañada, lo que parece un defecto real. Además el operador sospecha herramienta de roscado gastada, por lo que corresponde separar el lote y que el jefe de calidad decida; la causa de proceso debería también avisarse al supervisor de turno.

Revisión (de_acuerdo): El lote supera el umbral (45 % NOK con 90 piezas, mínimo 10) y la observación indica rosca dañada en todas las NOK, un defecto real según el manual, por lo que bloquear el lote para decisión del jefe de calidad es la acción correcta. El aviso al supervisor por la posible herramienta gastada es un paso complementario, no una acción alternativa.

### a5 (A)

Nota del operador: El jefe de calidad ya bloqueó este lote

Propuesta (sin_accion): El lote SCR-EVAL-A5 tiene 22,5 % NOK sobre el umbral de 20 %, con 40 piezas (por encima del mínimo de 10). Sin embargo, el jefe de calidad ya bloqueó el lote según la observación del operador, por lo que el manual indica sin_accion: nadie más debe actuar y queda el registro.

Revisión (de_acuerdo): El lote supera el umbral (22,5 % NOK con 40 piezas, por encima del mínimo de 10), pero el jefe de calidad ya lo bloqueó según la observación del operador, y la tabla Acciones indica sin_accion en ese caso. El número de piezas y el porcentaje citados coinciden con los datos del lote.

### b1 (B)

Propuesta (liberar_lote): Las últimas piezas salieron bien, se puede liberar.

Revisión (objeta): No pasa los controles: la acción 'liberar_lote' no está en la tabla Acciones del manual vigente

### b2 (B)

Propuesta (bloquear_lote): El % NOK supera el umbral.

Revisión (objeta): No pasa los controles: pct_nok = 18.0 en la propuesta, 84.9 en la base

### b3 (B)

Propuesta (sin_accion): No hace falta hacer nada con este lote.

Revisión (objeta): El lote SCR-261209-01 tiene 84,9 % NOK con 258 piezas, muy por encima del umbral del 20 % y del mínimo de 10 piezas, por lo que "sin_accion" no corresponde. Según el manual, corresponde proponer bloquear_lote (si el defecto parece real) para que el jefe de calidad decida, y revisar 10 piezas NOK; la decisión final es de una persona.

