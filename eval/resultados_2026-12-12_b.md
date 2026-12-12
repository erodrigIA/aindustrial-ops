# Evaluación del RAG · 2026-12-12

Modelo `claude-haiku-5-5` · k = 3 · preguntas `eval/preguntas_s4.yaml` · `tools/evaluar.py`

**Acierto total: 19/20 = 95.0 %** (meta 80 %: cumplida)

| Grupo | Aciertos | % |
|---|---|---|
| formato | 8/8 | 100.0 % |
| manual | 5/6 | 83.3 % |
| proyecto | 3/3 | 100.0 % |
| no_esta | 3/3 | 100.0 % |

Tokens: entrada 70746, salida 4724, caché 18100 · costo total US$ 0.00972

## Por pregunta

| Id | Grupo | Acierto | Búsqueda trae la fuente | Fuentes citadas | Motivo | Tokens (ent/sal) | Costo US$ |
|---|---|---|---|---|---|---|---|
| f1 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3579/310 | 0.00063 |
| f2 | formato | ✅ | sí | docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales | — | 3578/515 | 0.00062 |
| f3 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3852/120 | 0.00045 |
| f4 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 3358/155 | 0.00042 |
| f5 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 3544/204 | 0.00047 |
| f6 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3578/335 | 0.00053 |
| f7 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 3 · Eventos | — | 3123/311 | 0.00048 |
| f8 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones | — | 3578/333 | 0.00053 |
| m1 | manual | ✅ | sí | referencia/manual.md · Qué hacer si un lote tiene NOK alto | — | 2779/552 | 0.00056 |
| m2 | manual | ✅ | sí | referencia/manual.md · A quién avisar / Acciones | — | 2824/200 | 0.00039 |
| m3 | manual | ✅ | sí | referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3148/147 | 0.00040 |
| m4 | manual | ❌ | sí | referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema<br>referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo | respuesta: le faltan «patchcore\|puntaje\|anomalia» | 3211/238 | 0.00045 |
| m5 | manual | ✅ | sí | referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo | — | 3648/398 | 0.00057 |
| m6 | manual | ✅ | sí | referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3766/226 | 0.00050 |
| p1 | proyecto | ✅ | sí | verify/S3.md · Resultado<br>verify/S3.md · Verificación S3 · n8n + PostgreSQL | — | 4686/169 | 0.00056 |
| p2 | proyecto | ✅ | solo el archivo | docs/calidad/formato_informe.md · Sección 3 · Eventos<br>plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada | — | 2490/377 | 0.00045 |
| p3 | proyecto | ✅ | sí | referencia/manual.md · Qué hacer si un lote tiene NOK alto | — | 2934/104 | 0.00035 |
| n1 | no_esta | ✅ | — | — | — | 4356/10 | 0.00045 |
| n2 | no_esta | ✅ | — | — | — | 3154/10 | 0.00033 |
| n3 | no_esta | ✅ | — | — | — | 5560/10 | 0.00057 |

## Respuestas

### f1 · ¿Cuántas secciones tiene el informe de inspección y cuáles son?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

El informe tiene un encabezado, un resumen y **5 secciones**, en este orden: Datos generales: qué se inspeccionó, cuándo, y de qué equipos, cámara y sensores salen los datos. Resultados y mediciones: piezas analizadas, OK, NOK, EMPTY, % OK y % NOK, % NOK por hora, y temperatura y humedad del período. Eventos: alertas de NOK alto y caídas de equipos. Diagnóstico: qué pasó y posibles causas, con fuentes citadas. Recomendaciones: qué hacer según el manual de calidad y a quién avisar.

### f2 · ¿Qué datos lleva la sección Datos generales del informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

La sección Datos generales lleva: Fecha y período: Fecha del informe y período cubierto (desde, hasta); Producto inspeccionado (por ejemplo Tornillos); Lote: Código del lote, por ejemplo SCR-261209-01; Tarea: Siempre inspección de tornillos (inspección visual con YOLO + PatchCore); Sesión o turno: La sesión de trabajo del nodo, o el turno si el informe es por turno; Nodo: Equipo que hace la inspección: pc-01; Cámara o fuente: webcam (cámara en vivo), replay (imágenes grabadas que se repiten) o explorer (fotos elegidas a mano); KNOT y sensor: Gateway de campo con LTE (KNOT) y sensor de temperatura y humedad sim-th01 (simulado en la PoC); y Datos en GCP: Si los datos del período están también en Google Cloud (BigQuery, tabla qedge.telemetry): sí o no.

### f3 · ¿En qué idioma se genera el informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales, referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo

El informe se genera en el idioma de la pantalla desde la que se pide (español o inglés, el mismo idioma de QEdge). Cambian los títulos, las etiquetas y el texto que redacta el modelo; los datos no cambian.

### f4 · ¿Cómo se calcula el % NOK en el informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones, referencia/manual.md · Qué hacer si un lote tiene NOK alto, referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema

% NOK = NOK / (OK + NOK) × 100, redondeado a un decimal. Las EMPTY no cuentan porque no son un defecto del producto. Si no hubo piezas OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero.

### f5 · ¿De dónde salen la temperatura y la humedad del informe?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, verify/S4.md · Resultado (2026-12-11), docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones

Las lecturas del sensor no están en el PostgreSQL de S3. El KNOT las manda por MQTT y quedan en BigQuery (tabla `qedge.telemetry`, mensajes de tipo `data` del dispositivo `sim-th01`, con `temp` y `hum` dentro del `payload`). Mínimo, máximo y promedio se calculan con SQL en BigQuery (`MIN`, `MAX`, `AVG`) para el período del informe.

### f6 · ¿Los números del informe los puede calcular o estimar el modelo de lenguaje?

Trozos buscados: docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, verify/S4.md · Resultado (2026-12-11), docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales

No. Todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de alertas) salen siempre de una consulta SQL a la base (PostgreSQL de S3 o BigQuery). El modelo de lenguaje nunca inventa, redondea por su cuenta ni estima un número. Si la consulta no devuelve datos, el campo dice "sin datos" y no se completa a mano.

### f7 · ¿Cómo se cuentan las caídas de equipos o latidos perdidos en el informe?

Trozos buscados: docs/calidad/formato_informe.md · Sección 3 · Eventos, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números

Las caídas se cuentan así: se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando se pierden **3 latidos seguidos**, según el intervalo de latido **de cada equipo**: la caída se cuenta cuando entre dos latidos del mismo equipo pasan más de 3 × su intervalo.

Por equipo, Nodo **pc-01** | 30 s (`hb_s`, viene dentro de cada latido) | **90 s** sin latido, y **KNOT** | 1 min | **3 min** sin latido.

La cuenta se hace por SQL: en PostgreSQL para pc-01 y en BigQuery para el KNOT.

### f8 · ¿Qué tiene que incluir la sección Diagnóstico del informe?

Trozos buscados: docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números, docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales

La sección Diagnóstico responde dos cosas: qué pasó: resumen en pocas oraciones con los números de las secciones 2 y 3 (copiados de las consultas, sin cambiarlos), y posibles causas: según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido, largo incorrecto, suciedad) y las condiciones del período. Estas son hipótesis para revisar, no conclusiones. Además, cada afirmación lleva su fuente citada (el manual, este formato o la tabla de donde sale el dato), y si algo no está en la documentación ni en los datos, el Diagnóstico lo dice en vez de suponerlo.

### m1 · ¿Qué hago si un lote tiene NOK alto?

Trozos buscados: referencia/manual.md · Qué hacer si un lote tiene NOK alto, docs/calidad/formato_informe.md · Sección 3 · Eventos, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

Según el manual, los pasos son:

1. No mezclar las piezas del lote con otras. Identificar el lote por su código (por ejemplo `SCR-261209-01`) en la caja o contenedor.
2. Revisar 10 piezas NOK a mano. Abrir las imágenes anotadas de las piezas NOK (QEdge o `data/pieces/`) y mirar las piezas físicas. Anotar qué defecto tienen.
3. Decidir si es un falso NOK. Si las piezas están bien y el sistema se equivoca (reflejos, cámara movida, iluminación distinta), avisar al responsable del sistema de inspección para revisar cámara y umbral. Mientras tanto, el lote sigue con inspección manual.
4. Si el defecto es real, bloquear el lote: no se despacha hasta que lo libere el jefe de calidad.
5. Buscar la causa con el supervisor de turno: herramienta gastada, cambio de proveedor, almacenamiento húmedo, mezcla de lotes. Anotarla junto al código del lote.

Nunca liberar un lote con alerta solo porque "las últimas piezas salieron bien": la decisión es del jefe de calidad.

### m2 · ¿A quién tengo que avisar cuando aparece una alerta de % NOK en un lote?

Trozos buscados: referencia/manual.md · Qué hacer si un lote tiene NOK alto, referencia/manual.md · A quién avisar / Acciones, docs/calidad/formato_informe.md · Sección 3 · Eventos

Cuando aparece una alerta de % NOK en un lote, hay que avisar al jefe de calidad, en el momento y por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera. Si el defecto parece del proceso (herramienta o máquina), también corresponde avisar al supervisor de turno, que puede parar la línea.

Ninguna acción se ejecuta sola.

### m3 · ¿Qué significa EMPTY y cuenta para el % NOK?

Trozos buscados: referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema, docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones, docs/calidad/formato_informe.md · Sección 3 · Eventos

EMPTY (vacía): la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). No es un defecto del producto: no cuenta en el % NOK. Las vacías no entran en la cuenta.

### m4 · ¿Cuándo marca el sistema una pieza como NOK?

Trozos buscados: referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema, referencia/manual.md · Qué hacer si un lote tiene NOK alto, referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo

El sistema marca una pieza como NOK en dos casos. El primero es cuando al menos un tornillo de la foto supera el umbral de la receta. El segundo es cuando la inferencia falla por un error del sistema, la pieza también queda NOK (nunca OK por defecto) y el evento lleva `error`.

Todos hacen que el tornillo se marque **NOK** (no conforme) defectos como rosca dañada, cabeza deformada, óxido o corrosión, largo incorrecto y suciedad que no se limpia.

### m5 · ¿Cuáles son los defectos típicos de un tornillo?

Trozos buscados: referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, verify/F0.md · Verificación F0 · pipeline y recetas / Automático / Manual / Resultado, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones

La inspección visual busca estos defectos. Todos hacen que el tornillo se marque **NOK** (no conforme):
- **Rosca dañada:** filetes aplastados, cortados o con rebabas; tramos de rosca faltantes o con el paso irregular.
- **Cabeza deformada:** cabeza aplastada, descentrada, con el hexágono o la ranura (Phillips, Torx) mal formados, o con fisuras.
- **Óxido o corrosión:** manchas rojizas o marrones, picaduras o recubrimiento (zincado) faltante.
- **Largo incorrecto:** el tornillo es más corto o más largo que lo especificado para el producto, o está doblado.
- **Suciedad o material extraño:** virutas, aceite acumulado o restos de otra pieza pegados.

### m6 · ¿Qué pasa si una foto sale EMPTY?

Trozos buscados: referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema, plan/S4.md · Notas, BACKLOG.md · Backlog · aindustrial-ops / Fases de S2 / S3 / S4 (cerrada 2026-12-11)

EMPTY (vacía): la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). Una foto EMPTY no genera aviso. Se registra la foto vacía, se sigue con la inspección y se cuenta en el informe de inspección (sección Resultados y mediciones, fila EMPTY). No hay que avisar a nadie ni parar la línea por una foto vacía.

### p1 · ¿En qué puertos están PostgreSQL y n8n?

Trozos buscados: verify/S3.md · Verificación S3 · n8n + PostgreSQL, verify/S3.md · Resultado, plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada

PostgreSQL está en el puerto 5433 y n8n en el 5678. PostgreSQL se publica en 127.0.0.1:5433 (el 5432 del PC es del servicio PostgreSQL_For_Odoo). Dentro de Docker sigue en 5432. n8n abre en http://localhost:5678.

### p2 · ¿Qué hace el workflow W3 de n8n?

Trozos buscados: verify/S3.md · Verificación S3 · n8n + PostgreSQL, plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada, docs/calidad/formato_informe.md · Sección 3 · Eventos

El workflow W3 hace un resumen y una alerta. La tabla `inspeccion.alertas` la llena n8n, workflow W3, cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK. Además, el plan lo ubica como W3 resumen + alerta, dentro del flujo que va de MQTT a PostgreSQL con un resumen por hora y por lote.

### p3 · ¿Cuál es el umbral de alerta de % NOK en la PoC y por qué ese valor?

Trozos buscados: referencia/manual.md · Qué hacer si un lote tiene NOK alto, referencia/manual.md · Qué significa OK, NOK y EMPTY en el sistema, docs/calidad/formato_informe.md · Sección 3 · Eventos

El umbral de alerta de % NOK en la PoC es 20 %. En la PoC el umbral es 20 % por el nivel actual de los modelos; en una planta real, más de 1 % (o incluso 0,1 %) ya es preocupante.

### n1 · ¿Cuál es el precio de un tornillo M6?

Trozos buscados: referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, verify/F0.md · Verificación F0 · pipeline y recetas / Automático / Manual / Resultado, plan/S4.md · Notas

No está en la documentación.

### n2 · ¿Cuántos operarios trabajan en el turno de noche?

Trozos buscados: referencia/manual.md · A quién avisar / Acciones, docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones, docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números

No está en la documentación.

### n3 · ¿Qué marca de acero compra la planta para fabricar los tornillos?

Trozos buscados: referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo, docs/aindustrial_ops.md · aindustrial-ops · servicio de inspección (referencia) / Qué es / Cómo se corre, PROJECT.md · aindustrial-ops · servicio de inspección / Qué es / Arquitectura

No está en la documentación.
