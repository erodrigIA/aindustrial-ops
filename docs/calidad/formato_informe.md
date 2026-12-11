# Formato del informe de inspección (PoC)

> **Documento de la prueba de concepto (PoC).** Define qué lleva el informe de inspección de tornillos que va a armar
> el asistente de aindustrial-ops y de dónde sale cada dato. Los roles son genéricos y no hay nombres de personas.
> Toma la forma de la plantilla de informe técnico de servicio, simplificada: sin portada y sin anexos, y solo con
> la información prevista para la inspección.

## Para qué sirve y regla de los números

El informe de inspección resume un período de trabajo de la línea (un turno, una sesión, un lote o un día) para el
jefe de calidad y el supervisor de turno. Empieza con un **encabezado** y un **resumen**, y sigue con **5 secciones**,
siempre en este orden:

1. **Datos generales:** qué se inspeccionó, cuándo, y de qué equipos, cámara y sensores salen los datos.
2. **Resultados y mediciones:** piezas analizadas, OK, NOK, EMPTY, % OK y % NOK, % NOK por hora, y temperatura y
   humedad del período.
3. **Eventos:** alertas de NOK alto y caídas de equipos.
4. **Diagnóstico:** qué pasó y posibles causas, con fuentes citadas.
5. **Recomendaciones:** qué hacer según el manual de calidad y a quién avisar.

No lleva portada ni anexos.

**Regla de los números:** todos los números del informe (cantidades, porcentajes, temperaturas, horas, cantidad de
alertas) salen **siempre de una consulta SQL** a la base (PostgreSQL de S3 o BigQuery). **El modelo de lenguaje nunca
inventa, redondea por su cuenta ni estima un número.** Si la consulta no devuelve datos, el campo dice "sin datos" y no
se completa a mano. El modelo solo redacta el Diagnóstico, las Recomendaciones y las dos frases del resumen que salen
de ellos, a partir de esos números y del manual de calidad (`docs/calidad/manual_tornillos.md`), y cita cada fuente
que usa.

Horas: todas en hora local de America/Montevideo, igual que las vistas de S3.

**Idioma:** el informe se genera en el idioma de la pantalla desde la que se pide (**español o inglés**, el mismo
idioma de QEdge). Cambian los títulos, las etiquetas y el texto que redacta el modelo; los datos no cambian. Los
decimales van con coma en español (33,3 %) y con punto en inglés (33.3 %).

## Encabezado y resumen

**Encabezado**, una línea arriba de todo: **Informe de inspección**, el lote, el período (desde y hasta) y el nodo.
Salen de las mismas columnas que la sección 1.

**Resumen**, para leer en diez segundos:

| Fila | Qué dice | De dónde sale |
|---|---|---|
| % NOK | % NOK del período y si supera el umbral de alerta (`NOK_ALERTA_PCT`, 20 % en la PoC) | SQL (sección 2) |
| Alertas | Cantidad de alertas de NOK alto del período | SQL (sección 3) |
| Caídas | Cantidad de caídas de equipos del período | SQL (sección 3) |
| Causa probable | Una oración, tomada del Diagnóstico | Modelo (sección 4) |
| Qué hacer | Una oración, tomada de las Recomendaciones | Modelo (sección 5) |

## Sección 1 · Datos generales

Qué se inspeccionó, cuándo, y de dónde salen los datos (para poder rastrearlos). Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Fecha y período | Fecha del informe y período cubierto (desde, hasta) | Pedido del usuario; si es un lote, `desde` y `hasta` de la vista `inspeccion.v_nok_por_lote` |
| Producto | Producto inspeccionado (por ejemplo Tornillos) | Campo `model.product` del evento de cada pieza (`inspeccion.piezas.evento`), que viene de la receta `recipes/screws.yaml` |
| Lote | Código del lote, por ejemplo `SCR-261209-01` (prefijo `SCR`, fecha aammdd y número del día) | Columna `lot` de `inspeccion.piezas` |
| Tarea | Siempre **inspección de tornillos** (inspección visual con YOLO + PatchCore) | Fijo para la PoC |
| Sesión o turno | La sesión de trabajo del nodo, o el turno si el informe es por turno | Columna `session_id` de `inspeccion.piezas` |
| Nodo | Equipo que hace la inspección: **pc-01** | Columna `node_id` de `inspeccion.piezas` |
| Cámara o fuente | **webcam** (cámara en vivo), **replay** (imágenes grabadas que se repiten) o **explorer** (fotos elegidas a mano) | Columna `source` de `inspeccion.piezas` |
| KNOT y sensor | Gateway de campo con LTE (KNOT) y sensor de temperatura y humedad **sim-th01** (simulado en la PoC) | Gestión de dispositivos de QEdge |
| Datos en GCP | Si los datos del período están también en Google Cloud (**BigQuery**, tabla `qedge.telemetry`): sí o no | Consulta a BigQuery por `device_id` y fecha |

Si el período tiene más de un lote o más de una sesión, se listan todos. El detalle de cada pieza (imagen anotada,
puntajes) queda en la base local del nodo, **node.db** (SQLite de la API); la columna `record_id` de
`inspeccion.piezas` es el id de la pieza en node.db.

## Sección 2 · Resultados y mediciones

Una tabla con las columnas **Control · Valor · De dónde sale**:

| Control | Valor | De dónde sale |
|---|---|---|
| Piezas analizadas | Total del período (OK + NOK + EMPTY) | `count(*)` en `inspeccion.piezas`, o columna `piezas` de `v_nok_por_lote` / `v_nok_por_hora` |
| OK | Piezas conformes | `count(*) FILTER (WHERE status = 'OK')` (columna `ok` de las vistas) |
| NOK | Piezas no conformes | `count(*) FILTER (WHERE status = 'NOK')` (columna `nok`) |
| EMPTY | Fotos sin tornillo (vacías) | `count(*) FILTER (WHERE status = 'EMPTY')` (columna `vacias`) |
| % OK y % NOK | Porcentajes del período | Calculados por SQL (ver abajo) |
| % NOK por hora | Una fila por hora del período | Vista `inspeccion.v_nok_por_hora`, o la tabla `inspeccion.resumen_hora` que llena n8n (W3) |
| Temperatura | Mínima, máxima y promedio del período, en °C | Sensor **sim-th01**, en BigQuery |
| Humedad | Mínima, máxima y promedio del período, en % de humedad relativa | Sensor **sim-th01**, en BigQuery |

**Cómo se calcula el % NOK:** % NOK = NOK / (OK + NOK) × 100, redondeado a un decimal. **Las EMPTY no cuentan**
porque no son un defecto del producto. % OK = OK / (OK + NOK) × 100, así que % OK + % NOK = 100. Si no hubo ninguna
pieza OK ni NOK, el porcentaje queda vacío ("sin datos"), no en cero. Es la misma cuenta de las vistas de PostgreSQL,
del resumen por hora de n8n y de Analytics › Data Producto en QEdge.

**Temperatura y humedad:** las lecturas del sensor **no están en el PostgreSQL de S3**. El KNOT las manda por MQTT y
quedan en **BigQuery** (tabla `qedge.telemetry`, mensajes de tipo `data` del dispositivo `sim-th01`, con `temp` y `hum`
dentro del `payload`). Mínimo, máximo y promedio se calculan con SQL en BigQuery (`MIN`, `MAX`, `AVG`) para el período
del informe. QEdge muestra los mismos valores en Analytics › Datos de dispositivos. Si no hay lecturas del sensor en el
período (KNOT sin señal, sensor desconectado), las filas dicen "sin datos del sensor". Entran en el informe porque la
humedad puede causar óxido y los cambios de temperatura o de luz pueden generar falsos NOK.

## Sección 3 · Eventos

Lo que pasó fuera de lo normal en el período. Campos:

| Campo | Qué es | De dónde sale |
|---|---|---|
| Alertas de NOK alto | Cada alerta del período: hora, lote, piezas, % NOK y umbral | Tabla `inspeccion.alertas` (la llena n8n, workflow W3, cuando el % NOK de la última hora supera `NOK_ALERTA_PCT`, 20 % en la PoC, con al menos `NOK_ALERTA_MIN` piezas OK + NOK) |
| Caídas de equipos | Cada vez que un equipo (nodo pc-01 o KNOT) pasó a **offline** o perdió **3 latidos**: equipo, desde, hasta y duración | Nodo pc-01: tabla `inspeccion.latidos` (latidos de la API y el Last Will `offline` del broker). KNOT: sus latidos en BigQuery (`qedge.telemetry`, mensajes `heartbeat`) |

**Latidos perdidos:** se cuenta una caída cuando llega un latido con `status = 'offline'` o cuando se pierden **3
latidos seguidos**, según el intervalo de latido **de cada equipo**: la caída se cuenta cuando entre dos latidos del
mismo equipo pasan más de 3 × su intervalo. No es un tiempo fijo:

| Equipo | Intervalo de latido | Caída a los |
|---|---|---|
| Nodo **pc-01** | 30 s (`hb_s`, viene dentro de cada latido) | **90 s** sin latido |
| **KNOT** | 1 min | **3 min** sin latido |

La cuenta se hace por SQL (diferencia entre `ts` consecutivos con `lag`): en PostgreSQL para pc-01 y en BigQuery para
el KNOT. Si no hubo alertas ni caídas, la sección lo dice: "sin alertas" y "sin caídas".

## Sección 4 · Diagnóstico

La redacta el asistente. Responde dos cosas:

1. **Qué pasó:** resumen en pocas oraciones con los números de las secciones 2 y 3 (copiados de las consultas, sin
   cambiarlos). Por ejemplo, qué lote o qué hora tuvo el % NOK más alto y si hubo alerta.
2. **Posibles causas:** según los defectos típicos del manual de calidad (rosca dañada, cabeza deformada, óxido,
   largo incorrecto, suciedad) y las condiciones del período (por ejemplo humedad alta y óxido, o muchas EMPTY y un
   problema de cámara). Son hipótesis para revisar, no conclusiones.

Cada afirmación lleva su **fuente citada** (el manual, este formato o la tabla de donde sale el dato). Si algo no
está en la documentación ni en los datos, el Diagnóstico lo dice en vez de suponerlo.

## Sección 5 · Recomendaciones

La redacta el asistente con los pasos de `docs/calidad/manual_tornillos.md`: separar el lote, revisar 10 piezas NOK
a mano, decidir si es un falso NOK, bloquear el lote si el defecto es real y buscar la causa con el supervisor de
turno. Dice también **a quién avisar**, según la tabla del manual (jefe de calidad, supervisor de turno o responsable
del sistema de inspección). Cada recomendación cita el manual.

El informe no libera ni bloquea lotes: la decisión es del jefe de calidad.
