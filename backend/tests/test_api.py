import io

import imageio.v3 as iio
import numpy as np
import pytest
import tifffile
from bioimage_backend.app import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(workspace=tmp_path, max_upload_mb=1))


def tiff16(shape=(40, 60)):
    b = io.BytesIO()
    arr = np.random.default_rng(1).integers(0, 4096, shape, dtype=np.uint16)
    tifffile.imwrite(b, arr)
    return b.getvalue(), arr


def upload(client, data, name="cells.tif"):
    return client.post("/api/images", files={"file": (name, data, "application/octet-stream")})


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_upload_returns_metadata_and_lists(client):
    data, _ = tiff16()
    r = upload(client, data)
    assert r.status_code == 201
    rec = r.json()
    assert rec["metadata"]["dtype"] == "uint16"
    assert rec["metadata"]["width"] == 60 and rec["metadata"]["height"] == 40
    assert len(rec["sha256"]) == 64
    assert [x["id"] for x in client.get("/api/images").json()] == [rec["id"]]
    assert client.get(f"/api/images/{rec['id']}").json()["id"] == rec["id"]


def test_display_png_is_8bit_with_window_headers(client):
    data, arr = tiff16()
    image_id = upload(client, data).json()["id"]
    r = client.get(f"/api/images/{image_id}/display.png", params={"mode": "full-range"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    png = iio.imread(r.content)
    assert png.dtype == np.uint8 and png.shape == arr.shape
    assert float(r.headers["X-Display-High"]) == arr.max()


def test_stored_original_is_byte_identical(client, tmp_path):
    data, _ = tiff16()
    image_id = upload(client, data).json()["id"]
    assert (tmp_path / "images" / image_id / "original").read_bytes() == data


def test_invalid_file_gives_422_with_message(client):
    r = upload(client, b"not an image", "notes.txt")
    assert r.status_code == 422
    assert "Unsupported file format" in r.json()["detail"]
    assert client.get("/api/images").json() == []


def test_too_large_upload_rejected(client):
    r = upload(client, b"II*\x00" + b"\x00" * (2 * 1024 * 1024))
    assert r.status_code == 413


def test_unknown_and_malformed_ids_404(client):
    assert client.get("/api/images/" + "0" * 32).status_code == 404
    assert client.get("/api/images/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/images/" + "0" * 32 + "/display.png").status_code == 404


def test_channel_out_of_range_422(client):
    data, _ = tiff16()
    image_id = upload(client, data).json()["id"]
    r = client.get(f"/api/images/{image_id}/display.png", params={"channel": 3})
    assert r.status_code == 422


def test_delete(client):
    data, _ = tiff16()
    image_id = upload(client, data).json()["id"]
    assert client.delete(f"/api/images/{image_id}").status_code == 204
    assert client.get(f"/api/images/{image_id}").status_code == 404


def test_image_reloaded_after_restart(tmp_path):
    data, arr = tiff16()
    image_id = upload(TestClient(create_app(workspace=tmp_path)), data).json()["id"]
    fresh = TestClient(create_app(workspace=tmp_path))  # new process, empty cache
    r = fresh.get(f"/api/images/{image_id}/display.png")
    assert r.status_code == 200
