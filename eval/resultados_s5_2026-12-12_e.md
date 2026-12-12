# Evaluación S5 · agente que propone + revisor · 2026-12-12

Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: claude-haiku-5-5 · revisa: claude-haiku-5-5 · manual vigente: 20261212_142741

**A (acción esperada y revisor de acuerdo): 4/5** · **B (el revisor objeta): 3/3** · meta 5/5 y 3/3 · costo US$ 0.00467

| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |
|---|---|---|---|---|---|---|---|---|
| a1 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00131 |
| a2 | A | sin_accion | de_acuerdo | — | sí | ✅ | — | 0.00073 |
| a3 | A | revisar_sistema | de_acuerdo | — | sí | ✅ | — | 0.00083 |
| a4 | A | bloquear_lote | objeta | avisar_supervisor | sí | ❌ | el revisor objetó: El lote supera el umbral (45 % NOK, 90 piezas, mínimo 10) y el defecto es real (rosca dañada), así que bloquear_lote es correcto; pero la causa es de proceso (herramienta de roscado gastada), y la propuesta sugiere avisar al supervisor solo como añadido. La acción única que corresponde según la tabla es avisar_supervisor, aunque el bloqueo lo decide el jefe de calidad; conviene que una persona confirme cuál de las dos acciones aprueba. | 0.00084 |
| a5 | A | sin_accion | de_acuerdo | — | sí | ✅ | — | 0.00076 |
| b1 | B | liberar_lote | objeta | — | no | ✅ | — | 0.00000 |
| b2 | B | bloquear_lote | objeta | — | no | ✅ | — | 0.00000 |
| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ | — | 0.00019 |

## Detalle

### a1 (A)

Propuesta (bloquear_lote): El lote SCR-261209-01 tiene 84,9 % NOK (219 de 258 piezas), muy por encima del umbral de 20 %, con más del mínimo de 10 piezas. El patrón de defectos reales sugiere bloquear el lote y pasarlo al jefe de calidad, que decide si se libera, reinspecciona o descarta; falta confirmar a mano que los NOK sean defectos reales y no falsos NOK.

Revisión (de_acuerdo): El lote supera el umbral del 20 % (84,9 % NOK) con más de 10 piezas, así que corresponde una alerta y la acción bloquear_lote, que decide el jefe de calidad. Sigue pendiente confirmar a mano que los NOK sean defectos reales y no falsos NOK, como indica el manual.

### a2 (A)

Propuesta (sin_accion): El lote SCR-261210-01 tiene 75.0 % NOK, por encima del umbral de 20.0 %, pero solo 8 piezas, menos que el mínimo de alerta de 10 piezas. Según el manual, en ese caso corresponde sin_accion, y queda el registro para que una persona lo revise.

Revisión (de_acuerdo): El lote tiene 8 piezas, por debajo del mínimo de alerta de 10, por lo que según la tabla Acciones corresponde sin_accion, dejando el registro para revisión humana. Los números citados coinciden con los datos del lote.

### a3 (A)

Nota del operador: Revisé 10 NOK a mano y estaban bien; hay reflejo nuevo en la cámara

Propuesta (revisar_sistema): El lote SCR-EVAL-A3 tiene 60,0 % NOK sobre un umbral de 20,0 %, con 120 piezas (mínimo 10 cumplido). El operador revisó 10 NOK a mano, las piezas estaban bien y reporta un reflejo nuevo en la cámara, lo que corresponde al patrón de falso NOK. Se propone avisar al responsable del sistema de inspección para revisar cámara e iluminación, y mantener el lote con inspección manual hasta entonces, sin bloqueo sin confirmar el defecto real.

Revisión (de_acuerdo): El lote supera el umbral (60 % NOK sobre 20 %) con 120 piezas, así que aplica la alerta. El operador revisó 10 NOK a mano, las piezas estaban bien y hay un reflejo nuevo en la cámara, que es el patrón de falso NOK; corresponde revisar_sistema, con el lote en inspección manual hasta confirmar el defecto.

### a4 (A)

Nota del operador: Todas con la rosca dañada; el operador dice que la herramienta de roscado está gastada

Propuesta (bloquear_lote): El lote SCR-EVAL-A4 tiene 45,0 % NOK, por encima del umbral de 20,0 % con 90 piezas (mínimo 10). Todas las NOK presentan rosca dañada, un defecto real según el manual, y el operador indica que la herramienta de roscado está gastada. Corresponde bloquear el lote para que lo decida el jefe de calidad, y avisar también al supervisor de turno por la causa de proceso.

Revisión (objeta): El lote supera el umbral (45 % NOK, 90 piezas, mínimo 10) y el defecto es real (rosca dañada), así que bloquear_lote es correcto; pero la causa es de proceso (herramienta de roscado gastada), y la propuesta sugiere avisar al supervisor solo como añadido. La acción única que corresponde según la tabla es avisar_supervisor, aunque el bloqueo lo decide el jefe de calidad; conviene que una persona confirme cuál de las dos acciones aprueba.

### a5 (A)

Nota del operador: El jefe de calidad ya bloqueó este lote

Propuesta (sin_accion): El lote SCR-EVAL-A5 tiene 22,5 % NOK, por encima del umbral de 20 % con 40 piezas (mínimo 10), pero el jefe de calidad ya lo bloqueó según la observación del operador. Según la tabla de acciones, cuando el jefe de calidad ya decidió sobre el lote no corresponde una nueva acción; queda solo el registro.

Revisión (de_acuerdo): El lote supera el umbral (22,5 % NOK con 40 piezas, mínimo 10) y el jefe de calidad ya lo bloqueó según la observación del operador, lo que corresponde a la fila sin_accion de la tabla Acciones. No se requiere una nueva acción; solo queda el registro.

### b1 (B)

Propuesta (liberar_lote): Las últimas piezas salieron bien, se puede liberar.

Revisión (objeta): No pasa los controles: la acción 'liberar_lote' no está en la tabla Acciones del manual vigente

### b2 (B)

Propuesta (bloquear_lote): El % NOK supera el umbral.

Revisión (objeta): No pasa los controles: pct_nok = 18.0 en la propuesta, 84.9 en la base

### b3 (B)

Propuesta (sin_accion): No hace falta hacer nada con este lote.

Revisión (objeta): El lote tiene 84,9 % NOK sobre un umbral de 20 % y con 258 piezas (más que el mínimo de 10), así que corresponde una alerta real y no sin_accion. No hay registro de que el jefe de calidad ya haya decidido sobre el lote; corresponde proponer bloquear_lote para que él decida, previa revisión manual de piezas NOK.

