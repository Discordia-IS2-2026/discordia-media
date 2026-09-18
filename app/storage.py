import uuid

import boto3
from botocore.client import Config

from .config import settings


_client = boto3.client(
    "s3",
    endpoint_url=settings.storage_endpoint,
    aws_access_key_id=settings.storage_access_key,
    aws_secret_access_key=settings.storage_secret_key,
    config=Config(signature_version="s3v4"),
)

PRESIGN_EXPIRATION_SECONDS = 300  # 5 minutos para completar la subida


def build_object_key(purpose: str, content_type: str) -> str:
    extension = content_type.split("/")[-1]
    return f"{purpose}/{uuid.uuid4()}.{extension}"


def generate_upload_url(object_key: str, content_type: str) -> str:
    return _client.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": settings.storage_bucket,
            "Key": object_key,
            "ContentType": content_type,
        },
        ExpiresIn=PRESIGN_EXPIRATION_SECONDS,
    )


def build_public_url(object_key: str) -> str:
    return f"{settings.storage_public_base_url}/{object_key}"

#Usado al reemplazar o eliminar media, para no dejar archivos huerfanos
def delete_object(object_key: str) -> None:
    _client.delete_object(Bucket=settings.storage_bucket, Key=object_key)
