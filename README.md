# discordia-media

Servicio de presigned uploads: genera URLs firmadas para que los
clientes suban archivos directo a un bucket S3-compatible (MinIO en
desarrollo, Google Cloud Storage en producción), validando tipo y
tamaño según el propósito del archivo.

## Setup local

```bash
# 1. Crear el entorno virtual
python3 -m venv .venv

# 2. Activarlo (esto sí se repite, cada vez que abras una terminal nueva)
source .venv/bin/activate

# 3. Instalar las dependencias dentro del entorno ya activado
pip install -r requirements.txt -r requirements-dev.txt

# 4. Variables de entorno
cp .env.example .env   # y completar los valores reales

# 5. Levantar el servidor
uvicorn app.main:app --reload --port 8001
```

## Comandos disponibles

| Comando | Qué hace |
|---|---|
| `uvicorn app.main:app --reload --port 8001` | Levanta el servidor con recarga automática |
| `ruff check .` | Corre el linter |
| `pytest --cov=app --cov-fail-under=70` | Corre los tests con gate de cobertura |

## Antes de hacer commit

Ver [`docs/TEST-GUIDE.md`](./docs/TEST-GUIDE.md).

## Estructura del repo

Ver [`docs/FILES.md`](./docs/FILES.md) para una descripción de qué hace
cada archivo.
