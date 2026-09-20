from unittest.mock import patch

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


def test_presign_acepta_los_cuatro_propositos_documentados():
    casos = [
        ("avatar", "image/jpeg"),
        ("server_icon", "image/webp"),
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

def test_lifespan_crea_el_bucket_al_arrancar_la_app():
    with patch("app.main.ensure_bucket_exists") as mock_ensure:
        with TestClient(app):
            pass

    mock_ensure.assert_called_once()
