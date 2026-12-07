import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from .config import settings
from .premium import is_premium
from .schemas import CopyRequest, CopyResponse, MediaObject, PresignRequest, PresignResponse
from .storage import (
    PRESIGN_EXPIRATION_SECONDS,
    build_object_key,
    build_public_url,
    copy_object,
    delete_object,
    ensure_public_read_policy,
    generate_upload_url,
    head_object,
)

#Crea el bucket automaticamente si todavia no existe
def ensure_bucket_exists() -> None:
    from .storage import _client

    try:
        _client.head_bucket(Bucket=settings.storage_bucket)
    except Exception:
        try:
            _client.create_bucket(Bucket=settings.storage_bucket)
        except Exception as exc:
            print(f"No se pudo crear el bucket automaticamente: {exc}")

    try:
        ensure_public_read_policy()
    except Exception as exc:
        print(f"No se pudo aplicar la politica de lectura publica: {exc}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_bucket_exists()
    yield


app = FastAPI(title="discordia-media", lifespan=lifespan)

#Las keys que arma build_object_key para "attachment": attachment/<uuid4>.<subtipo>
ATTACHMENT_KEY_RE = re.compile(
    r"attachment/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.[a-z0-9.+-]{1,20}"
)


MB = 1024 * 1024


def _mb(size_bytes: int) -> int:
    return size_bytes // MB


#Limite del proposito para este usuario. Solo consulta a Billing cuando hace falta:
#si el archivo entra en el limite estandar, la respuesta no depende de Premium.
def _max_bytes_for(
    payload: PresignRequest, user_id: str | None, authorization: str | None, trace_id: str | None
) -> tuple[int, bool]:
    standard = settings.max_bytes_by_purpose[payload.purpose]
    premium_limit = settings.premium_max_bytes_by_purpose.get(payload.purpose)
    if premium_limit is None or payload.size_bytes <= standard:
        return standard, False
    if is_premium(user_id, authorization, trace_id):
        return premium_limit, True
    return standard, False


@app.post("/media/presign", response_model=PresignResponse)
def presign_upload(
    payload: PresignRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    x_trace_id: str | None = Header(default=None),
) -> PresignResponse:
    allowed_types = settings.allowed_types_by_purpose[payload.purpose]
    if payload.content_type not in allowed_types:
        raise HTTPException(
            status_code=422,
            detail=f"Formato no soportado para '{payload.purpose}'. "
            f"Permitidos: {', '.join(sorted(allowed_types))}",
        )

    max_bytes, premium = _max_bytes_for(payload, x_user_id, authorization, x_trace_id)
    if payload.size_bytes > max_bytes:
        detail = (
            f"El archivo supera el máximo de {_mb(max_bytes)} MB "
            f"permitido para '{payload.purpose}'"
        )
        premium_limit = settings.premium_max_bytes_by_purpose.get(payload.purpose)
        if premium_limit is not None and not premium and payload.size_bytes <= premium_limit:
            detail += f". Con Premium podés subir archivos de hasta {_mb(premium_limit)} MB"
        raise HTTPException(status_code=422, detail=detail)

    object_key = build_object_key(payload.purpose, payload.content_type)
    upload_url = generate_upload_url(object_key, payload.content_type, payload.size_bytes)

    return PresignResponse(
        upload_url=upload_url,
        public_url=build_public_url(object_key),
        object_key=object_key,
        expires_in_seconds=PRESIGN_EXPIRATION_SECONDS,
    )

#Metadatos reales de un objeto subido. Lo usa messaging para validar adjuntos
#(que existan y que su tipo y tamaño cumplan las reglas de "attachment").
@app.get("/media/objects/{object_key:path}", response_model=MediaObject)
def get_media_object(object_key: str) -> MediaObject:
    found = head_object(object_key)
    if found is None:
        raise HTTPException(status_code=404, detail="El archivo no existe")
    return MediaObject(object_key=object_key, **found)

#Copia un adjunto con una key nueva. Lo usa messaging al reenviar un mensaje:
#el reenviado no comparte el archivo con el original, asi borrar uno no le
#saca el archivo al otro. Solo adjuntos; el gateway no la expone a los clientes.
@app.post("/media/copy", response_model=CopyResponse, status_code=201)
def copy_media(payload: CopyRequest) -> CopyResponse:
    source_key = payload.object_key
    if not ATTACHMENT_KEY_RE.fullmatch(source_key):
        raise HTTPException(status_code=422, detail="Solo se pueden copiar adjuntos")
    if head_object(source_key) is None:
        raise HTTPException(status_code=404, detail="El archivo no existe")
    extension = source_key.rsplit(".", 1)[1]
    target_key = f"attachment/{uuid.uuid4()}.{extension}"
    copy_object(source_key, target_key)
    return CopyResponse(object_key=target_key, public_url=build_public_url(target_key))

#Llamado por otros servicios al reemplazar un avatar, para no dejar archivos huerfanos en el bucket
@app.delete("/media/{object_key:path}", status_code=204)
def delete_media(object_key: str) -> None:
    delete_object(object_key)

#Solo confirma que el proceso responde.
@app.get("/livez")
def livez() -> dict[str, str]:
    return {"status": "alive"}


#Verifica que la dependencia critica (el bucket de storage) es alcanzable.
@app.get("/readyz")
def readyz() -> dict[str, str]:
    from .storage import _client

    try:
        _client.head_bucket(Bucket=settings.storage_bucket)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Storage no disponible: {exc}")
    return {"status": "ready"}
