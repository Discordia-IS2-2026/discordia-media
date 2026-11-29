import os

#Lee variables de entorno, si falta alguna, el programa no arranca
#Define cuanto pesa cada tipo de archivo permitido y que formatos acepta
class Settings:
    storage_endpoint: str = os.environ["STORAGE_ENDPOINT"]
    storage_public_endpoint: str = os.environ["STORAGE_PUBLIC_ENDPOINT"]
    storage_access_key: str = os.environ["STORAGE_ACCESS_KEY"]
    storage_secret_key: str = os.environ["STORAGE_SECRET_KEY"]
    storage_bucket: str = os.environ["STORAGE_BUCKET"]
    storage_public_base_url: str = os.environ["STORAGE_PUBLIC_BASE_URL"]

    #Billing decide quien es Premium. Media solo le pregunta (ver app/premium.py).
    billing_service_url: str = os.environ.get("BILLING_SERVICE_URL", "http://billing:4060")
    #Mismo secreto servicio-a-servicio que usa el gateway; si esta vacio no se manda.
    internal_service_token: str | None = os.environ.get("INTERNAL_SERVICE_TOKEN") or None
    billing_timeout_seconds: float = float(os.environ.get("BILLING_TIMEOUT_SECONDS", "2"))

    #Límites del RNF: 5 MB para avatares/íconos/banners/emojis, 10 MB para adjuntos
    #(también los videos, por ahora). Con Premium los adjuntos llegan a 50 MB.
    #El banner del servidor sigue las reglas del ícono, por analogía con el RNF.
    max_bytes_by_purpose: dict[str, int] = {
        "avatar": 5 * 1024 * 1024,
        "server_icon": 5 * 1024 * 1024,
        "server_banner": 5 * 1024 * 1024,
        "emoji": 5 * 1024 * 1024,
        "attachment": 10 * 1024 * 1024,
    }

    #Solo los propositos que tienen un limite mayor para Premium. El resto usa max_bytes_by_purpose.
    premium_max_bytes_by_purpose: dict[str, int] = {
        "attachment": 50 * 1024 * 1024,
    }

    allowed_types_by_purpose: dict[str, set[str]] = {
        "avatar": {"image/jpeg", "image/png", "image/webp"},
        "server_icon": {"image/jpeg", "image/png", "image/webp"},
        "server_banner": {"image/jpeg", "image/png", "image/webp"},
        "emoji": {"image/png", "image/webp", "image/gif"},
        "attachment": {
            "image/jpeg",
            "image/png",
            "image/webp",
            "image/gif",
            "application/pdf",
            "text/plain",
            "application/zip",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "video/mp4",
            "video/webm",
            "video/quicktime",
        },
    }


settings = Settings()
