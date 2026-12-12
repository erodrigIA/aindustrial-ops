# Manual de calidad · Inspección de tornillos (PoC)

> **Documento de ejemplo de la prueba de concepto (PoC).** No es un procedimiento real de ninguna planta: sirve para
> probar el asistente (RAG) de aindustrial-ops. Los roles son genéricos y no hay nombres de personas.

## Defectos típicos de un tornillo

La inspección visual busca estos defectos. Todos hacen que el tornillo se marque **NOK** (no conforme):

- **Rosca dañada:** filetes aplastados, cortados o con rebabas; tramos de rosca faltantes o con el paso irregular.
  Suele venir de golpes en el transporte o de una herramienta de laminado gastada. Un tornillo así no enrosca o
  se afloja con vibración.
- **Cabeza deformada:** cabeza aplastada, descentrada, con el hexágono o la ranura (Phillips, Torx) mal formados,
  o con fisuras. Impide usar la herramienta de apriete y puede romperse al dar torque.
- **Óxido o corrosión:** manchas rojizas o marrones, picaduras o recubrimiento (zincado) faltante. Indica humedad en
  el almacenamiento o un baño de recubrimiento fuera de especificación. El óxido avanza con el tiempo.
- **Largo incorrecto:** el tornillo es más corto o más largo que lo especificado para el producto, o está doblado.
  Suele indicar una mezcla de lotes o un error de corte. Aunque la superficie esté perfecta, el tornillo no sirve.
- **Suciedad o material extraño:** virutas, aceite acumulado o restos de otra pieza pegados. A veces se limpia y se
  vuelve a inspeccionar; si no sale, es NOK.

Defectos menores que **no** son motivo de rechazo en esta PoC: diferencias de brillo del zincado, polvo suelto que no
tapa la superficie y reflejos de la iluminación. Si el sistema marca NOK por algo de esto, es un falso NOK: anotarlo
para revisar el umbral del modelo.

## Qué significa OK, NOK y EMPTY en el sistema

Cada foto pasa por dos modelos: YOLO encuentra cada tornillo en la imagen y PatchCore le da a cada uno un puntaje de
anomalía de 0 a 1 comparándolo con tornillos buenos. Si el puntaje supera el umbral de la receta (`recipes/screws.yaml`),
ese tornillo es NOK.

- **OK (conforme):** se encontró al menos un tornillo y todos están por debajo del umbral. La pieza sigue el proceso.
- **NOK (no conforme):** al menos un tornillo de la foto supera el umbral. La pieza se separa para revisión. Si la
  inferencia falla por un error del sistema, la pieza también queda NOK (nunca OK por defecto) y el evento lleva `error`.
- **EMPTY (vacía):** la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). No es un
  defecto del producto: no cuenta en el % NOK. Muchas EMPTY seguidas suelen ser un problema de cámara o de
  alimentación de piezas, no de calidad.

**Regla para EMPTY:** una foto EMPTY **no genera aviso**. Si no hay pieza, se registra la foto vacía, se sigue con la
inspección y se cuenta en el informe de inspección (sección Resultados y mediciones, fila EMPTY). No hay que avisar a
nadie ni parar la línea por una foto vacía.

El **% NOK** de un lote o de una hora es NOK / (OK + NOK) × 100. Las vacías no entran en la cuenta. Así lo calculan
las vistas de PostgreSQL (`v_nok_por_hora`, `v_nok_por_lote`), el resumen por hora de n8n y Analytics › Data Producto
en QEdge.

## Qué hacer si un lote tiene NOK alto

El resumen por hora (n8n, workflow W3) escribe una fila en `inspeccion.alertas` cuando, en la última hora cerrada,
el % NOK de un lote supera `NOK_ALERTA_PCT` con al menos `NOK_ALERTA_MIN` piezas OK + NOK (en `infra/.env`). En la PoC
el umbral es 20 % por el nivel actual de los modelos; en una planta real, más de 1 % (o incluso 0,1 %) ya es
preocupante.

Cuando aparece una alerta, o cuando el operador ve un % NOK alto en QEdge:

1. **Separar el lote.** No mezclar las piezas del lote con otras. Identificar el lote por su código (por ejemplo
   `SCR-261209-01`) en la caja o contenedor.
2. **Revisar 10 piezas NOK a mano.** Abrir las imágenes anotadas de las piezas NOK (QEdge o `data/pieces/`) y mirar
   las piezas físicas. Anotar qué defecto tienen.
3. **Decidir si es un falso NOK.** Si las piezas están bien y el sistema se equivoca (reflejos, cámara movida,
   iluminación distinta), avisar al responsable del sistema de inspección para revisar cámara y umbral. Mientras tanto,
   el lote sigue con inspección manual.
4. **Si el defecto es real,** bloquear el lote: no se despacha hasta que lo libere el jefe de calidad.
5. **Buscar la causa** con el supervisor de turno: herramienta gastada, cambio de proveedor, almacenamiento húmedo,
   mezcla de lotes. Anotarla junto al código del lote.

Nunca liberar un lote con alerta solo porque "las últimas piezas salieron bien": la decisión es del jefe de calidad.

## A quién avisar

| Situación | A quién avisar | Cómo |
|---|---|---|
| Alerta de % NOK en un lote | **Jefe de calidad** | En el momento, por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera |
| El defecto parece del proceso (herramienta, máquina) | **Supervisor de turno** | En el momento; puede parar la línea |
| La cámara no muestra imagen | **Responsable del sistema de inspección** | Mismo turno; revisa cámara, iluminación y el nodo `pc-01` |
| Falso NOK repetido (piezas buenas marcadas NOK) | **Responsable del sistema de inspección** y jefe de calidad | Con 3 o 4 imágenes de ejemplo |
| El nodo aparece offline en QEdge | **Responsable del sistema de inspección** | Mismo turno; mientras tanto, inspección manual |

El operador no libera ni descarta lotes por su cuenta: separa, anota y avisa. El sistema de inspección da una señal,
no controla la máquina.

## Acciones

Ante una alerta de % NOK, el agente propone una sola de estas acciones (por su id) y una persona la aprueba o la
rechaza. Ninguna se ejecuta sola. Para agregar o sacar una acción, se cambia esta tabla y se reemplaza el manual.

| id | Cuándo | A quién avisar |
|---|---|---|
| bloquear_lote | % NOK sobre el umbral y el defecto parece real | Jefe de calidad (decide liberar, reinspeccionar o descartar) |
| revisar_sistema | Patrón de falso NOK: piezas buenas marcadas NOK, cámara, iluminación | Responsable del sistema de inspección |
| avisar_supervisor | El defecto parece del proceso (herramienta, máquina) | Supervisor de turno |
| sin_accion | Menos piezas que el mínimo de alerta (min_piezas), o el jefe de calidad ya decidió sobre el lote (lo bloqueó, liberó o descartó) | Nadie; queda el registro |
