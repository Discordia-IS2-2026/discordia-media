# discordia-media — guía de archivos

## Resumen en una frase

`discordia-media` genera URLs firmadas para que los clientes suban
archivos **directo a un bucket** (MinIO en desarrollo,
Google Cloud Storage en producción), validando tipo y tamaño antes de
firmar, sin que ningún binario pase por este ni por ningún otro backend
de negocio.

---

## `requirements.txt`

**Qué hace**: lista las dependencias de producción — `fastapi`, 
`uvicorn` (el servidor que efectivamente ejecuta la
app), `boto3` (cliente oficial de AWS/S3, que usamos para hablar con
MinIO/GCS), `pydantic` (validación de datos).

**Ejemplo**: `pip install -r requirements.txt` lee este archivo y
descarga cada paquete en la versión exacta indicada.

## `requirements-dev.txt`

**Qué hace**: dependencias que solo hacen falta para *desarrollar* el
servicio (`pytest`, `pytest-cov`, `httpx` — que usa el cliente de tests
de FastAPI por debajo —, `ruff` para lint). Separado de
`requirements.txt` a propósito: la imagen Docker de producción nunca
instala estos paquetes, para que quede más liviana.

## `.env.example`

**Qué hace**: plantilla de las 5 variables de entorno que el servicio
necesita (endpoint del bucket, credenciales, nombre del bucket, URL
pública base). El archivo real (`.env`) nunca se sube al repo.

## `.gitignore`

**Qué hace**: le dice a Git qué no versionar — cachés de Python
(`__pycache__/`), reportes de cobertura, y el `.env` real. 

---

## `app/config.py`

**Qué hace**: el único archivo que lee variables de entorno
directamente (`os.environ[...]`, sin valor por default). Si falta
alguna, el proceso **ni arranca** — falla fuerte y claro, en vez de
arrancar a medias. Define también, como diccionarios, cuánto pesa el
límite máximo y qué formatos están permitidos **según el propósito**
del archivo (`avatar`, `server_icon`, `server_banner`, `emoji`, `attachment`) — esto
existe porque el RNF fija límites distintos según qué se sube (5 MB
vs. 10 MB).

**Ejemplo**: si alguien pide subir un `avatar` de más de 5 MB, este
archivo es el que define ese número `5 * 1024 * 1024` contra el que se
compara.


## `app/schemas.py`

**Qué hace**: define, con Pydantic, la forma exacta del request
(`purpose`, `content_type`, `size_bytes`) y de la respuesta
(`upload_url`, `public_url`, `object_key`, `expires_in_seconds`).
`Purpose = Literal["avatar", "server_icon", "server_banner", "emoji", "attachment"]`
restringe los valores posibles a nivel de tipo — si alguien manda
`"purpose": "wallpaper"`, FastAPI rechaza el request con un `422`
**antes** de que la lógica de negocio lo vea.

**Ejemplo**: `PresignRequest(purpose="avatar", content_type="image/png", size_bytes=1000)`
es válido; `PresignRequest(purpose="wallpaper", ...)` ni siquiera
construye el objeto, tira un error de validación.

## `app/storage.py`

**Qué hace**: la lógica de bajo nivel contra el bucket.
`build_object_key` genera un nombre de archivo propio con UUID —
**nunca** usa el nombre que mandó el cliente, para evitar colisiones y
que alguien intente manipular la ruta del archivo. `generate_upload_url`
le pide a `boto3` que firme una URL de tipo `PUT`, válida por 5
minutos — esa es la "URL presignada": ya trae la autorización
incluida, así el cliente puede subir directo sin tener las
credenciales reales del bucket. El tamaño declarado (`ContentLength`)
entra en la firma: si el `PUT` manda otro tamaño, el storage lo rechaza,
así el límite por purpose vale también para lo que de verdad se sube.
`head_object` devuelve el tamaño y el tipo reales de un objeto ya subido
(o `None` si no existe). `build_public_url` arma la URL final
para guardar en otro servicio (ej. el perfil de un usuario).
`delete_object` borra un archivo — se usa para no dejar huérfanos
cuando alguien reemplaza su avatar.

**Ejemplo**: `build_object_key("avatar", "image/png")` devuelve algo
como `avatar/3f9a1c2e-....png` — nunca `mi-foto-de-perfil.png`.

## `app/premium.py`

**Qué hace**: `is_premium(user_id, authorization, trace_id)` le pregunta a
Billing (`GET /billing/me/premium/benefits`) si el usuario tiene Premium
activo. Billing responde `{"data": {"active": true, ...}}`; solo exige el
header `x-user-id` (el gateway lo inyecta desde el JWT), y se mandan también
`Authorization` y `x-internal-token` como hace el gateway. Si Billing no
responde, tarda más de `BILLING_TIMEOUT_SECONDS` o devuelve algo inesperado,
el usuario se trata como NO Premium (límite de 10 MB): falla del lado seguro.
`POST /media/presign` solo consulta a Billing cuando el archivo declarado
supera el límite estándar, así que los archivos chicos no dependen de Billing.

## `app/main.py`

**Qué hace**: expone los endpoints HTTP reales. `POST /media/presign`
valida tipo y tamaño (usando `config.py`), y si pasa, llama a
`storage.py` para generar la URL firmada. `GET /media/objects/{object_key}`
devuelve `size_bytes` y `content_type` reales de un archivo subido (404 si
no existe): messaging lo usa para validar los adjuntos de un mensaje.
`POST /media/copy` (`{"object_key": "attachment/..."}`) copia un adjunto en el
storage con una key nueva y devuelve `object_key` y `public_url` (404 si no existe,
422 si no es un adjunto): messaging lo usa al reenviar un mensaje, para que el
reenviado tenga su propia copia. Es interno: el gateway no la expone.
`DELETE /media/{object_key}` borra un archivo. `GET /livez` responde `200` sin tocar nada externo.
`GET /readyz` sí llama a `head_bucket` contra el storage real — si no
responde, da `503` con el motivo, en vez de colgarse o mentir que está
bien.

**Ejemplo**: una request a `/media/presign` con un archivo de 6 MB de
tipo `avatar` recibe `422` con el mensaje *"El archivo supera el
máximo de 5 MB..."* — nunca llega a pedirle nada a `storage.py`.

---

## `tests/conftest.py`

**Qué hace**: `conftest.py` es un nombre especial que `pytest` reconoce
automáticamente — corre **antes** de cualquier test del directorio.
Acá setea variables de entorno falsas (con `setdefault`, para no pisar
valores reales si existieran) para que `config.py` no se caiga por
falta de configuración al importar la app en los tests.

## `tests/test_media.py`

**Qué hace**: los casos de prueba automatizados — 8 en total.
Verifican: rechazo por formato no soportado, rechazo por tamaño
excedido, el caso exitoso (con `unittest.mock.patch` para no llamar a
un bucket real), que los 4 propósitos documentados funcionen, los dos
health checks por separado (sano y caído), y que el borrado le pase la
key correcta a `storage.py`.

**Ejemplo**: `test_readyz_falla_con_503_cuando_el_bucket_no_responde`
simula que `head_bucket` explota, y confirma que el endpoint responde
`503` con un mensaje explicativo — sin este test, un bug ahí podría
pasar desapercibido hasta que el bucket realmente fallara en
producción.

## `Dockerfile`

**Qué hace**: instrucciones para construir la imagen del servicio.
Más simple que la del Gateway, instala dependencias, copia el
código, y expone el puerto 8001.

## `.github/workflows/ci.yml`

**Qué hace**: corre automáticamente en cada push/PR contra `main` —
instala dependencias, corre `ruff check .` (lint), y corre `pytest`
con el gate de cobertura integrado en una sola flag
(`--cov-fail-under=70`) — más simple que el equivalente en Node, que
necesitaba un paso aparte para leer el JSON de cobertura a mano.
