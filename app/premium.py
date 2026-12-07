import json
import logging
import urllib.error
import urllib.request

from .config import settings

logger = logging.getLogger("discordia-media.premium")

#Ruta de Billing con los beneficios del usuario autenticado (la misma que usa la web).
BENEFITS_PATH = "/billing/me/premium/benefits"


def is_premium(user_id: str | None, authorization: str | None, trace_id: str | None = None) -> bool:
    """Pregunta a Billing si el usuario tiene Premium activo.

    Billing solo exige x-user-id (es un servicio privado detras del gateway); se
    mandan tambien Authorization y el token interno como hace el gateway. Es a prueba de fallas a favor del
    limite estandar: si Billing no responde, devuelve un error o algo
    inesperado, el usuario se trata como NO premium (10 MB) y no se rompe la subida.
    """
    if not user_id:
        return False

    headers = {"x-user-id": user_id, "accept": "application/json"}
    if authorization:
        headers["authorization"] = authorization
    if settings.internal_service_token:
        headers["x-internal-token"] = settings.internal_service_token
    if trace_id:
        headers["x-trace-id"] = trace_id

    request = urllib.request.Request(
        f"{settings.billing_service_url.rstrip('/')}{BENEFITS_PATH}", headers=headers, method="GET"
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.billing_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        logger.warning("No se pudo consultar Premium a Billing, se aplica el limite estandar: %s", exc)
        return False

    # Billing envuelve la respuesta: {"data": {"active": true, "validUntil": ...}}.
    data = payload.get("data") if isinstance(payload, dict) else None
    return isinstance(data, dict) and data.get("active") is True
