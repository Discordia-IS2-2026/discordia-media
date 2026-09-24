# Cómo probar discordia-media antes de hacer commit


## 0. Activar el entorno virtual

```bash
source .venv/bin/activate
```

## 1. Verificación estática

```bash
ruff check .
```

## 2. Tests con cobertura

```bash
pytest --cov=app --cov-report=term-missing --cov-fail-under=70
```

## 3. Correrlo de verdad y probarlo con `curl`

Necesita un storage S3-compatible real corriendo — MinIO es la opción
local:

```bash
docker run -d -p 9000:9000 -p 9001:9001 \
  -e MINIO_ROOT_USER=discordia -e MINIO_ROOT_PASSWORD=discordia123 \
  coollabsio/minio:latest server /data --console-address ":9001"
```

Crear el bucket una vez (vía la consola web en `http://localhost:9001`,
usuario/clave `discordia`/`discordia123`, o con `mc` por línea de
comandos) antes de seguir.

```bash
STORAGE_ENDPOINT=http://localhost:9000 \
STORAGE_ACCESS_KEY=discordia \
STORAGE_SECRET_KEY=discordia123 \
STORAGE_BUCKET=discordia-media \
STORAGE_PUBLIC_BASE_URL=http://localhost:9000/discordia-media \
uvicorn app.main:app --port 8001
```

En otra terminal:

```bash
curl http://localhost:8001/livez
curl http://localhost:8001/readyz

curl -X POST http://localhost:8001/media/presign \
  -H "Content-Type: application/json" \
  -d '{"purpose":"avatar","content_type":"image/png","size_bytes":1000}'
```

Debería devolver un JSON con `upload_url`, `public_url` y
`object_key`. Copiando `upload_url` se puede subir un archivo real de
prueba:

```bash
curl -X PUT "<upload_url>" -H "Content-Type: image/png" --data-binary @alguna-imagen.png
```

Y confirmar que aparece en el bucket (vía la consola de MinIO).

## 4. Probar con el bucket caído

Apagar el contenedor de MinIO y confirmar que `/readyz` responde `503`
con un mensaje claro, en vez de colgarse.

## 5. `docker compose up --build`

Confirma que las variables de entorno del `docker-compose.yml`
compartido están bien y que el servicio arranca dentro de la red
interna de Docker.

## Checklist resumido

1. `ruff check .`
2. `pytest --cov=app --cov-fail-under=70`
3. Levantar con un MinIO real y probar `/media/presign` con `curl`
4. Confirmar `/readyz` con el bucket caído
5. `docker compose up --build` si se tocó el Dockerfile o las env vars
