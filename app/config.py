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

    #Límites del RNF: 5 MB para avatares/íconos/banners/emojis, 10 MB para adjuntos
    #(también los videos, por ahora).
    #El banner del servidor sigue las reglas del ícono, por analogía con el RNF.
    max_bytes_by_purpose: dict[str, int] = {
        "avatar": 5 * 1024 * 1024,
        "server_icon": 5 * 1024 * 1024,
        "server_banner": 5 * 1024 * 1024,
        "emoji": 5 * 1024 * 1024,
        "attachment": 10 * 1024 * 1024,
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
            "application/pdf",
            "video/mp4",
            "video/webm",
            "video/quicktime",
        },
    }


settings = Settings()
