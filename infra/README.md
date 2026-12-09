# infra · PostgreSQL + n8n (S3)

Dos contenedores con Docker Compose:

| Servicio | Imagen | Puerto (solo localhost) | Volumen |
|---|---|---|---|
| `postgres` | `postgres:19.0` | 127.0.0.1:5433 (\*) | `aiops_pgdata` |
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
```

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
