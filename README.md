# API de La Elotiza

Backend del POS con FastAPI, SQLAlchemy 2 y Alembic: login con PIN, catálogo
administrable, órdenes, comanda, cobro, cocina y corte de caja. Requiere
Python 3.12 o superior y uv.

Para iniciar la API en desarrollo, ejecuta estos comandos desde la raíz del repositorio.

```bash
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked cargar-menu
uv run --locked app --reload
```

- API: http://127.0.0.1:8000
- Documentación interactiva: http://127.0.0.1:8000/docs
- Salud del proceso: `GET /health`, devuelve `{"status":"ok"}`.

Para verificar el código, el formato y las pruebas, ejecuta lo siguiente.

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```

Para iniciar el servidor sin recarga automática, usa `uv run --locked app`.
El comando acepta `--host` y `--port` para configurar el servidor.

La API es un proyecto empaquetado con `uv_build`, con código en
`src/la_elotiza_api/`. El comando `app` se registra en `[project.scripts]`
de `pyproject.toml` y uv instala el paquete en el entorno automáticamente.

`uv` crea el entorno aislado en `.venv/`. Guardar `uv.lock` en Git
para reproducir las dependencias. Agregar dependencias con `uv add` desde
esta carpeta (o `uv add --dev` para herramientas de desarrollo).

El endpoint de salud solo verifica que la aplicación responde.

## Base de datos y configuración

SQLAlchemy 2 con migraciones de Alembic. Soporta PostgreSQL con Psycopg 3
para despliegue y SQLite para desarrollo. Sin configuración usa SQLite en
`la_elotiza.db` en la raíz del repositorio (ignorada por Git).

```bash
uv run alembic upgrade head                              # aplicar migraciones
uv run alembic revision --autogenerate -m "descripción"  # al cambiar modelos
uv run alembic check                                     # modelos == migraciones
```

| Variable | Por defecto | Uso |
| --- | --- | --- |
| `LA_ELOTIZA_DATABASE_URL` | `sqlite:///./la_elotiza.db` | Base de datos (SQLAlchemy) |
| `DATABASE_URL` | vacío | Alternativa del hosting, si no se define `LA_ELOTIZA_DATABASE_URL` |
| `LA_ELOTIZA_ZONA_HORARIA` | `America/Mexico_City` | Fechas de ticket, comanda y corte |
| `LA_ELOTIZA_CORS_ORIGINS` | `http://localhost:3000` | Orígenes del frontend, separados por coma |
| `LA_ELOTIZA_ADMIN_NOMBRE` / `LA_ELOTIZA_ADMIN_PIN` | `Encargado` / `1234` | Encargado inicial |
| `LA_ELOTIZA_SESION_HORAS` | `14` | Duración del token de sesión |
| `LA_ELOTIZA_FONDO_CAJA` | `500` | Fondo si al abrir turno no se indica |
| `LA_ELOTIZA_DATOS_TRANSFERENCIA` | vacío | Banco/CLABE que se agrega al mensaje de WhatsApp |

Los importes se guardan como centavos enteros (`tipos.Dinero`) y las fechas
en UTC (`tipos.FechaUTC`). Los servicios lanzan errores de `errores.py` y
`main.py` los convierte en respuestas `{"detail", "errores"}`.

### PostgreSQL local

Con Docker en ejecución:

```bash
docker compose up -d --wait
export LA_ELOTIZA_DATABASE_URL='postgresql://elotiza:elotiza_local@localhost:5432/la_elotiza'
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked cargar-menu
uv run --locked app --reload
```

El volumen `postgres_data` conserva la base al detener el contenedor con
`docker compose stop`. El usuario y contraseña de `compose.yaml` son solo
para desarrollo local. `.env.example` muestra las variables; la aplicación
no carga archivos `.env` automáticamente: expórtalas en el shell o
configúralas en tu hosting.

Se aceptan URLs `postgres://`, `postgresql://` y `postgresql+psycopg://`.
La API, Alembic y el comando de semilla usan el mismo driver y configuración.
PostgreSQL comprueba las conexiones antes de reutilizarlas y mantiene hasta
10 conexiones por proceso (5 en el pool y 5 adicionales).

### Supabase y Neon

Ambos pueden alojar PostgreSQL; el backend FastAPI se despliega por separado.
No se necesita el SDK de Supabase: SQLAlchemy se conecta directamente a la base.

Para Supabase, crea un proyecto y copia la URL en **Connect**. Para un backend
persistente, usa **Direct connection** si el hosting tiene IPv6, o **Session
pooler** (puerto 5432) si usa IPv4. Copia exactamente el host y usuario que
muestra el panel; el pooler usa un usuario como `postgres.PROJECT_REF`.
Esta configuración está pensada para conexión directa o modo sesión;
el pooler en modo transacción requiere otra configuración del driver.

```bash
export LA_ELOTIZA_DATABASE_URL='postgresql://USUARIO:CONTRASENA@HOST:5432/postgres?sslmode=require'
uv run --locked alembic upgrade head
uv run --locked cargar-menu
```

Sustituye los marcadores por los valores del proyecto. Codifica los caracteres
especiales de la contraseña para una URL (`@` como `%40`, por ejemplo).
Para Neon, copia su connection string con SSL y úsala en la misma variable.
Las migraciones se ejecutan una vez por despliegue, antes de arrancar la API:

```bash
uv run --locked app --host 0.0.0.0 --port "$PORT"
```

`PORT` debe ser el puerto indicado por tu hosting. Configura también
`LA_ELOTIZA_CORS_ORIGINS`, `LA_ELOTIZA_ADMIN_NOMBRE` y un
`LA_ELOTIZA_ADMIN_PIN` propio antes del primer arranque.
La URL de la base es un secreto del backend. En Supabase, desactiva la
**Data API** si solo accedes mediante FastAPI: las migraciones de este
proyecto no configuran políticas RLS para acceso desde el navegador.

Cambiar la URL no transfiere los datos de SQLite: la base PostgreSQL comienza
vacía y `cargar-menu` carga el catálogo inicial. Si necesitas conservar ventas
o usuarios existentes, prepara una transferencia de datos antes de cambiar
el backend en producción.

Referencias: [conexiones de Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres),
[planes de Supabase](https://supabase.com/pricing) y [planes de Neon](https://neon.com/pricing).

### Pruebas con PostgreSQL

```bash
uv run --locked pytest --postgres-url='postgresql://elotiza:elotiza_local@localhost:5432/la_elotiza'
```

Cada prueba que usa la aplicación crea un esquema temporal, aplica todas las
migraciones y elimina ese esquema al terminar. El usuario de pruebas necesita
permiso para crear esquemas; usa una base local o dedicada a pruebas con
conexión directa o de sesión. Las pruebas unitarias de tipos conservan SQLite
en memoria. Sin `--postgres-url`, toda la suite usa SQLite en memoria.

## Sesión y equipo

En el primer arranque, si no hay usuarios, se crea un **encargado inicial**
con `LA_ELOTIZA_ADMIN_NOMBRE` / `LA_ELOTIZA_ADMIN_PIN`. Cambia esos valores
antes de usar la API en el local.

- `GET /auth/usuarios` — nombres para la pantalla de inicio (sin sesión).
- `POST /auth/login` `{usuario_id, pin}` → `{token, expira_en, usuario}`.
  Tras 5 PIN incorrectos el usuario se bloquea 5 minutos (429).
- `POST /auth/logout`, `GET /auth/yo`.
- `GET/POST /equipo`, `DELETE /equipo/{id}` — solo encargado. Quitar a
  alguien es una baja lógica y cierra sus sesiones.

Las rutas protegidas piden `Authorization: Bearer <token>`. Los PIN se
guardan con hash PBKDF2 y de los tokens solo se guarda su hash.

## Catálogo y menú

```text
Categoría → Producto → Presentación (tamaño con precio)
                     ↘ Liga → Grupo de modificadores → Modificador (opción con precio)
```

Una **liga** pega un grupo a un producto con sus reglas:

| Campo | Para qué | Ejemplo del menú |
| --- | --- | --- |
| `minimo` / `maximo` | Cuántas opciones se eligen | Supremo: 2 y 2 sabritas |
| `incluidas` | Cuántas van sin costo (las más baratas) | Sabriramen: 1 topping incluido |
| `presentacion_id` | El grupo solo aplica con ese tamaño | Sabriesquite 20 oz admite Tostitos |
| `excluidos` | Opciones del grupo que no se ofrecen | Elote tradicional sin tocino |

El precio de una pieza es el de la presentación (o el del producto) más la
suma de las opciones elegidas, menos las incluidas.

- `GET /menu` — categorías → productos activos con presentaciones y grupos.
- `POST /menu/cotizar` `{producto_id, presentacion_id?, modificadores: [ids], cantidad}`
  → precio y texto de detalle; 422 con `errores` si falta algo obligatorio.
- `PUT /menu/productos/{id}/disponible`, `PUT /menu/modificadores/{id}/disponible`
  — marcar agotados (cualquier usuario).
- `/catalogo/*` — altas y cambios de categorías, productos, presentaciones,
  grupos, opciones y ligas (solo encargado). Nada se borra: se desactiva con
  `activo=false`.

El comando `uv run cargar-menu` carga el menú inicial de `semilla.py` solo
si el catálogo está vacío.

## Turno, órdenes y comanda

Una orden vive dentro de un **turno** (la jornada de caja). Solo puede haber
un turno abierto y sin él no se levantan órdenes.

- `POST /turnos` `{fondo?}` — abre el turno; `GET /turnos/actual`.
- `POST /ordenes` `{cliente?}` — nueva orden; `PATCH /ordenes/{id}` cambia el cliente.
- `POST /ordenes/{id}/items` `{producto_id, presentacion_id?, modificadores: [ids], cantidad, nota}`.
- `PATCH /ordenes/{id}/items/{item_id}` `{cantidad?, nota?, personalizacion?}` —
  `personalizacion` reemplaza presentación y modificadores completos.
- `DELETE /ordenes/{id}/items/{item_id}`.
- `POST /ordenes/{id}/confirmar` — genera la comanda con el folio de la orden.
  Exige productos y nombre del cliente. Si después cambia algo, la orden queda
  con `comanda_al_dia=false` y al confirmar de nuevo sale la versión siguiente.
- `GET /ordenes/{id}/comanda`, `POST /ordenes/{id}/cancelar`.
- `GET /ordenes?filtro=en_preparacion|entregadas|canceladas|todas` — órdenes del turno abierto.

Estados de una orden: `abierta` (editable) → `cerrada` (cobrada) o `cancelada`.
Cada producto de la orden guarda copia de su nombre, presentación, opciones y
precio, así que cambiar el catálogo no altera órdenes ya levantadas.

## Cobro, ticket y cocina

- `GET /ordenes/{id}/transferencia?telefono=` — concepto único
  (`ELO-DDMM-0001-NOMBRE`, sin acentos), mensaje y liga `wa.me` para
  mandárselo al cliente.
- `POST /ordenes/{id}/cobro` `{metodo, recibido?, whatsapp_enviado?}` — registra
  el pago, cierra la orden y devuelve el ticket. En efectivo calcula el
  cambio; si se omite `recibido` se toma el total exacto. Exige que la
  comanda esté al día.
- `GET /ordenes/{id}/ticket` — para reimprimir.
- `PUT /ordenes/{id}/items/{item_id}/preparado` y `PUT /ordenes/{id}/preparado`
  `{preparado}` — cocina marca uno o todos los productos.
- `PUT /ordenes/{id}/entrega` `{entregada}` — solo órdenes cobradas; con
  `false` se reabre.

Comanda y ticket incluyen `texto`: el contenido ya formateado a 32 columnas
para impresora térmica de 58 mm. El frontend solo lo manda a imprimir.

## Corte de caja

- `GET /turnos/actual/corte?efectivo_contado=` — calcula el corte sin cerrar:
  total vendido, efectivo, transferencias, fondo, efectivo esperado
  (fondo + ventas en efectivo), contado y diferencia. Las órdenes canceladas
  no cuentan.
- `POST /turnos/actual/cierre` `{efectivo_contado}` — cierra el turno y
  devuelve el corte con su `texto` para imprimir. Responde 409 con los folios
  si quedan órdenes sin cobrar o cancelar.
- `GET /turnos/{id}/corte` — reimprime el corte de un turno cerrado.

## Estructura

```text
src/la_elotiza_api/
├── main.py        # create_app(): routers, CORS y manejo de errores
├── config.py      # Settings desde variables de entorno
├── db.py          # motor, sesiones y Base
├── tipos.py       # Dinero (centavos enteros) y FechaUTC
├── models.py      # tablas de usuarios, catálogo, turnos, órdenes y pagos
├── schemas.py     # entrada/salida (Pydantic)
├── deps.py        # sesión de base, usuario actual, encargado
├── errores.py     # errores de dominio → códigos HTTP
├── seguridad.py   # hash de PIN (PBKDF2) y de tokens
├── semilla.py     # menú inicial (`uv run cargar-menu`)
├── servicios/     # lógica de negocio, sin HTTP
└── routers/       # endpoints delgados que llaman a servicios
migrations/        # Alembic (una migración por sprint con tablas)
tests/             # pytest con SQLite en memoria
```

Los routers solo traducen HTTP ↔ servicios; las reglas viven en `servicios/`
y se prueban de punta a punta desde `tests/`.

El avance por sprints y la cobertura de requisitos están en
[SPRINTS.md](SPRINTS.md).
