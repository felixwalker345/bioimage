import io

import imageio.v3 as iio
import numpy as np
import pytest
import tifffile
from fastapi.testclient import TestClient

from bioimage_backend.app import create_app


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


def synthetic_upload(client):
    from bioimage_engine.synthetic import make_nuclei_image

    s = make_nuclei_image((128, 160), 8, allow_touching=False, seed=4)
    b = io.BytesIO()
    tifffile.imwrite(b, s.image)
    return upload(client, b.getvalue()).json()["id"], s


def test_detection_run_returns_manifest_seeds_and_layers(client):
    image_id, s = synthetic_upload(client)
    r = client.post(f"/api/images/{image_id}/detections",
                    json={"detection": {"min_seed_distance": 5}})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "detection"
    assert body["params"]["detection"]["min_seed_distance"] == 5
    assert body["params"]["preprocess"]["denoise"] == "gaussian"  # defaults recorded
    assert body["inputs"]["sha256"] and body["software"]["scikit-image"]
    assert body["results"]["n_seeds"] == len(body["seeds"]) == s.params["n_placed"]
    aid = body["id"]
    assert client.get(f"/api/detections/{aid}").json()["seeds"] == body["seeds"]
    mask = iio.imread(client.get(f"/api/detections/{aid}/layers/mask.png").content)
    assert mask.shape == (128, 160, 4)
    proc = iio.imread(client.get(f"/api/detections/{aid}/layers/processed.png").content)
    assert proc.dtype == np.uint8
    assert client.get(f"/api/detections/{aid}/layers/background.png").status_code == 404
    assert client.get(f"/api/detections/{aid}/layers/nonsense.png").status_code == 404


def test_detection_with_background_layer(client):
    image_id, _ = synthetic_upload(client)
    body = client.post(f"/api/images/{image_id}/detections",
                       json={"preprocess": {"background": "opening"}}).json()
    assert client.get(f"/api/detections/{body['id']}/layers/background.png").status_code == 200


def test_detection_validation_errors(client):
    image_id, _ = synthetic_upload(client)
    url = f"/api/images/{image_id}/detections"
    assert client.post(url, json={"detection": {"threshold_method": "magic"}}).status_code == 422
    assert client.post(url, json={"detection": {"threshold_method": "manual"}}).status_code == 422
    assert client.post(url, json={"plane": {"channel": 5}}).status_code == 422
    assert client.post("/api/images/" + "0" * 32 + "/detections", json={}).status_code == 404
    assert client.get("/api/detections/" + "0" * 32).status_code == 404


def test_detection_reloaded_from_disk(tmp_path):
    c1 = TestClient(create_app(workspace=tmp_path))
    image_id, _ = synthetic_upload(c1)
    aid = c1.post(f"/api/images/{image_id}/detections", json={}).json()["id"]
    c2 = TestClient(create_app(workspace=tmp_path))
    assert c2.get(f"/api/detections/{aid}/layers/mask.png").status_code == 200


def test_detection_params_endpoint(client):
    body = client.get("/api/detection-params").json()
    assert body["defaults"]["detection"]["threshold_method"] == "otsu"
    props = body["schema"]["$defs"]["DetectionParams"]["properties"]
    assert "description" in props["min_seed_distance"]


def test_methods_listed(client):
    methods = client.get("/api/methods").json()
    assert methods[0]["name"] == "classical-watershed"
    assert methods[0]["defaults"]["segmentation"]["landscape"] == "distance"
    names = {m["name"]: m for m in methods}
    assert {"stardist", "cellpose"} <= set(names)
    assert all(isinstance(m["available"], bool) for m in methods)


def test_segmentation_run_layers_and_object_lookup(client):
    image_id, s = synthetic_upload(client)
    r = client.post(f"/api/images/{image_id}/segmentations",
                    json={"params": {"detection": {"min_seed_distance": 5}}})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "segmentation" and body["params"]["method"] == "classical-watershed"
    assert body["params"]["detection"]["min_seed_distance"] == 5
    assert body["results"]["n_objects"] == s.params["n_placed"]
    aid = body["id"]
    for layer in ("labels", "outlines", "mask", "processed", "landscape"):
        resp = client.get(f"/api/analyses/{aid}/layers/{layer}.png")
        assert resp.status_code == 200, layer
    # click on the centre of a true nucleus
    rr, cc = np.nonzero(s.labels == 1)
    obj = client.get(f"/api/analyses/{aid}/objects/at",
                     params={"row": int(rr.mean()), "col": int(cc.mean())}).json()
    assert obj["label"] > 0
    assert abs(obj["area_px"] - rr.size) / rr.size < 0.25
    assert len(obj["polygon"]) > 8
    assert client.get(f"/api/analyses/{aid}/objects/at", params={"row": 0, "col": 0}).json() == {
        "label": 0}
    assert client.get(f"/api/analyses/{aid}/objects/at",
                      params={"row": 999, "col": 0}).status_code == 422


def test_segmentation_validation(client):
    image_id, _ = synthetic_upload(client)
    url = f"/api/images/{image_id}/segmentations"
    assert client.post(url, json={"method": "magic"}).status_code == 422
    r = client.post(url, json={"params": {"segmentation": {"landscape": "x"}}})
    assert r.status_code == 422 and "landscape" in r.json()["detail"]


def test_object_lookup_needs_segmentation(client):
    image_id, _ = synthetic_upload(client)
    aid = client.post(f"/api/images/{image_id}/detections", json={}).json()["id"]
    assert client.get(f"/api/analyses/{aid}/objects/at",
                      params={"row": 1, "col": 1}).status_code == 404


def test_measurements_summary_and_exports(client):
    import csv
    import json
    import zipfile

    image_id, s = synthetic_upload(client)
    body = client.post(f"/api/images/{image_id}/segmentations",
                       json={"params": {"detection": {"min_seed_distance": 5}}}).json()
    aid, n = body["id"], body["results"]["n_objects"]
    summary = body["results"]["summary"]
    assert summary["count"] == n and summary["features"]["area"]["mean"] > 0

    m = client.get(f"/api/analyses/{aid}/measurements").json()
    assert len(m["rows"]) == n
    cols = {c["name"]: c for c in m["columns"]}
    assert cols["area"]["unit"] == "px²" and "convex hull" in cols["solidity"]["description"]
    assert "area_um2" not in cols  # synthetic upload is uncalibrated

    r = client.get(f"/api/analyses/{aid}/export.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == n and "area [px²]" in rows[0]

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/analyses/{aid}/export.zip").content))
    names = z.namelist()
    assert {"README.txt"} <= set(names) and any(x.endswith("_labels.tif") for x in names)
    manifest = json.loads(z.read([x for x in names if x.endswith("_manifest.json")][0]))
    assert manifest["inputs"]["sha256"] and manifest["params"]["method"] == "classical-watershed"
    labels = tifffile.imread(io.BytesIO(z.read([x for x in names if x.endswith("_labels.tif")][0])))
    assert labels.max() == n


def test_measurements_missing_for_detection_only(client):
    image_id, _ = synthetic_upload(client)
    aid = client.post(f"/api/images/{image_id}/detections", json={}).json()["id"]
    assert client.get(f"/api/analyses/{aid}/measurements").status_code == 404
    assert client.get(f"/api/analyses/{aid}/export.zip").status_code == 404


def test_object_by_label(client):
    image_id, _ = synthetic_upload(client)
    aid = client.post(f"/api/images/{image_id}/segmentations", json={}).json()["id"]
    obj = client.get(f"/api/analyses/{aid}/objects/1").json()
    assert obj["label"] == 1 and len(obj["polygon"]) > 8
    assert client.get(f"/api/analyses/{aid}/objects/9999").status_code == 404
