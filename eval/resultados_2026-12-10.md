# Evaluación del RAG · 2026-12-10

Modelo `claude-haiku-5-5` · k = 3 · preguntas `eval/preguntas_s4.yaml` · `tools/evaluar.py`

**Acierto total: 19/20 = 95.0 %** (meta 80 %: cumplida)

| Grupo | Aciertos | % |
|---|---|---|
| formato | 8/8 | 100.0 % |
| manual | 5/6 | 83.3 % |
| proyecto | 3/3 | 100.0 % |
| no_esta | 3/3 | 100.0 % |

Tokens: entrada 71193, salida 4502, caché 17900 · costo total US$ 0.00965

## Por pregunta

| Id | Grupo | Acierto | Búsqueda trae la fuente | Fuentes citadas | Motivo | Tokens (ent/sal) | Costo US$ |
|---|---|---|---|---|---|---|---|
| f1 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3577/373 | 0.00066 |
| f2 | formato | ✅ | sí | docs/calidad/formato_informe.md · Encabezado y resumen / Sección 1 · Datos generales | — | 3576/463 | 0.00060 |
| f3 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3858/120 | 0.00046 |
| f4 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 3966/145 | 0.00048 |
| f5 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 2 · Resultados y mediciones | — | 3998/186 | 0.00050 |
| f6 | formato | ✅ | sí | docs/calidad/formato_informe.md · Formato del informe de inspección (PoC) / Para qué sirve y regla de los números | — | 3579/203 | 0.00047 |
| f7 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 3 · Eventos | — | 2989/238 | 0.00043 |
| f8 | formato | ✅ | sí | docs/calidad/formato_informe.md · Sección 4 · Diagnóstico / Sección 5 · Recomendaciones | — | 3576/279 | 0.00051 |
| m1 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3085/597 | 0.00062 |
| m2 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar | — | 3117/128 | 0.00038 |
| m3 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 2853/147 | 0.00037 |
| m4 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema | — | 3518/281 | 0.00050 |
| m5 | manual | ✅ | sí | docs/calidad/manual_tornillos.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo | — | 3656/379 | 0.00056 |
| m6 | manual | ❌ | sí | — | respuesta: dijo «No está» con el trozo correcto en la mano | 2749/328 | 0.00045 |
| p1 | proyecto | ✅ | sí | verify/S3.md · Resultado<br>verify/S3.md · Verificación S3 · n8n + PostgreSQL | — | 4686/163 | 0.00056 |
| p2 | proyecto | ✅ | sí | docs/calidad/formato_informe.md · Sección 3 · Eventos<br>plan/S3.md · Plan S3 · Analytics con n8n + PostgreSQL / Cómo queda armado / E1 · Infra: PostgreSQL + n8n en Docker  ⏸ parada | — | 2356/214 | 0.00035 |
| p3 | proyecto | ✅ | sí | docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar<br>docs/calidad/formato_informe.md · Sección 3 · Eventos | — | 3099/228 | 0.00043 |
| n1 | no_esta | ✅ | — | — | — | 4454/10 | 0.00046 |
| n2 | no_esta | ✅ | — | — | — | 3547/10 | 0.00037 |
| n3 | no_esta | ✅ | — | — | — | 4954/10 | 0.00051 |

## Respuestas

### f1 · ¿Cuántas secciones tiene el informe de inspección y cuáles son?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

El informe tiene un encabezado y un resumen, seguidos de 5 secciones en este orden: **5 secciones**, siempre en este orden:

1. **Datos generales:** qué se inspeccionó, cuándo, y de qué equipos, cámara y sensores salen los datos.
2. **Resultados y mediciones:** piezas analizadas, OK, NOK, EMPTY, % OK y % NOK, % NOK por hora, y temperatura y humedad del período.
3. **Eventos:** alertas de NOK alto y caídas de equipos.
4. **Diagnóstico:** qué pasó y posibles causas, con fuentes citadas.
5. **Recomendaciones:** qué hacer según el manual de calidad y a quién avisar.

### f2 · ¿Qué datos lleva la sección Datos generales del informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

La sección Datos generales lleva: Fecha y período: fecha del informe y período cubierto (desde, hasta); Producto inspeccionado (por ejemplo Tornillos); Lote: código del lote, por ejemplo SCR-261209-01; Tarea: siempre inspección de tornillos (inspección visual con YOLO + PatchCore); Sesión o turno: la sesión de trabajo del nodo, o el turno si el informe es por turno; Nodo: equipo que hace la inspección: pc-01; Cámara o fuente: webcam, replay o explorer; KNOT y sensor: gateway de campo con LTE (KNOT) y sensor de temperatura y humedad sim-th01; y Datos en GCP: si los datos del período están también en Google Cloud (BigQuery, tabla qedge.telemetry): sí o no.

### f3 · ¿En qué idioma se genera el informe de inspección?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

El informe se genera en el idioma de la pantalla desde la que se pide (español o inglés, el mismo idioma de QEdge). Cambian los títulos, las etiquetas y el texto que redacta el modelo; los datos no cambian.

### f4 · ¿Cómo se calcula el % NOK en el informe de inspección?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

El % NOK se calcula como NOK / (OK + NOK) × 100, redondeado a un decimal. Las EMPTY no cuentan porque no son un defecto del producto. Si no hubo ninguna pieza OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero.

### f5 · ¿De dónde salen la temperatura y la humedad del informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Las lecturas del sensor no están en el PostgreSQL de S3. El KNOT las manda por MQTT y quedan en BigQuery (tabla qedge.telemetry, mensajes de tipo data del dispositivo sim-th01, con temp y hum dentro del payload). Mínimo, máximo y promedio se calculan con SQL en BigQuery (MIN, MAX, AVG) para el período del informe.

### f6 · ¿Los números del informe los puede calcular o estimar el modelo de lenguaje?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

No, el modelo no los puede calcular ni estimar. Todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de alertas) salen siempre de una consulta SQL a la base (PostgreSQL de S3 o BigQuery). El modelo de lenguaje nunca inventa, redondea por su cuenta ni estima un número. Si la consulta no devuelve datos, el campo dice "sin datos" y no se completa a mano.

### f7 · ¿Cómo se cuentan las caídas de equipos o latidos perdidos en el informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando se pierden **3 latidos seguidos**, es decir, cuando entre dos latidos del mismo nodo pasan más de 3 × `hb_s` segundos. Por ejemplo, en **pc-01** es de 30 s, así que la caída se cuenta a los **90 s** sin latido. La cuenta se hace por SQL sobre `inspeccion.latidos` (diferencia entre `ts` consecutivos con `lag`).

### f8 · ¿Qué tiene que incluir la sección Diagnóstico del informe?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

La sección Diagnóstico responde dos cosas. Primero, qué pasó: resumen en pocas oraciones con los números de las secciones 2 y 3 (copiados de las consultas, sin cambiarlos). Segundo, posibles causas: según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido, largo incorrecto, suciedad) y las condiciones del período. Son hipótesis para revisar, no conclusiones. Además, cada afirmación lleva su fuente citada (el manual, este formato o la tabla de donde sale el dato).

### m1 · ¿Qué hago si un lote tiene NOK alto?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

Según la documentación, los pasos son:

1. Separar el lote. No mezclar las piezas del lote con otras. Identificar el lote por su código (por ejemplo `SCR-261209-01`) en la caja o contenedor.
2. Revisar 10 piezas NOK a mano. Abrir las imágenes anotadas de las piezas NOK (QEdge o `data/pieces/`) y mirar las piezas físicas. Anotar qué defecto tienen.
3. Decidir si es un falso NOK. Si las piezas están bien y el sistema se equivoca (reflejos, cámara movida, iluminación distinta), avisar al responsable del sistema de inspección para revisar cámara y umbral. Mientras tanto, el lote sigue con inspección manual.
4. Si el defecto es real, bloquear el lote: no se despacha hasta que lo libere el jefe de calidad.
5. Buscar la causa con el supervisor de turno: herramienta gastada, cambio de proveedor, almacenamiento húmedo, mezcla de lotes. Anotarla junto al código del lote.

El jefe de calidad decide si el lote se bloquea, se reinspecciona o se libera, y el operador no libera ni descarta lotes por su cuenta: separa, anota y avisa.

### m2 · ¿A quién tengo que avisar cuando aparece una alerta de % NOK en un lote?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

Debés avisar al **jefe de calidad**, en el momento y por el canal de la planta. Él decide si el lote se bloquea, se reinspecciona o se libera. El operador no libera ni descarta lotes por su cuenta: separa, anota y avisa.

### m3 · ¿Qué significa EMPTY y cuenta para el % NOK?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

EMPTY significa que la foto no tiene ningún tornillo (bandeja vacía, cámara tapada, pieza fuera de lugar). No es un defecto del producto: no cuenta en el % NOK. Además, las vacías no entran en la cuenta.

### m4 · ¿Cuándo marca el sistema una pieza como NOK?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md, docs/calidad/manual_tornillos.md

Una pieza se marca **NOK** en dos casos:

- Al menos un tornillo de la foto supera el umbral. Si el puntaje supera el umbral de la receta (`recipes/screws.yaml`), ese tornillo es NOK.
- Si la inferencia falla por un error del sistema, la pieza también queda NOK (nunca OK por defecto) y el evento lleva `error`.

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

Trozos buscados: docs/calidad/manual_tornillos.md, BACKLOG.md, verify/F5.md

No está en la documentación.

### p1 · ¿En qué puertos están PostgreSQL y n8n?

Trozos buscados: verify/S3.md, verify/S3.md, plan/S3.md

PostgreSQL está publicado en 127.0.0.1:5433, porque el 5432 del PC es del servicio `PostgreSQL_For_Odoo`. Dentro de Docker sigue en 5432 (Dentro de Docker sigue en 5432.). n8n abre en http://localhost:5678.

### p2 · ¿Qué hace el workflow W3 de n8n?

Trozos buscados: verify/S3.md, plan/S3.md, docs/calidad/formato_informe.md

El workflow W3 calcula el resumen y la alerta: cuando el % NOK de la última hora supera el umbral, inserta una fila en la tabla de alertas. Tabla `inspeccion.alertas` (la llena n8n, workflow W3, cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK). En el plan figura como W3 resumen + alerta.

### p3 · ¿Cuál es el umbral de alerta de % NOK en la PoC y por qué ese valor?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/calidad/formato_informe.md, docs/calidad/manual_tornillos.md

El umbral de alerta de % NOK en la PoC es 20 %. Según la documentación, en la PoC el umbral es 20 % por el nivel actual de los modelos; en una planta real, más de 1 % (o incluso 0,1 %) ya es preocupante.

Además, la alerta se dispara en la tabla `inspeccion.alertas` cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK.

### n1 · ¿Cuál es el precio de un tornillo M6?

Trozos buscados: docs/calidad/manual_tornillos.md, verify/F0.md, PROJECT.md

No está en la documentación.

### n2 · ¿Cuántos operarios trabajan en el turno de noche?

Trozos buscados: docs/calidad/formato_informe.md, docs/calidad/formato_informe.md, docs/calidad/formato_informe.md

No está en la documentación.

### n3 · ¿Qué marca de acero compra la planta para fabricar los tornillos?

Trozos buscados: docs/calidad/manual_tornillos.md, docs/aindustrial_ops.md, PROJECT.md

No está en la documentación.
