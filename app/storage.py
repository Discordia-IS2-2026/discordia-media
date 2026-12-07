import json
import uuid

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from .config import settings


_client = boto3.client(
    "s3",
    endpoint_url=settings.storage_endpoint,
    aws_access_key_id=settings.storage_access_key,
    aws_secret_access_key=settings.storage_secret_key,
    config=Config(signature_version="s3v4"),
)

# Cliente separado, apuntando al endpoint PUBLICO (el que el navegador
# puede resolver). generate_presigned_url no hace ninguna llamada de red
# -- solo calcula una firma localmente -- asi que es seguro que este
# cliente use un endpoint al que discordia-media en si no necesita
# conectarse nunca. Sin esto, la URL quedaria firmada para el host
# interno de Docker ("minio"), que el navegador no puede resolver.
_presign_client = boto3.client(
    "s3",
    endpoint_url=settings.storage_public_endpoint,
    aws_access_key_id=settings.storage_access_key,
    aws_secret_access_key=settings.storage_secret_key,
    config=Config(signature_version="s3v4"),
)

PRESIGN_EXPIRATION_SECONDS = 300  # 5 minutos para completar la subida


#Extensiones para los tipos cuyo subtipo MIME no sirve como extension
#("text/plain" -> "plain", "...wordprocessingml.document" -> larguisimo).
EXTENSION_BY_CONTENT_TYPE = {
    "text/plain": "txt",
    "application/zip": "zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}


def build_object_key(purpose: str, content_type: str) -> str:
    extension = EXTENSION_BY_CONTENT_TYPE.get(content_type, content_type.split("/")[-1])
    return f"{purpose}/{uuid.uuid4()}.{extension}"


#ContentLength entra en la firma (X-Amz-SignedHeaders): si el PUT manda otro
#tamaño, el storage lo rechaza. Sin esto el límite por purpose solo valdría
#para lo que el cliente declara al pedir el presign.
def generate_upload_url(object_key: str, content_type: str, size_bytes: int) -> str:
    return _presign_client.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": settings.storage_bucket,
            "Key": object_key,
            "ContentType": content_type,
            "ContentLength": size_bytes,
        },
        ExpiresIn=PRESIGN_EXPIRATION_SECONDS,
    )


def build_public_url(object_key: str) -> str:
    return f"{settings.storage_public_base_url}/{object_key}"

#Permite GET anonimo sobre cualquier objeto del bucket.
#Sin esto, un bucket recien creado en Minio es privado por defecto
def public_read_policy(bucket: str) -> str:
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": "*",
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{bucket}/*"],
                }
            ],
        }
    )

def ensure_public_read_policy() -> None:
    _client.put_bucket_policy(
        Bucket=settings.storage_bucket,
        Policy=public_read_policy(settings.storage_bucket),
    )

#Tamaño y tipo reales de un objeto ya subido, o None si no existe.
#Lo usa messaging para no confiar en lo que declara el cliente de un adjunto.
def head_object(object_key: str) -> dict | None:
    try:
        response = _client.head_object(Bucket=settings.storage_bucket, Key=object_key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise
    return {
        "size_bytes": response["ContentLength"],
        "content_type": response.get("ContentType", "application/octet-stream"),
    }

#Usado al reemplazar o eliminar media, para no dejar archivos huerfanos
def delete_object(object_key: str) -> None:
    _client.delete_object(Bucket=settings.storage_bucket, Key=object_key)

#Copia del lado del storage (sin bajar el archivo). Lo usa messaging al reenviar
#un mensaje: el reenviado tiene su propia copia, asi borrar uno no rompe el otro.
def copy_object(source_key: str, target_key: str) -> None:
    _client.copy_object(
        Bucket=settings.storage_bucket,
        Key=target_key,
        CopySource={"Bucket": settings.storage_bucket, "Key": source_key},
        MetadataDirective="COPY",
    )
