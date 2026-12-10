# Evaluación del RAG · 2026-12-09

Modelo `claude-haiku-5-5` · k = 3 · preguntas `eval/preguntas_s4.yaml` · `tools/evaluar.py`

**Acierto total: 19/20 = 95.0 %** (meta 80 %: cumplida)

| Grupo | Aciertos | % |
|---|---|---|
| formato | 8/8 | 100.0 % |
| manual | 5/6 | 83.3 % |
| proyecto | 3/3 | 100.0 % |
| no_esta | 3/3 | 100.0 % |

Tokens: entrada 66160, salida 4437, caché 17900 · costo total US$ 0.00912

## Por pregunta

| Id | Grupo | Acierto | Búsqueda trae la fuente | Fuentes citadas | Motivo | Tokens (ent/sal) | Costo US$ |
|---|---|---|---|---|---|---|---|
| f1 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 2970/337 | 0.00058 |
| f2 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 1 · Identificación / Sección 2 · Origen | — | 2968/185 | 0.00040 |
| f3 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 1 · Identificación / Sección 2 · Origen | — | 2962/381 | 0.00050 |
| f4 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 3 · Resultados | — | 3468/159 | 0.00044 |
| f5 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 4 · Condiciones / Sección 5 · Eventos | — | 3032/182 | 0.00040 |
| f6 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 2678/212 | 0.00038 |
| f7 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 4 · Condiciones / Sección 5 · Eventos | — | 3042/277 | 0.00045 |
| f8 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 6 · Análisis | — | 3033/541 | 0.00058 |
| m1 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3151/558 | 0.00060 |
| m2 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3163/195 | 0.00042 |
| m3 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3159/145 | 0.00040 |
| m4 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3518/214 | 0.00047 |
| m5 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo | — | 3580/379 | 0.00056 |
| m6 | manual | ❌ | sí | — | respuesta: dijo «No está» con el trozo correcto en la mano | 2928/147 | 0.00038 |
| p1 | proyecto | ✅ | sí | verify/S3.md · Resultado<br>verify/S3.md · Verificación S3 · n8n + PostgreSQL | — | 4686/226 | 0.00059 |
| p2 | proyecto | ✅ | sí | plan/S3.md · E2 · Base de datos  ⏸ parada / E3 · n8n: cargar desde MQTT  ⏸ parada / E4 · Resumen y alerta  ⏸ parada | — | 2574/189 | 0.00036 |
| p3 | proyecto | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3169/80 | 0.00037 |
| n1 | no_esta | ✅ | — | — | — | 4454/10 | 0.00046 |
| n2 | no_esta | ✅ | — | — | — | 2671/10 | 0.00028 |
| n3 | no_esta | ✅ | — | — | — | 4954/10 | 0.00051 |

## Respuestas

### f1 · ¿Cuántas secciones tiene el informe de inspección y cuáles son?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

El informe tiene 6 secciones, siempre en este orden:

1. Identificación: qué se inspeccionó, cuándo y en qué tarea.
2. Origen: de qué equipo, cámara y sensores salen los datos.
3. Resultados: cuántas piezas, cuántas OK, NOK y EMPTY, y el % NOK.
4. Condiciones: temperatura y humedad del período.
5. Eventos: alertas de NOK alto y caídas de equipos.
6. Análisis: qué pasó, posibles causas y qué hacer según el manual, con fuentes citadas.

### f2 · ¿Qué datos lleva la sección Identificación del informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

La sección Identificación dice qué se inspeccionó y cuándo. Sus campos son: Fecha y período (fecha del informe y período cubierto, desde y hasta); Producto (por ejemplo Tornillos); Lote (por ejemplo SCR-261209-01); Tarea (siempre inspección de tornillos, inspección visual con YOLO + PatchCore); e Id de sesión o turno. Si el período tiene más de un lote o más de una sesión, se listan todos.

### f3 · ¿Qué se informa en la sección Origen del informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Dice de qué equipos salen los datos, para poder rastrearlos. Los campos son:

- **Nodo:** Equipo que hace la inspección: **pc-01**, de la columna `node_id` de `inspeccion.piezas`.
- **Cámara o fuente:** cómo llegaron las imágenes: **webcam** (cámara en vivo), **replay** (imágenes grabadas que se repiten) o **explorer** (fotos elegidas a mano).
- **KNOT:** Gateway de campo con LTE que manda los datos del sensor.
- **Sensor:** Sensor de temperatura y humedad **sim-th01** (simulado en la PoC), conectado al KNOT.
- **Datos en GCP:** si los datos del período están también en BigQuery (tabla `qedge.telemetry`), sí o no.

### f4 · ¿Cómo se calcula el % NOK en el informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md

% NOK = NOK / (OK + NOK) × 100, redondeado a un decimal. Las EMPTY no cuentan porque no son un defecto del producto. Si no hubo ninguna pieza OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero.

### f5 · ¿De dónde salen la temperatura y la humedad del informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Las lecturas del sensor no están en el PostgreSQL de S3: el KNOT las manda por MQTT y quedan en BigQuery (tabla qedge.telemetry, mensajes de tipo data del dispositivo sim-th01, con temp y hum dentro del payload). Mínimo, máximo y promedio se calculan con SQL en BigQuery (MIN, MAX, AVG) para el período del informe.

### f6 · ¿Los números del informe los puede calcular o estimar el modelo de lenguaje?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

No, el modelo de lenguaje no puede calcularlos ni estimarlos. Todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de alertas) salen siempre de una consulta SQL a la base (PostgreSQL de S3 o BigQuery). El modelo de lenguaje nunca inventa, redondea por su cuenta ni estima un número. Si la consulta no devuelve datos, el campo dice "sin datos" y no se completa a mano.

### f7 · ¿Cómo se cuentan las caídas de equipos o latidos perdidos en el informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Caídas de equipos: cada vez que el nodo pasó a **offline** o dejó de mandar latidos: desde, hasta y duración. Tabla `inspeccion.latidos` (latidos del nodo, que la API manda cada 5 s, y el Last Will `offline` del broker).

Según la regla de conteo, se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando entre dos latidos seguidos del mismo nodo pasan más de 60 segundos. La cuenta se hace por SQL sobre `inspeccion.latidos` (diferencia entre `ts` consecutivos con `lag`).

### f8 · ¿Qué tiene que incluir la sección Análisis del informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

La sección 6 (Análisis) debe responder tres cosas, La única sección que redacta el asistente. Responde tres cosas:

1. **Qué pasó:** resumen en pocas oraciones con los números de las secciones 3, 4 y 5 (copiados de las consultas, sin cambiarlos).
2. **Posibles causas:** según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido, largo incorrecto, suciedad) y las condiciones del período. Son hipótesis para revisar, no conclusiones.
3. **Qué hacer según el manual:** los pasos de `docs/calidad/manual_tornillos.md` (separar el lote, revisar 10 piezas NOK a mano, decidir si es falso NOK, bloquear el lote si el defecto es real, buscar la causa) y a quién avisar (jefe de calidad, supervisor de turno, responsable del sistema de inspección).

Además, cada afirmación del análisis lleva su fuente citada (el manual, este formato o la tabla de donde sale el dato). Si algo no está en la documentación ni en los datos, el análisis lo dice en vez de suponerlo.

### m1 · ¿Qué hago si un lote tiene NOK alto?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md

Si un lote tiene NOK alto, el manual indica estos pasos:

1. Separar el lote. No mezclar las piezas del lote con otras.
2. Revisar 10 piezas NOK a mano. Abrir las imágenes anotadas de las piezas NOK (QEdge o data/pieces/) y mirar las piezas físicas. Anotar qué defecto tienen.
3. Decidir si es un falso NOK. Si las piezas están bien y el sistema se equivoca (reflejos, cámara movida, iluminación distinta), avisar al responsable del sistema de inspección para revisar cámara y umbral. Mientras tanto, el lote sigue con inspección manual.
4. Si el defecto es real, bloquear el lote: no se despacha hasta que lo libere el jefe de calidad.
5. Buscar la causa con el supervisor de turno: herramienta gastada, cambio de proveedor, almacenamiento húmedo, mezcla de lotes. Anotarla junto al código del lote.

Ante una alerta de % NOK en un lote, avisar al jefe de calidad en el momento, por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera.

### m2 · ¿A quién tengo que avisar cuando aparece una alerta de % NOK en un lote?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

Cuando aparece una alerta de % NOK en un lote, hay que avisar al jefe de calidad: Alerta de % NOK en un lote | **Jefe de calidad** | En el momento, por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera.

Si el defecto parece venir del proceso (herramienta o máquina), también hay que avisar al supervisor de turno, que puede parar la línea.

### m3 · ¿Qué significa EMPTY y cuenta para el % NOK?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

EMPTY significa que la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). No es un defecto del producto: no cuenta en el % NOK. Las vacías no entran en la cuenta.

### m4 · ¿Cuándo marca el sistema una pieza como NOK?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md

El sistema marca una pieza como NOK cuando al menos un tornillo de la foto supera el umbral de anomalía definido en la receta. Ese puntaje lo calcula PatchCore comparándolo con tornillos buenos, y el umbral está en `recipes/screws.yaml`.

También queda NOK si la inferencia falla por un error del sistema, porque nunca se marca OK por defecto.

### m5 · ¿Cuáles son los defectos típicos de un tornillo?

Trozos buscados: docs/calidad/manual_tornillos.md, verify/F0.md, docs/calidad/formato_informe.md

Según el manual de calidad, los defectos típicos son:

- **Rosca dañada:** filetes aplastados, cortados o con rebabas; tramos de rosca faltantes o con el paso irregular.
- **Cabeza deformada:** cabeza aplastada, descentrada, con el hexágono o la ranura (Phillips, Torx) mal formados, o con fisuras.
- **Óxido o corrosión:** manchas rojizas o marrones, picaduras o recubrimiento (zincado) faltante.
- **Largo incorrecto:** el tornillo es más corto o más largo que lo especificado para el producto, o está doblado.
- **Suciedad o material extraño:** virutas, aceite acumulado o restos de otra pieza pegados.

Todos estos defectos hacen que el tornillo se marque NOK.

### m6 · ¿A quién aviso si la cámara no muestra imagen o salen muchas EMPTY seguidas?

Trozos buscados: docs/calidad/manual_tornillos.md, verify/F5.md, verify/F5.md

No está en la documentación.

### p1 · ¿En qué puertos están PostgreSQL y n8n?

Trozos buscados: verify/S3.md, verify/S3.md, plan/S3.md

PostgreSQL está en 127.0.0.1:5433 (el 5432 del PC es del servicio `PostgreSQL_For_Odoo`). Dentro de Docker sigue en 5432.

n8n abre en http://localhost:5678.

### p2 · ¿Qué hace el workflow W3 de n8n?

Trozos buscados: verify/S3.md, plan/S3.md, plan/S3.md

T12 · W3 `resumen`: cada hora calcula piezas y % NOK por lote y lo guarda en `resumen_hora`. Además, si el % NOK de la última hora supera `NOK_ALERTA_PCT` (en `infra/.env`, por defecto 20; mínimo `NOK_ALERTA_MIN` piezas, por defecto 10; se cambia sin tocar los workflows), escribe en `alertas`.

### p3 · ¿Cuál es el umbral de alerta de % NOK en la PoC y por qué ese valor?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md

En la PoC el umbral es 20 % por el nivel actual de los modelos; en una planta real, más de 1 % (o incluso 0,1 %) ya es preocupante.

### n1 · ¿Cuál es el precio de un tornillo M6?

Trozos buscados: docs/calidad/manual_tornillos.md, verify/F0.md, PROJECT.md

No está en la documentación.

### n2 · ¿Cuántos operarios trabajan en el turno de noche?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

No está en la documentación.

### n3 · ¿Qué marca de acero compra la planta para fabricar los tornillos?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/aindustrial_ops.md, PROJECT.md

No está en la documentación.
