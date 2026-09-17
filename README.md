# discordia-media

Servicio de presigned uploads: genera URLs firmadas para que los
clientes suban archivos directo a un bucket S3-compatible, validando tipo y
tamaño según el propósito del archivo.

## Setup local

```bash
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # y completar los valores reales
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
