from typing import Literal

from pydantic import BaseModel, Field

Purpose = Literal["avatar", "server_icon", "server_banner", "emoji", "attachment"]


class PresignRequest(BaseModel):
    purpose: Purpose
    content_type: str = Field(..., examples=["image/png"])
    size_bytes: int = Field(..., gt=0)


class PresignResponse(BaseModel):
    upload_url: str
    public_url: str
    object_key: str
    expires_in_seconds: int


class MediaObject(BaseModel):
    object_key: str
    size_bytes: int
    content_type: str


class CopyRequest(BaseModel):
    object_key: str = Field(..., examples=["attachment/0b6e....png"])


class CopyResponse(BaseModel):
    object_key: str
    public_url: str
