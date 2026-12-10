# Formato del informe de inspección (PoC)

> **Documento de la prueba de concepto (PoC).** Define qué lleva el informe de inspección de tornillos que va a armar
> el asistente de aindustrial-ops y de dónde sale cada dato. Los roles son genéricos y no hay nombres de personas.

## Para qué sirve y regla de los números

El informe de inspección resume un período de trabajo de la línea (un turno, una sesión, un lote o un día) para el
jefe de calidad y el supervisor de turno. Tiene **6 secciones**, siempre en este orden:

1. **Identificación:** qué se inspeccionó, cuándo y en qué tarea.
2. **Origen:** de qué equipo, cámara y sensores salen los datos.
3. **Resultados:** cuántas piezas, cuántas OK, NOK y EMPTY, y el % NOK.
4. **Condiciones:** temperatura y humedad del período.
5. **Eventos:** alertas de NOK alto y caídas de equipos.
6. **Análisis:** qué pasó, posibles causas y qué hacer según el manual, con fuentes citadas.

**Regla de los números:** todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de
alertas) salen **siempre de una consulta SQL** a la base (PostgreSQL de S3 o BigQuery). **El modelo de lenguaje nunca
inventa, redondea por su cuenta ni estima un número.** Si la consulta no devuelve datos, el campo dice "sin datos" y no
se completa a mano. El modelo solo redacta el texto de la sección 6 (Análisis) a partir de esos números y del manual de
calidad (`docs/calidad/manual_tornillos.md`), y cita cada fuente que usa.

Horas: todas en hora local de America/Montevideo, igual que las vistas de S3.

## Sección 1 · Identificación

Dice qué se inspeccionó y cuándo. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Fecha y período | Fecha del informe y período cubierto (desde, hasta) | Pedido del usuario; si es un lote, `desde` y `hasta` de la vista `inspeccion.v_nok_por_lote` |
| Producto | Producto inspeccionado (por ejemplo Tornillos) | Campo `product` del evento de cada pieza (`inspeccion.piezas.evento`), que viene de la receta `recipes/screws.yaml` |
| Lote | Código del lote, por ejemplo `SCR-261209-01` (prefijo `SCR`, fecha aammdd y número del día) | Columna `lot` de `inspeccion.piezas` |
| Tarea | Siempre **inspección de tornillos** (inspección visual con YOLO + PatchCore) | Fijo para la PoC |
| Id de sesión o turno | La sesión de trabajo del nodo, o el turno si el informe es por turno | Columna `session_id` de `inspeccion.piezas` |

Si el período tiene más de un lote o más de una sesión, se listan todos.

## Sección 2 · Origen

Dice de qué equipos salen los datos, para poder rastrearlos. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Nodo | Equipo que hace la inspección: **pc-01** | Columna `node_id` de `inspeccion.piezas` |
| Cámara o fuente | Cómo llegaron las imágenes: **webcam** (cámara en vivo), **replay** (imágenes grabadas que se repiten) o **explorer** (fotos elegidas a mano) | Columna `source` de `inspeccion.piezas` |
| KNOT | Gateway de campo con LTE que manda los datos del sensor | Gestión de dispositivos de QEdge (registro de dispositivos) |
| Sensor | Sensor de temperatura y humedad **sim-th01** (simulado en la PoC), conectado al KNOT | Registro de dispositivos de QEdge y tabla de BigQuery |
| Datos en GCP | Si los datos del período están también en Google Cloud (**BigQuery**, tabla `qedge.telemetry`): sí o no | Consulta a BigQuery por `device_id` y fecha |

El detalle de cada pieza (imagen anotada, puntajes) queda además en la base local del nodo, **node.db** (SQLite de la
API); la columna `record_id` de `inspeccion.piezas` es el id de la pieza en node.db.

## Sección 3 · Resultados

Los números de la inspección del período. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Piezas analizadas | Total de piezas del período (OK + NOK + EMPTY) | `count(*)` en `inspeccion.piezas`, o columna `piezas` de `v_nok_por_lote` / `v_nok_por_hora` |
| OK | Piezas conformes | `count(*) FILTER (WHERE status = 'OK')` (columna `ok` de las vistas) |
| NOK | Piezas no conformes | `count(*) FILTER (WHERE status = 'NOK')` (columna `nok`) |
| EMPTY | Fotos sin tornillo (vacías) | `count(*) FILTER (WHERE status = 'EMPTY')` (columna `vacias`) |
| % OK y % NOK | Porcentajes del período | Calculados por SQL (ver abajo) |
| % NOK por hora | Una fila por hora del período | Vista `inspeccion.v_nok_por_hora`, o la tabla `inspeccion.resumen_hora` que llena n8n (W3) |

**Cómo se calcula el % NOK:** % NOK = NOK / (OK + NOK) × 100, redondeado a un decimal. **Las EMPTY no cuentan**
porque no son un defecto del producto. % OK = OK / (OK + NOK) × 100, así que % OK + % NOK = 100. Si no hubo ninguna
pieza OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero. Es la misma cuenta de las vistas de PostgreSQL,
del resumen por hora de n8n y de Analytics › Data Producto en QEdge.

## Sección 4 · Condiciones

Temperatura y humedad del ambiente durante el período, porque la humedad puede causar óxido y los cambios de
temperatura o de luz pueden generar falsos NOK. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Temperatura | Mínima, máxima y promedio del período, en °C | Lecturas del sensor **sim-th01** |
| Humedad | Mínima, máxima y promedio del período, en % de humedad relativa | Lecturas del sensor **sim-th01** |

Las lecturas del sensor **no están en el PostgreSQL de S3**: el KNOT las manda por MQTT y quedan en **BigQuery**
(tabla `qedge.telemetry`, mensajes de tipo `data` del dispositivo `sim-th01`, con `temp` y `hum` dentro del
`payload`). Mínimo, máximo y promedio se calculan con SQL en BigQuery (`MIN`, `MAX`, `AVG`) para el período del
informe. QEdge muestra los mismos valores en Analytics › Datos de dispositivos. Si no hay lecturas del sensor en el
período (KNOT sin señal, sensor desconectado), la sección dice "sin datos del sensor".

## Sección 5 · Eventos

Lo que pasó fuera de lo normal en el período. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Alertas de NOK alto | Cada alerta del período: hora, lote, piezas, % NOK y umbral | Tabla `inspeccion.alertas` (la llena n8n, workflow W3, cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK) |
| Caídas de equipos | Cada vez que el nodo pasó a **offline** o dejó de mandar latidos: desde, hasta y duración | Tabla `inspeccion.latidos` (latidos del nodo, que la API manda cada 5 s, y el Last Will `offline` del broker) |

**Latidos perdidos:** se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando entre dos latidos
seguidos del mismo nodo pasan más de 60 segundos. La cuenta se hace por SQL sobre `inspeccion.latidos` (diferencia
entre `ts` consecutivos con `lag`). Si no hubo alertas ni caídas, la sección lo dice: "sin alertas" y "sin caídas".

## Sección 6 · Análisis

La única sección que redacta el asistente. Responde tres cosas:

1. **Qué pasó:** resumen en pocas oraciones con los números de las secciones 3, 4 y 5 (copiados de las consultas,
   sin cambiarlos). Por ejemplo, qué lote o qué hora tuvo el % NOK más alto y si hubo alerta.
2. **Posibles causas:** según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido,
   largo incorrecto, suciedad) y las condiciones del período (por ejemplo humedad alta y óxido, o muchas EMPTY y un
   problema de cámara). Son hipótesis para revisar, no conclusiones.
3. **Qué hacer según el manual:** los pasos de `docs/calidad/manual_tornillos.md` (separar el lote, revisar 10 piezas
   NOK a mano, decidir si es falso NOK, bloquear el lote si el defecto es real, buscar la causa) y a quién avisar
   (jefe de calidad, supervisor de turno, responsable del sistema de inspección).

Cada afirmación del análisis lleva su **fuente citada** (el manual, este formato o la tabla de donde sale el dato).
Si algo no está en la documentación ni en los datos, el análisis lo dice en vez de suponerlo. El informe no libera ni
bloquea lotes: la decisión es del jefe de calidad.
