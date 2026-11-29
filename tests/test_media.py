from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_presign_rechaza_formato_no_soportado():
    response = client.post(
        "/media/presign",
        json={"purpose": "avatar", "content_type": "application/zip", "size_bytes": 1000},
    )

    assert response.status_code == 422
    assert "Formato no soportado" in response.json()["detail"]


def test_presign_rechaza_archivo_demasiado_grande():
    seis_mb = 6 * 1024 * 1024
    response = client.post(
        "/media/presign",
        json={"purpose": "avatar", "content_type": "image/png", "size_bytes": seis_mb},
    )

    assert response.status_code == 422
    assert "supera el máximo" in response.json()["detail"]


@patch("app.main.generate_upload_url", return_value="https://storage.example/fake-upload")
def test_presign_exitoso_devuelve_url_firmada(mock_generate_url):
    response = client.post(
        "/media/presign",
        json={"purpose": "avatar", "content_type": "image/png", "size_bytes": 1000},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["upload_url"] == "https://storage.example/fake-upload"
    assert body["object_key"].startswith("avatar/")
    assert body["object_key"].endswith(".png")
    mock_generate_url.assert_called_once()


def test_presign_acepta_los_cinco_propositos_documentados():
    casos = [
        ("avatar", "image/jpeg"),
        ("server_icon", "image/webp"),
        ("server_banner", "image/png"),
        ("emoji", "image/gif"),
        ("attachment", "application/pdf"),
    ]
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        for purpose, content_type in casos:
            response = client.post(
                "/media/presign",
                json={"purpose": purpose, "content_type": content_type, "size_bytes": 100},
            )
            assert response.status_code == 200, f"fallo con purpose={purpose}"


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp"])
def test_presign_server_banner_acepta_jpeg_png_y_webp_hasta_5_mb(content_type):
    cinco_mb = 5 * 1024 * 1024
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        response = client.post(
            "/media/presign",
            json={"purpose": "server_banner", "content_type": content_type, "size_bytes": cinco_mb},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["object_key"].startswith("server_banner/")
    assert body["public_url"].endswith(body["object_key"])


@pytest.mark.parametrize("content_type", ["image/gif", "application/pdf", "image/svg+xml"])
def test_presign_server_banner_rechaza_otros_formatos_con_error_descriptivo(content_type):
    response = client.post(
        "/media/presign",
        json={"purpose": "server_banner", "content_type": content_type, "size_bytes": 1000},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "Formato no soportado para 'server_banner'" in detail
    assert "image/jpeg, image/png, image/webp" in detail


def test_presign_server_banner_rechaza_mas_de_5_mb():
    response = client.post(
        "/media/presign",
        json={
            "purpose": "server_banner",
            "content_type": "image/webp",
            "size_bytes": 5 * 1024 * 1024 + 1,
        },
    )

    assert response.status_code == 422
    assert "supera el máximo de 5 MB permitido para 'server_banner'" in response.json()["detail"]


def test_presign_server_banner_tiene_las_mismas_reglas_que_server_icon():
    assert settings.allowed_types_by_purpose["server_banner"] == settings.allowed_types_by_purpose["server_icon"]
    assert settings.max_bytes_by_purpose["server_banner"] == settings.max_bytes_by_purpose["server_icon"]


def test_presign_rechaza_un_proposito_desconocido():
    response = client.post(
        "/media/presign",
        json={"purpose": "banner", "content_type": "image/png", "size_bytes": 1000},
    )

    assert response.status_code == 422


def test_livez_no_depende_de_ninguna_infraestructura():
    response = client.get("/livez")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readyz_ok_cuando_el_bucket_responde():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.return_value = {}
        response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_falla_con_503_cuando_el_bucket_no_responde():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.side_effect = Exception("bucket inalcanzable")
        response = client.get("/readyz")

    assert response.status_code == 503
    assert "Storage no disponible" in response.json()["detail"]


def test_delete_media_invoca_al_storage_con_la_key_correcta():
    with patch("app.main.delete_object") as mock_delete:
        response = client.delete("/media/avatar/algo.png")

    assert response.status_code == 204
    mock_delete.assert_called_once_with("avatar/algo.png")


def test_ensure_bucket_exists_no_crea_nada_si_el_bucket_ya_existe():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.return_value = {}
        from app.main import ensure_bucket_exists

        ensure_bucket_exists()

    mock_client.create_bucket.assert_not_called()


def test_ensure_bucket_exists_crea_el_bucket_si_no_existe():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.side_effect = Exception("bucket inexistente")
        from app.main import ensure_bucket_exists

        ensure_bucket_exists()

    mock_client.create_bucket.assert_called_once_with(Bucket=settings.storage_bucket)


def test_ensure_bucket_exists_no_rompe_si_tampoco_puede_crearlo():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.side_effect = Exception("bucket inexistente")
        mock_client.create_bucket.side_effect = Exception("storage caido")
        from app.main import ensure_bucket_exists

        ensure_bucket_exists()  # no debe lanzar ninguna excepcion


def test_lifespan_crea_el_bucket_al_arrancar_la_app():
    with patch("app.main.ensure_bucket_exists") as mock_ensure:
        with TestClient(app):
            pass

    mock_ensure.assert_called_once()


def test_ensure_bucket_exists_aplica_politica_de_lectura_publica():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.return_value = {}
        from app.main import ensure_bucket_exists

        ensure_bucket_exists()

    mock_client.put_bucket_policy.assert_called_once()
    kwargs = mock_client.put_bucket_policy.call_args.kwargs
    assert kwargs["Bucket"] == settings.storage_bucket
    assert "s3:GetObject" in kwargs["Policy"]


def test_ensure_bucket_exists_no_rompe_si_la_politica_falla():
    with patch("app.storage._client") as mock_client:
        mock_client.head_bucket.return_value = {}
        mock_client.put_bucket_policy.side_effect = Exception("storage caido")
        from app.main import ensure_bucket_exists

        ensure_bucket_exists()  # no debe lanzar ninguna excepcion



@patch("app.main.generate_upload_url", return_value="https://storage.example/x")
def test_presign_firma_el_tamaño_declarado(mock_generate_url):
    response = client.post(
        "/media/presign",
        json={"purpose": "attachment", "content_type": "application/pdf", "size_bytes": 4321},
    )

    assert response.status_code == 200
    assert response.json()["object_key"].startswith("attachment/")
    mock_generate_url.assert_called_once()
    assert mock_generate_url.call_args.args[2] == 4321


def test_generate_upload_url_incluye_content_length_en_los_headers_firmados():
    from app.storage import generate_upload_url

    url = generate_upload_url("attachment/a.pdf", "application/pdf", 1234)

    assert "X-Amz-SignedHeaders=content-length%3Bcontent-type%3Bhost" in url


@pytest.mark.parametrize(
    "content_type",
    [
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
        "video/mp4",
        "video/webm",
        "video/quicktime",
    ],
)
def test_presign_attachment_acepta_imagenes_pdf_y_videos_hasta_10_mb(content_type):
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        response = client.post(
            "/media/presign",
            json={
                "purpose": "attachment",
                "content_type": content_type,
                "size_bytes": 10 * 1024 * 1024,
            },
        )

    assert response.status_code == 200


@pytest.mark.parametrize("content_type", ["image/svg+xml", "text/html", "application/x-msdownload"])
def test_presign_attachment_rechaza_otros_formatos(content_type):
    response = client.post(
        "/media/presign",
        json={"purpose": "attachment", "content_type": content_type, "size_bytes": 100},
    )

    assert response.status_code == 422
    assert "Formato no soportado para 'attachment'" in response.json()["detail"]


def test_presign_attachment_rechaza_mas_de_10_mb():
    response = client.post(
        "/media/presign",
        json={
            "purpose": "attachment",
            "content_type": "image/png",
            "size_bytes": 10 * 1024 * 1024 + 1,
        },
    )

    assert response.status_code == 422
    assert "supera el máximo de 10 MB permitido para 'attachment'" in response.json()["detail"]


def test_get_media_object_devuelve_tamaño_y_tipo_reales():
    with patch("app.storage._client") as mock_client:
        mock_client.head_object.return_value = {"ContentLength": 2048, "ContentType": "image/png"}
        response = client.get("/media/objects/attachment/abc.png")

    assert response.status_code == 200
    assert response.json() == {
        "object_key": "attachment/abc.png",
        "size_bytes": 2048,
        "content_type": "image/png",
    }
    mock_client.head_object.assert_called_once_with(
        Bucket=settings.storage_bucket, Key="attachment/abc.png"
    )


def test_get_media_object_responde_404_si_no_existe():
    from botocore.exceptions import ClientError

    with patch("app.storage._client") as mock_client:
        mock_client.head_object.side_effect = ClientError(
            {"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject"
        )
        response = client.get("/media/objects/attachment/nada.png")

    assert response.status_code == 404


@patch("app.main.generate_upload_url", return_value="https://storage.example/x")
def test_presign_attachment_video_mov_usa_la_extension_del_subtipo(_mock):
    response = client.post(
        "/media/presign",
        json={"purpose": "attachment", "content_type": "video/quicktime", "size_bytes": 100},
    )

    assert response.status_code == 200
    assert response.json()["object_key"].endswith(".quicktime")


@pytest.mark.parametrize("content_type", ["video/x-msvideo", "video/x-matroska"])
def test_presign_attachment_rechaza_otros_videos(content_type):
    response = client.post(
        "/media/presign",
        json={"purpose": "attachment", "content_type": content_type, "size_bytes": 100},
    )

    assert response.status_code == 422


SOURCE_KEY = "attachment/0b6e1f3a-2c4d-4e5f-8a9b-0c1d2e3f4a5b.png"


def test_copy_media_copia_el_adjunto_con_una_key_nueva():
    with patch("app.storage._client") as mock_client:
        mock_client.head_object.return_value = {"ContentLength": 10, "ContentType": "image/png"}
        response = client.post("/media/copy", json={"object_key": SOURCE_KEY})

    assert response.status_code == 201
    body = response.json()
    assert body["object_key"].startswith("attachment/")
    assert body["object_key"].endswith(".png")
    assert body["object_key"] != SOURCE_KEY
    assert body["public_url"] == f"{settings.storage_public_base_url}/{body['object_key']}"
    mock_client.copy_object.assert_called_once_with(
        Bucket=settings.storage_bucket,
        Key=body["object_key"],
        CopySource={"Bucket": settings.storage_bucket, "Key": SOURCE_KEY},
        MetadataDirective="COPY",
    )


def test_copy_media_responde_404_si_el_original_no_existe():
    from botocore.exceptions import ClientError

    with patch("app.storage._client") as mock_client:
        mock_client.head_object.side_effect = ClientError(
            {"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject"
        )
        response = client.post("/media/copy", json={"object_key": SOURCE_KEY})

    assert response.status_code == 404
    mock_client.copy_object.assert_not_called()


@pytest.mark.parametrize(
    "object_key",
    ["avatar/0b6e1f3a-2c4d-4e5f-8a9b-0c1d2e3f4a5b.png", "attachment/../avatar/x.png", "attachment/x.png"],
)
def test_copy_media_solo_copia_adjuntos(object_key):
    with patch("app.storage._client") as mock_client:
        response = client.post("/media/copy", json={"object_key": object_key})

    assert response.status_code == 422
    mock_client.copy_object.assert_not_called()


MB = 1024 * 1024
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _presign_attachment(content_type: str, size_bytes: int, headers: dict | None = None):
    return client.post(
        "/media/presign",
        json={"purpose": "attachment", "content_type": content_type, "size_bytes": size_bytes},
        headers=headers or {"x-user-id": "11111111-1111-4111-8111-111111111111"},
    )


@pytest.mark.parametrize(
    "content_type",
    ["image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf", "text/plain", "application/zip", DOCX, XLSX],
)
def test_adjunto_acepta_los_formatos_permitidos(content_type):
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        response = _presign_attachment(content_type, 1000)

    assert response.status_code == 200
    assert response.json()["object_key"].startswith("attachment/")


@pytest.mark.parametrize(
    "content_type", ["application/x-msdownload", "image/svg+xml", "text/html", "video/x-msvideo", "application/javascript"]
)
def test_adjunto_rechaza_formato_no_soportado_con_error_descriptivo(content_type):
    response = _presign_attachment(content_type, 1000)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "Formato no soportado para 'attachment'" in detail
    assert "Permitidos:" in detail
    assert "application/pdf" in detail


@pytest.mark.parametrize(
    "content_type,extension", [("text/plain", ".txt"), ("application/zip", ".zip"), (DOCX, ".docx"), (XLSX, ".xlsx"), ("image/gif", ".gif")]
)
def test_adjunto_usa_una_extension_legible_en_la_key(content_type, extension):
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        response = _presign_attachment(content_type, 1000)

    assert response.json()["object_key"].endswith(extension)


def test_adjunto_de_hasta_10_mb_no_consulta_a_billing():
    with patch("app.main.is_premium") as premium, patch(
        "app.main.generate_upload_url", return_value="https://storage.example/x"
    ):
        response = _presign_attachment("application/pdf", 10 * MB)

    assert response.status_code == 200
    premium.assert_not_called()


def test_adjunto_de_mas_de_10_mb_se_rechaza_si_no_es_premium():
    with patch("app.main.is_premium", return_value=False):
        response = _presign_attachment("application/pdf", 10 * MB + 1)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "supera el máximo de 10 MB permitido para 'attachment'" in detail
    assert "Premium" in detail and "50 MB" in detail


def test_adjunto_de_mas_de_10_mb_se_acepta_si_es_premium():
    with patch("app.main.is_premium", return_value=True) as premium, patch(
        "app.main.generate_upload_url", return_value="https://storage.example/x"
    ):
        response = _presign_attachment("application/pdf", 50 * MB)

    assert response.status_code == 200
    premium.assert_called_once()


def test_adjunto_de_mas_de_50_mb_se_rechaza_incluso_siendo_premium():
    with patch("app.main.is_premium", return_value=True):
        response = _presign_attachment("application/pdf", 50 * MB + 1)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "supera el máximo de 50 MB permitido para 'attachment'" in detail
    assert "Con Premium" not in detail


def test_adjunto_de_mas_de_50_mb_no_sugiere_premium_si_no_lo_es():
    with patch("app.main.is_premium", return_value=False):
        response = _presign_attachment("application/pdf", 60 * MB)

    assert response.status_code == 422
    assert "Con Premium" not in response.json()["detail"]


def test_otros_propositos_no_consultan_a_billing_ni_cambian_su_limite():
    with patch("app.main.is_premium", return_value=True) as premium:
        response = client.post(
            "/media/presign",
            json={"purpose": "avatar", "content_type": "image/png", "size_bytes": 6 * MB},
            headers={"x-user-id": "11111111-1111-4111-8111-111111111111"},
        )

    assert response.status_code == 422
    assert "supera el máximo de 5 MB" in response.json()["detail"]
    premium.assert_not_called()


def test_adjunto_pasa_la_identidad_y_el_authorization_a_billing():
    with patch("app.main.is_premium", return_value=True) as premium, patch(
        "app.main.generate_upload_url", return_value="https://storage.example/x"
    ):
        _presign_attachment(
            "application/pdf",
            20 * MB,
            headers={"x-user-id": "user-1", "authorization": "Bearer abc", "x-trace-id": "trace-1"},
        )

    premium.assert_called_once_with("user-1", "Bearer abc", "trace-1")


def test_la_url_firmada_incluye_el_content_length_en_todos_los_propositos():
    #Sin mock de generate_upload_url: firma de verdad con boto3 (no hace red).
    from urllib.parse import parse_qs, urlparse

    for purpose, content_type in [("attachment", "application/pdf"), ("avatar", "image/png")]:
        response = client.post(
            "/media/presign",
            json={"purpose": purpose, "content_type": content_type, "size_bytes": 12345},
        )
        signed = parse_qs(urlparse(response.json()["upload_url"]).query)["X-Amz-SignedHeaders"][0]
        assert "content-length" in signed.split(";")


def test_adjuntos_de_video_siguen_permitidos():
    with patch("app.main.generate_upload_url", return_value="https://storage.example/x"):
        response = _presign_attachment("video/mp4", 1000)

    assert response.status_code == 200
    assert response.json()["object_key"].endswith(".mp4")


# --- app/premium.py -------------------------------------------------------


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_is_premium_true_cuando_billing_dice_active_true():
    from app.premium import is_premium

    with patch("app.premium.urllib.request.urlopen", return_value=_FakeResponse(b'{"data": {"active": true, "validUntil": "2027-01-01T00:00:00Z"}}')) as urlopen:
        assert is_premium("user-1", "Bearer abc", "trace-1") is True

    request = urlopen.call_args.args[0]
    assert request.full_url.endswith("/billing/me/premium/benefits")
    assert request.get_header("X-user-id") == "user-1"
    assert request.get_header("Authorization") == "Bearer abc"
    assert request.get_header("X-trace-id") == "trace-1"


def test_is_premium_false_cuando_billing_dice_active_false():
    from app.premium import is_premium

    with patch("app.premium.urllib.request.urlopen", return_value=_FakeResponse(b'{"data": {"active": false, "validUntil": null}}')):
        assert is_premium("user-1", "Bearer abc") is False


def test_is_premium_false_sin_usuario_y_sin_llamar_a_billing():
    from app.premium import is_premium

    with patch("app.premium.urllib.request.urlopen") as urlopen:
        assert is_premium(None, "Bearer abc") is False

    urlopen.assert_not_called()


@pytest.mark.parametrize("failure", [OSError("billing caido"), TimeoutError("lento")])
def test_is_premium_false_si_billing_falla(failure):
    from app.premium import is_premium

    with patch("app.premium.urllib.request.urlopen", side_effect=failure):
        assert is_premium("user-1", "Bearer abc") is False


@pytest.mark.parametrize("body", [b"no es json", b"[]", b'{"data": {"active": "true"}}', b'{"data": {"valid": 1}}', b'{"active": true}'])
def test_is_premium_false_si_la_respuesta_es_inesperada(body):
    from app.premium import is_premium

    with patch("app.premium.urllib.request.urlopen", return_value=_FakeResponse(body)):
        assert is_premium("user-1", "Bearer abc") is False
