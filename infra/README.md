# infra · PostgreSQL + n8n (S3)

Dos contenedores con Docker Compose:

| Servicio | Imagen | Puerto (solo localhost) | Volumen |
|---|---|---|---|
| `postgres` | `pgvector/pgvector:1.0.0-pg19` (PostgreSQL 19.0 + pgvector) | 127.0.0.1:5433 (\*) | `aiops_pgdata` |
| `n8n` | `n8nio/n8n:3.5.5` | 127.0.0.1:5678 | `aiops_n8ndata` |

(\*) En el PC el 5432 ya lo usa el servicio `PostgreSQL_For_Odoo`, así que el contenedor se publica en
5433 (`POSTGRES_PORT_HOST` en `.env`). Dentro de Docker (n8n → postgres) sigue siendo 5432.

n8n guarda sus workflows y ejecuciones en el mismo PostgreSQL (`DB_TYPE=postgresdb`). Mosquitto sigue
en el PC: desde n8n se llega como `host.docker.internal:1883`.

Necesita Docker Desktop. Todos los comandos se corren en PowerShell **desde la carpeta `infra`**,
porque ahí Compose lee `docker-compose.yml` y `.env`:

```powershell
cd C:\aindustrial-ops\infra
```

## Primera vez

```powershell
Copy-Item .env.example .env   # después cambiar POSTGRES_PASSWORD y N8N_ENCRYPTION_KEY
docker compose up -d
docker compose ps             # los dos tienen que quedar "healthy"
```

Abrir <http://localhost:5678> y crear el usuario dueño de n8n (queda solo en este PC).

`infra/.env` no va a git. `N8N_ENCRYPTION_KEY` se fija una vez: si cambia, n8n no puede leer las
credenciales que ya tenía guardadas.

## Levantar y parar

```powershell
docker compose up -d          # levanta (o aplica cambios del compose / .env)
docker compose stop           # para sin borrar nada
docker compose start          # vuelve a levantar lo parado
docker compose down           # para y borra los contenedores; los volúmenes (datos) quedan
docker compose restart n8n    # por ejemplo después de cambiar NOK_ALERTA_PCT en .env
```

`docker compose down -v` **borra los volúmenes**: se pierden la base y los workflows. Antes, respaldar.

## Ver logs

```powershell
docker compose logs -f n8n            # Ctrl+C para salir
docker compose logs --tail 100 postgres
```

## Entrar a la base

```powershell
docker compose exec postgres psql -U aiops -d aiops
```

(Con otro usuario o base, usar los valores de `.env`.)

## Schema de inspección (`sql/`)

Los datos de inspección van en el schema `inspeccion` (n8n usa `public`). `sql/` está montada en
`/docker-entrypoint-initdb.d`: sus `.sql` corren solos, en orden alfabético, **solo cuando el volumen es
nuevo** (después de un `down -v`).

Para aplicarlos a una base que ya existe (son idempotentes, se pueden correr de nuevo):

```powershell
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/01_schema.sql
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/02_vistas.sql
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/03_rag.sql   # S4: pgvector, schema rag
docker compose exec -T -e POSTGRES_LECTURA_PASSWORD postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/04_lectura.sql   # S4: usuario aiops_lectura
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/05_informes.sql  # S4: inspeccion.informes
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/06_acciones.sql  # S5: inspeccion.acciones
docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/07_acciones_mqtt.sql  # S5: publicado_en
```

S4 agrega:
- `04_lectura.sql`: usuario `aiops_lectura`, de solo lectura (`default_transaction_read_only`), con SELECT sobre `inspeccion`.
  Lo usa el agente. La clave sale de `POSTGRES_LECTURA_PASSWORD` en `.env` (el compose la pasa al contenedor);
  si está vacía, el agente usa el usuario principal en modo solo lectura.
- `05_informes.sql`: tabla `inspeccion.informes` (una fila por informe de `tools/informe.py`: resumen en JSON, texto,
  ruta del PDF, modelo y costo). No toca las tablas de S3. Hacer un respaldo antes de aplicarla (ver abajo).

S5 agrega:
- `06_acciones.sql`: tabla `inspeccion.acciones` (propuesta del agente, revisión del segundo agente y decisión de
  una persona: `pendiente` | `aprobada` | `rechazada`, quién, cuándo, versión del manual, modelo y costo). Una sola
  propuesta por alerta (índice único parcial en `alerta_id`). `aiops_lectura` solo la lee. No toca las tablas de S3
  ni de S4. Hacer un respaldo antes de aplicarla (ver abajo).
- `07_acciones_mqtt.sql`: columna `publicado_en` en `inspeccion.acciones` (cuándo salió por MQTT la acción
  aprobada; null = falta publicar, `tools/acciones.py publicar` la reintenta). Hacer un respaldo antes.

## n8n: credenciales y workflows (`n8n/`)

| Workflow | Escucha (qos 1) | Hace |
|---|---|---|
| `W1 piezas` (`n8n/w1_piezas.json`) | `planta/linea1/inspeccion`, `planta/linea1/inspeccion/lote` | separa el lote en piezas → INSERT en `inspeccion.piezas` (sin duplicados) |
| `W2 latidos` (`n8n/w2_latidos.json`) | `planta/linea1/nodos/+/estado` | ignora mensajes vacíos → INSERT en `inspeccion.latidos` |
| `W3 resumen` (`n8n/w3_resumen.json`) | cada hora en el minuto 5 (y "Correr a mano") | recalcula las 2 últimas horas cerradas en `resumen_hora` (UPSERT) → alerta de % NOK de la última hora en `alertas` |

Los workflows apuntan a tres credenciales por id. Hay que crearlas **con esos ids** (por CLI, abajo); si se
crean desde la UI tienen otro id y hay que elegirlas a mano en cada nodo.

| id | Nombre | Tipo | Datos |
|---|---|---|---|
| `s3postgres000001` | Postgres aiops | postgres | host `postgres`, puerto 5432, base/usuario/clave de `.env` |
| `s3mqttpiezas0001` | MQTT n8n-s3 (piezas) | mqtt | host `host.docker.internal`, 1883, client id `n8n-s3`, Clean Session apagado |
| `s3mqttlatidos001` | MQTT n8n-s3-latidos | mqtt | igual, client id `n8n-s3-latidos` |

> Cada workflow tiene su propio client id: si dos clientes usan el mismo, Mosquitto desconecta a uno cada
> vez que entra el otro. Con Clean Session apagado y client id fijo, Mosquitto guarda los mensajes qos 1
> mientras n8n está caído y se los entrega al volver.

**1. Credenciales.** Crear un archivo **fuera del repo** (tiene la clave), por ejemplo `$env:TEMP\cred_s3.json`,
con la clave real de `POSTGRES_PASSWORD`:

```json
[
 {"id":"s3postgres000001","name":"Postgres aiops","type":"postgres",
  "data":{"host":"postgres","port":5432,"database":"aiops","user":"aiops","password":"<POSTGRES_PASSWORD>","ssl":"disable"}},
 {"id":"s3mqttpiezas0001","name":"MQTT n8n-s3 (piezas)","type":"mqtt",
  "data":{"protocol":"mqtt","host":"host.docker.internal","port":1883,"clean":false,"clientId":"n8n-s3","ssl":false}},
 {"id":"s3mqttlatidos001","name":"MQTT n8n-s3-latidos","type":"mqtt",
  "data":{"protocol":"mqtt","host":"host.docker.internal","port":1883,"clean":false,"clientId":"n8n-s3-latidos","ssl":false}}
]
```

```powershell
docker cp $env:TEMP\cred_s3.json aiops-n8n-1:/tmp/cred_s3.json
docker compose exec -T n8n n8n import:credentials --input=/tmp/cred_s3.json   # n8n las cifra con N8N_ENCRYPTION_KEY
docker compose exec -T -u root n8n rm /tmp/cred_s3.json
Remove-Item $env:TEMP\cred_s3.json
```

**2. Workflows.** Importar y publicar (activar):

```powershell
docker cp n8n/w1_piezas.json aiops-n8n-1:/tmp/w1_piezas.json
docker cp n8n/w2_latidos.json aiops-n8n-1:/tmp/w2_latidos.json
docker cp n8n/w3_resumen.json aiops-n8n-1:/tmp/w3_resumen.json
docker compose exec -T n8n n8n import:workflow --input=/tmp/w1_piezas.json
docker compose exec -T n8n n8n import:workflow --input=/tmp/w2_latidos.json
docker compose exec -T n8n n8n import:workflow --input=/tmp/w3_resumen.json
docker compose exec -T n8n n8n publish:workflow --id=s3W1piezas000001
docker compose exec -T n8n n8n publish:workflow --id=s3W2latidos00001
docker compose exec -T n8n n8n publish:workflow --id=s3W3resumen00001
```

**3. Probar** (desde `infra/`): `..\.venv\Scripts\python ..\tools\s3_check.py` (W1 y W2) y
`..\.venv\Scripts\python ..\tools\s3_check.py --resumen` (W3) → `RESULTADO: PASA`.

### W3: resumen por hora y alerta de % NOK

El SQL está también en `sql/resumen_hora.sql` (como `PREPARE`, para que no corra en el init).

- **Resumen:** a las hh:05 recalcula las 2 últimas horas cerradas (por si llegan piezas tarde) y hace UPSERT
  en `resumen_hora`. Hora en America/Montevideo, `lot` vacío como `''`, `pct_nok = nok / (ok + nok) * 100`.
- **Alerta:** para la última hora cerrada, si `ok + nok >= NOK_ALERTA_MIN` y `pct_nok > NOK_ALERTA_PCT`,
  escribe en `alertas`. Una sola alerta por nodo, lote y hora (correr W3 de nuevo no la repite).
- **Cambiar el umbral:** editar `NOK_ALERTA_PCT` / `NOK_ALERTA_MIN` en `.env` y `docker compose up -d`
  (recrea n8n con los valores nuevos; los workflows no se tocan).
- **Correr W3 a mano:** en la UI, botón *Execute workflow* (usa el nodo "Correr a mano"), o por CLI:

```powershell
# El n8n que corre ya usa el puerto 5679 del task broker: la ejecución por CLI necesita otro.
docker compose exec -T -e N8N_RUNNERS_BROKER_PORT=5690 n8n n8n execute --id=s3W3resumen00001
```

**Exportar después de cambiar un workflow en la UI** (y quitar del JSON lo propio de esta instalación:
dejar solo `id`, `name`, `nodes`, `connections`, `settings` y `active: false`):

```powershell
docker compose exec -T n8n n8n export:workflow --id=s3W1piezas000001 --pretty --output=/tmp/w1_piezas.json
docker cp aiops-n8n-1:/tmp/w1_piezas.json n8n/w1_piezas.json
```

La primera vez que se abre <http://localhost:5678>, n8n pide crear la cuenta de dueño (queda en la base).

## Respaldar la base

Guarda la base entera (datos de inspección y lo de n8n) en `infra/backups/`, que tampoco va a git:

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$f = "backups/aiops_$(Get-Date -Format yyyyMMdd_HHmm).dump"
docker compose exec -T postgres pg_dump -U aiops -d aiops -Fc > $f
```

> Usar `-Fc` (formato custom) y PowerShell 7: en Windows PowerShell 5.1 la redirección `>` cambia la
> codificación y rompe el archivo. Si hace falta 5.1, usar `cmd /c "docker compose exec -T postgres pg_dump -U aiops -d aiops -Fc > $f"`.

## Restaurar

Restaura sobre la base existente, reemplazando lo que haya (n8n se para para que no escriba mientras tanto):

```powershell
docker compose stop n8n
Get-Content $f -AsByteStream -ReadCount 0 | docker compose exec -T postgres pg_restore -U aiops -d aiops --clean --if-exists
docker compose start n8n
```

Las credenciales de n8n del respaldo solo se leen con la misma `N8N_ENCRYPTION_KEY`.
