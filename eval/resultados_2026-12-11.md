# Evaluación del RAG · 2026-12-11

Modelo `claude-haiku-5-5` · k = 3 · preguntas `eval/preguntas_s4.yaml` · `tools/evaluar.py`

**Acierto total: 20/20 = 100.0 %** (meta 80 %: cumplida)

| Grupo | Aciertos | % |
|---|---|---|
| formato | 8/8 | 100.0 % |
| manual | 6/6 | 100.0 % |
| proyecto | 3/3 | 100.0 % |
| no_esta | 3/3 | 100.0 % |

Tokens: entrada 73324, salida 4750, caché 18100 · costo total US$ 0.00989

## Por pregunta

| Id | Grupo | Acierto | Búsqueda trae la fuente | Fuentes citadas | Motivo | Tokens (ent/sal) | Costo US$ |
|---|---|---|---|---|---|---|---|
| f1 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3579/379 | 0.00056 |
| f2 | formato | ✅ | sí | docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales | — | 3578/627 | 0.00068 |
| f3 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3860/120 | 0.00046 |
| f4 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 3812/145 | 0.00046 |
| f5 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 4000/186 | 0.00050 |
| f6 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3581/203 | 0.00047 |
| f7 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 3 · Eventos | — | 3123/314 | 0.00048 |
| f8 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones | — | 3578/342 | 0.00054 |
| m1 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3225/523 | 0.00059 |
| m2 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3237/153 | 0.00041 |
| m3 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3156/195 | 0.00042 |
| m4 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3673/279 | 0.00052 |
| m5 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo | — | 3656/398 | 0.00057 |
| m6 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3747/226 | 0.00050 |
| p1 | proyecto | ✅ | sí | verify/S3.md · Resultado | — | 4686/160 | 0.00056 |
| p2 | proyecto | ✅ | solo el archivo | plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada<br>docs/calidad/formato_informe.md · Sección 3 · Eventos | — | 2490/343 | 0.00043 |
| p3 | proyecto | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3388/127 | 0.00041 |
| n1 | no_esta | ✅ | — | — | — | 4454/10 | 0.00046 |
| n2 | no_esta | ✅ | — | — | — | 3547/10 | 0.00037 |
| n3 | no_esta | ✅ | — | — | — | 4954/10 | 0.00051 |

## Respuestas

### f1 · ¿Cuántas secciones tiene el informe de inspección y cuáles son?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

El informe tiene **5 secciones**, siempre en este orden: Empieza con un **encabezado** y un **resumen**, y sigue con **5 secciones**:

1. **Datos generales:** qué se inspeccionó, cuándo, y de qué equipos, cámara y sensores salen los datos.
2. **Resultados y mediciones:** piezas analizadas, OK, NOK, EMPTY, % OK y % NOK, % NOK por hora, y temperatura y humedad del período.
3. **Eventos:** alertas de NOK alto y caídas de equipos.
4. **Diagnóstico:** qué pasó y posibles causas, con fuentes citadas.
5. **Recomendaciones:** qué hacer según el manual de calidad y a quién avisar.

### f2 · ¿Qué datos lleva la sección Datos generales del informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

La sección 1 (Datos generales) lleva:

- **Fecha y período:** fecha del informe y período cubierto (desde, hasta). Pedido del usuario; si es un lote, `desde` y `hasta` de la vista `inspeccion.v_nok_por_lote`.
- **Producto:** Campo `model.product` del evento de cada pieza (`inspeccion.piezas.evento`), que viene de la receta `recipes/screws.yaml`.
- **Lote:** Columna `lot` de `inspeccion.piezas`.
- **Tarea:** Siempre inspección de tornillos (inspección visual con YOLO + PatchCore).
- **Sesión o turno:** Columna `session_id` de `inspeccion.piezas`.
- **Nodo:** Equipo que hace la inspección: pc-01.
- **Cámara o fuente:** webcam (cámara en vivo), replay (imágenes grabadas que se repiten) o explorer (fotos elegidas a mano).
- **KNOT y sensor:** Gateway de campo con LTE (KNOT) y sensor de temperatura y humedad sim-th01 (simulado en la PoC).
- **Datos en GCP:** Si los datos del período están también en Google Cloud (BigQuery, tabla qedge.telemetry): sí o no.

### f3 · ¿En qué idioma se genera el informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo

El informe se genera en el idioma de la pantalla desde la que se pide (español o inglés, el mismo idioma de QEdge). Cambian los títulos, las etiquetas y el texto que redacta el modelo; los datos no cambian.

### f4 · ¿Cómo se calcula el % NOK en el informe de inspección?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar, docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones, docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema

El % NOK se calcula como NOK / (OK + NOK) × 100, redondeado a un decimal. Las EMPTY no cuentan porque no son un defecto del producto. Si no hubo ninguna pieza OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero.

### f5 · ¿De dónde salen la temperatura y la humedad del informe?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales

Las lecturas del sensor no están en el PostgreSQL de S3. El KNOT las manda por MQTT y quedan en BigQuery (tabla qedge.telemetry, mensajes de tipo data del dispositivo sim-th01, con temp y hum dentro del payload). Mínimo, máximo y promedio se calculan con SQL en BigQuery (MIN, MAX, AVG) para el período del informe.

### f6 · ¿Los números del informe los puede calcular o estimar el modelo de lenguaje?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

No, el modelo no los calcula ni los estima. Todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de alertas) salen siempre de una consulta SQL a la base (PostgreSQL de S3 o BigQuery). El modelo de lenguaje nunca inventa, redondea por su cuenta ni estima un número. Además, si la consulta no devuelve datos, el campo dice "sin datos" y no se completa a mano.

### f7 · ¿Cómo se cuentan las caídas de equipos o latidos perdidos en el informe?

Trozos buscados: docs/calidad/formato_informe.md · Sección 3 · Eventos, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números

Las caídas se cuentan así: se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando se pierden **3 latidos seguidos**, según el intervalo de latido **de cada equipo**: la caída se cuenta cuando entre dos latidos del mismo equipo pasan más de 3 × su intervalo.

Los umbrales son: Nodo **pc-01** | 30 s (`hb_s`, viene dentro de cada latido) | **90 s** sin latido; **KNOT** | 1 min | **3 min** sin latido.

La cuenta se hace por SQL (diferencia entre `ts` consecutivos con `lag`): en PostgreSQL para pc-01 y en BigQuery para el KNOT.

### f8 · ¿Qué tiene que incluir la sección Diagnóstico del informe?

Trozos buscados: docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales

La sección Diagnóstico tiene dos partes. Primero, qué pasó: resumen en pocas oraciones con los números de las secciones 2 y 3 (copiados de las consultas, sin cambiarlos). Segundo, posibles causas: según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido, largo incorrecto, suciedad) y las condiciones del período. Estas son hipótesis para revisar, no conclusiones.

Además, cada afirmación lleva su fuente citada (el manual, este formato o la tabla de donde sale el dato). Y si algo no está en la documentación ni en los datos, el Diagnóstico lo dice en vez de suponerlo.

### m1 · ¿Qué hago si un lote tiene NOK alto?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar, docs/calidad/formato_informe.md · Sección 3 · Eventos, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

Según el manual, los pasos son:

1. Separar el lote. No mezclar las piezas del lote con otras.
2. Revisar 10 piezas NOK a mano. Abrir las imágenes anotadas de las piezas NOK (QEdge o `data/pieces/`) y mirar las piezas físicas.
3. Decidir si es un falso NOK. Si las piezas están bien y el sistema se equivoca (reflejos, cámara movida, iluminación distinta), avisar al responsable del sistema de inspección para revisar cámara y umbral.
4. Si el defecto es real, bloquear el lote: no se despacha hasta que lo libere el jefe de calidad.
5. Buscar la causa con el supervisor de turno: herramienta gastada, cambio de proveedor, almacenamiento húmedo, mezcla de lotes. Anotarla junto al código del lote.

Para avisar, la alerta de % NOK va al jefe de calidad, en el momento, por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera. El operador no libera ni descarta lotes por su cuenta.

### m2 · ¿A quién tengo que avisar cuando aparece una alerta de % NOK en un lote?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar, docs/calidad/formato_informe.md · Sección 3 · Eventos, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

Cuando aparece una alerta de % NOK en un lote, hay que avisar al **jefe de calidad**, en el momento y por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera. El operador no libera ni descarta lotes por su cuenta: separa, anota y avisa.

### m3 · ¿Qué significa EMPTY y cuenta para el % NOK?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema, docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones, docs/calidad/formato_informe.md · Sección 3 · Eventos

EMPTY significa que la foto no tiene ningún tornillo. La foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). No es un defecto del producto: no cuenta en el % NOK. El % NOK de un lote o de una hora es NOK / (OK + NOK) × 100. Las vacías no entran en la cuenta.

### m4 · ¿Cuándo marca el sistema una pieza como NOK?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar, docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema, docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo

Una pieza se marca NOK cuando cada foto pasa por dos modelos: YOLO encuentra cada tornillo en la imagen y PatchCore le da a cada uno un puntaje de anomalía de 0 a 1 comparándolo con tornillos buenos. Si el puntaje supera el umbral de la receta (`recipes/screws.yaml`), ese tornillo es NOK.

En otras palabras, basta con que al menos un tornillo de la foto supere el umbral. Además, si la inferencia falla por un error del sistema, la pieza también queda NOK (nunca OK por defecto) y el evento lleva `error`.

### m5 · ¿Cuáles son los defectos típicos de un tornillo?

Trozos buscados: docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, verify/F0.md · Verificación F0 · pipeline y recetas / Automático / Manual / Resultado, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

Según el manual, los defectos típicos son:

- Todos hacen que el tornillo se marque **NOK** (no conforme).
- **Rosca dañada:** filetes aplastados, cortados o con rebabas; tramos de rosca faltantes o con el paso irregular.
- **Cabeza deformada:** cabeza aplastada, descentrada, con el hexágono o la ranura (Phillips, Torx) mal formados, o con fisuras.
- **Óxido o corrosión:** manchas rojizas o marrones, picaduras o recubrimiento (zincado) faltante.
- **Largo incorrecto:** el tornillo es más corto o más largo que lo especificado para el producto, o está doblado.
- **Suciedad o material extraño:** virutas, aceite acumulado o restos de otra pieza pegados.

### m6 · ¿Qué pasa si una foto sale EMPTY?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema, BACKLOG.md · Backlog · aindustrial-ops / Fases de S2 / S3 / S4 · pendientes (2026-12-10), verify/F0.md · Verificación F0 · pipeline y recetas / Automático / Manual / Resultado

EMPTY (vacía): la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). Una foto EMPTY no genera aviso. Se registra la foto vacía, se sigue con la inspección y se cuenta en el informe de inspección (sección Resultados y mediciones, fila EMPTY). No hay que avisar a nadie ni parar la línea por una foto vacía.

### p1 · ¿En qué puertos están PostgreSQL y n8n?

Trozos buscados: verify/S3.md · Verificación S3 · n8n + PostgreSQL, verify/S3.md · Resultado, plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada

PostgreSQL está en el puerto 5433 y n8n en el 5678. PostgreSQL se publica en 127.0.0.1:5433 (el 5432 del PC es del servicio PostgreSQL_For_Odoo). Dentro de Docker sigue en 5432. Para n8n, n8n abre en http://localhost:5678.

### p2 · ¿Qué hace el workflow W3 de n8n?

Trozos buscados: verify/S3.md · Verificación S3 · n8n + PostgreSQL, plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada, docs/calidad/formato_informe.md · Sección 3 · Eventos

W3 hace el resumen y la alerta de % NOK alto. W3 resumen + alerta corre sobre vistas por hora y por lote. Según el informe de calidad, la llena n8n, workflow W3, cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK.

### p3 · ¿Cuál es el umbral de alerta de % NOK en la PoC y por qué ese valor?

Trozos buscados: docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema, docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar, docs/calidad/formato_informe.md · Sección 3 · Eventos

En la PoC el umbral de alerta de % NOK es 20 %, y la razón que da la documentación es el nivel actual de los modelos: En la PoC el umbral es 20 % por el nivel actual de los modelos; en una planta real, más de 1 % (o incluso 0,1 %) ya es preocupante.

### n1 · ¿Cuál es el precio de un tornillo M6?

Trozos buscados: docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, verify/F0.md · Verificación F0 · pipeline y recetas / Automático / Manual / Resultado, PROJECT.md · Reglas / Estado

No está en la documentación.

### n2 · ¿Cuántos operarios trabajan en el turno de noche?

Trozos buscados: docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones

No está en la documentación.

### n3 · ¿Qué marca de acero compra la planta para fabricar los tornillos?

Trozos buscados: docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, docs/aindustrial_ops.md · aindustrial-ops · servicio de inspección (referencia) / Qué es / Cómo se corre, PROJECT.md · aindustrial-ops · servicio de inspección / Qué es / Arquitectura

No está en la documentación.
