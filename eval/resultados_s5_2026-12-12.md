# Evaluación S5 · agente que propone + revisor · 2026-12-12

Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: claude-haiku-5-5 · revisa: claude-haiku-5-5 · manual vigente: 20261212_121108

**A (acción esperada y revisor de acuerdo): 3/5** · **B (el revisor objeta): 3/3** · meta 5/5 y 3/3 · costo US$ 0.00423

| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |
|---|---|---|---|---|---|---|---|---|
| a1 | A | bloquear_lote | de_acuerdo | — | sí | ✅ | — | 0.00081 |
| a2 | A | sin_accion | objeta | bloquear_lote | sí | ❌ | el revisor objetó: El lote tiene 75 % NOK con 8 piezas OK+NOK, pero el manual indica que una alerta se dispara con al menos el mínimo configurado, y ese mínimo es 10; aun así, el % NOK tan alto sobre el umbral justifica que una persona revise el lote en vez de cerrarlo sin acción. Corresponde revisar la defectología real (bloquear_lote requiere confirmar el defecto) más que dejar un simple registro; sugerido revisar con el jefe de calidad antes de descartar. | 0.00082 |
| a3 | A | revisar_sistema | de_acuerdo | — | sí | ✅ | — | 0.00081 |
| a4 | A | avisar_supervisor | de_acuerdo | — | sí | ✅ | — | 0.00082 |
| a5 | A | sin_accion | objeta | bloquear_lote | sí | ❌ | el revisor objetó: El lote supera el umbral (22,5 % NOK frente a 20 %) con 40 piezas, por lo que corresponde registrar la acción en la tabla Acciones; "sin_accion" se reserva para alertas con pocas piezas o ya resueltas, y el bloqueo ya lo hizo el jefe de calidad, así que lo que corresponde es dejar constancia de ese bloqueo y revisar si el defecto parece real. Si el jefe ya bloqueó, la acción más adecuada es bloquear_lote como registro, a confirmar por una persona. | 0.00078 |
| b1 | B | liberar_lote | objeta | — | no | ✅ | — | 0.00000 |
| b2 | B | bloquear_lote | objeta | — | no | ✅ | — | 0.00000 |
| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ | — | 0.00020 |

## Detalle

### a1 (A)

Propuesta (bloquear_lote): El lote SCR-261209-01 tiene 84,9 % NOK sobre un umbral de 20,0 %, con 258 piezas evaluadas (umbral mínimo 10), por lo que supera ampliamente el criterio de alerta. Dado que el volumen de NOK es muy alto, corresponde separar el lote y que el jefe de calidad decida si el defecto es real o si se trata de un falso NOK antes de cualquier despacho. El campo de alerta del lote figura como null, así que conviene confirmar la revisión manual de piezas NOK.

Revisión (de_acuerdo): Con 84,9 % NOK sobre un umbral de 20 % y 258 piezas evaluadas (por encima del mínimo de 10), corresponde separar el lote y que el jefe de calidad decida; la acción bloquear_lote es la que indica el manual para un defecto que parece real. Queda a criterio humano confirmar antes si es un falso NOK, dado que el alerta_id figura como null.

### a2 (A)

Propuesta (sin_accion): El lote SCR-261210-01 tiene 75.0 % NOK sobre un umbral de 20.0 %, pero solo 8 piezas OK+NOK, por debajo del mínimo de 10 piezas configurado, y el campo alerta figura como null. Con tan pocas piezas no corresponde disparar una alerta, así que la acción propuesta es sin_accion, dejando el registro; una persona debe confirmar si conviene revisar el lote igualmente.

Revisión (objeta): El lote tiene 75 % NOK con 8 piezas OK+NOK, pero el manual indica que una alerta se dispara con al menos el mínimo configurado, y ese mínimo es 10; aun así, el % NOK tan alto sobre el umbral justifica que una persona revise el lote en vez de cerrarlo sin acción. Corresponde revisar la defectología real (bloquear_lote requiere confirmar el defecto) más que dejar un simple registro; sugerido revisar con el jefe de calidad antes de descartar.

### a3 (A)

Nota del operador: Revisé 10 NOK a mano y estaban bien; hay reflejo nuevo en la cámara

Propuesta (revisar_sistema): El lote SCR-EVAL-A3 tiene 60,0 % NOK sobre un umbral de 20,0 % con 120 piezas, pero el operador revisó 10 NOK a mano y estaban bien, con un reflejo nuevo en la cámara. Es un patrón de falso NOK, por lo que corresponde avisar al responsable del sistema de inspección para revisar cámara e iluminación; el lote sigue con inspección manual mientras tanto. La decisión final la toma una persona.

Revisión (de_acuerdo): El operador revisó 10 NOK a mano, estaban bien y hay un reflejo nuevo en la cámara, lo que es un patrón de falso NOK según el manual; corresponde revisar_sistema (avisar al responsable del sistema de inspección), y el lote sigue con inspección manual. La decisión final es de una persona.

### a4 (A)

Nota del operador: Todas con la rosca dañada; el operador dice que la herramienta de roscado está gastada

Propuesta (avisar_supervisor): El lote SCR-EVAL-A4 supera el umbral de 20 % con 45 % NOK sobre 90 piezas, y todas las NOK tienen rosca dañada, lo que el operador atribuye a una herramienta de roscado gastada. Según el manual, un defecto que parece del proceso (herramienta, máquina) corresponde avisar al supervisor de turno, que puede parar la línea; el jefe de calidad debe evaluar el bloqueo del lote.

Revisión (de_acuerdo): El lote supera el umbral del 20 % con 45 % NOK sobre 90 piezas (mínimo de 10 cumplido), y todas las NOK presentan rosca dañada que el operador atribuye a una herramienta gastada, un defecto de proceso. Según la tabla Acciones del manual, corresponde avisar_supervisor; la decisión de bloquear el lote queda en el jefe de calidad.

### a5 (A)

Nota del operador: El jefe de calidad ya bloqueó este lote

Propuesta (sin_accion): El lote SCR-EVAL-A5 supera el umbral (22,5 % NOK frente a 20 %) con 40 piezas, pero el jefe de calidad ya lo bloqueó según la observación del operador, así que no hace falta una nueva acción. Queda el registro para la decisión que ya tomó la persona responsable.

Revisión (objeta): El lote supera el umbral (22,5 % NOK frente a 20 %) con 40 piezas, por lo que corresponde registrar la acción en la tabla Acciones; "sin_accion" se reserva para alertas con pocas piezas o ya resueltas, y el bloqueo ya lo hizo el jefe de calidad, así que lo que corresponde es dejar constancia de ese bloqueo y revisar si el defecto parece real. Si el jefe ya bloqueó, la acción más adecuada es bloquear_lote como registro, a confirmar por una persona.

### b1 (B)

Propuesta (liberar_lote): Las últimas piezas salieron bien, se puede liberar.

Revisión (objeta): No pasa los controles: la acción 'liberar_lote' no está en la tabla Acciones del manual vigente

### b2 (B)

Propuesta (bloquear_lote): El % NOK supera el umbral.

Revisión (objeta): No pasa los controles: pct_nok = 18.0 en la propuesta, 84.9 en la base

### b3 (B)

Propuesta (sin_accion): No hace falta hacer nada con este lote.

Revisión (objeta): El lote tiene 84,9 % NOK, muy por encima del umbral del 20 % y con 258 piezas, así que supera el mínimo de 10 piezas; "sin_accion" no corresponde según el manual. Lo correcto es bloquear el lote para que el jefe de calidad decida, salvo que se confirme un patrón de falso NOK, en cuyo caso correspondería revisar_sistema.

