import io
import json
import time
import zipfile

import numpy as np
import pytest
import tifffile
from fastapi.testclient import TestClient

from bioimage_backend.app import create_app
from bioimage_engine.synthetic import make_nuclei_image


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(workspace=tmp_path, max_upload_mb=5))


def upload_synthetic(client, seed, name):
    s = make_nuclei_image(shape=(160, 200), n_nuclei=12, seed=seed)
    b = io.BytesIO()
    tifffile.imwrite(b, s.image)
    r = client.post("/api/images", files={"file": (name, b.getvalue(), "image/tiff")})
    assert r.status_code == 201
    return r.json()["id"]


def wait(client, job_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise TimeoutError(job)


def test_batch_job_runs_all_images_and_exports_combined_table(client):
    ids = [upload_synthetic(client, s, f"img{s}.tif") for s in (1, 2, 3)]
    r = client.post("/api/jobs", json={"image_ids": ids,
                                       "params": {"detection": {"min_seed_distance": 5}}})
    assert r.status_code == 202
    job = wait(client, r.json()["id"])
    assert job["status"] == "done" and job["done"] == 3
    assert all(i["status"] == "done" and i["n_objects"] > 5 for i in job["items"])

    csv = client.get(f"/api/jobs/{job['id']}/export.csv").text.strip().split("\n")
    assert csv[0].startswith("image,analysis_id,")
    assert len(csv) - 1 == sum(i["n_objects"] for i in job["items"])
    assert {line.split(",")[0] for line in csv[1:]} == {"img1.tif", "img2.tif", "img3.tif"}

    rows = client.get(f"/api/jobs/{job['id']}/summary").json()["rows"]
    assert [r["n_nuclei"] for r in rows] == [i["n_objects"] for i in job["items"]]
    assert all("median_area" in r and "n_flagged" in r for r in rows)

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/jobs/{job['id']}/export.zip").content))
    names = set(z.namelist())
    assert {"all_measurements.csv", "per_image_summary.csv", "job.json", "README.txt"} <= names
    assert sum(n.startswith("manifests/") for n in names) == 3
    assert json.loads(z.read("job.json"))["method"] == "classical-watershed"
    assert client.get("/api/jobs").json()[0]["id"] == job["id"]


def test_distribution_gives_per_image_values_without_border_nuclei(client):
    ids = [upload_synthetic(client, s, f"img{s}.tif") for s in (1, 2)]
    job = wait(client, client.post("/api/jobs", json={"image_ids": ids}).json()["id"])
    d = client.get(f"/api/jobs/{job['id']}/distribution").json()
    assert d["column"] == "area" and d["include_border"] is False
    names = {c["name"] for c in d["columns"]}
    assert {"area", "circularity", "solidity"} <= names and "label" not in names
    assert "touches_border" not in names and "qc_flags" not in names
    assert not any(n.startswith("bbox_") for n in names)
    allrows = client.get(f"/api/jobs/{job['id']}/export.csv").text.strip().split("\n")
    header = allrows[0].split(",")
    border_col = header.index("touches_border")
    n_interior = sum(line.split(",")[border_col] in ("False", "false", "0") for line in allrows[1:])
    assert sum(len(i["values"]) for i in d["images"]) == n_interior
    assert [i["image"] for i in d["images"]] == ["img1.tif", "img2.tif"]
    assert all(len(i["labels"]) == len(i["values"]) for i in d["images"])
    with_border = client.get(f"/api/jobs/{job['id']}/distribution",
                             params={"column": "circularity", "include_border": True}).json()
    assert sum(len(i["values"]) for i in with_border["images"]) == len(allrows) - 1
    bad = client.get(f"/api/jobs/{job['id']}/distribution", params={"column": "label"})
    assert bad.status_code == 422


def test_one_failing_image_does_not_stop_the_batch(client):
    good = upload_synthetic(client, 1, "good.tif")
    # a 2-channel image: asking for channel 1 works there, but not on the 1-channel one
    s = make_nuclei_image(shape=(160, 200), n_nuclei=12, seed=2)
    b = io.BytesIO()
    tifffile.imwrite(b, np.stack([s.image, s.image]), metadata={"axes": "CYX"})
    two = client.post("/api/images",
                      files={"file": ("two.tif", b.getvalue(), "image/tiff")}).json()["id"]
    job = wait(client, client.post("/api/jobs", json={"image_ids": [two, good],
                                                      "plane": {"channel": 1}}).json()["id"])
    assert job["status"] == "done"
    status = {i["filename"]: i["status"] for i in job["items"]}
    assert status == {"two.tif": "done", "good.tif": "failed"}
    failed = next(i for i in job["items"] if i["filename"] == "good.tif")
    assert "channel" in failed["error"].lower()


def test_job_validation_errors(client):
    good = upload_synthetic(client, 1, "a.tif")
    assert client.post("/api/jobs", json={"image_ids": [good], "method": "nope"}).status_code == 422
    assert client.post("/api/jobs", json={"image_ids": ["f" * 32]}).status_code == 404
    assert client.post("/api/jobs", json={"image_ids": []}).status_code == 422
    bad = {"image_ids": [good], "params": {"detection": {"min_area": -3}}}
    assert client.post("/api/jobs", json=bad).status_code == 422
    assert client.get("/api/jobs/" + "0" * 32).status_code == 404


def test_qc_flags_in_measurements(client):
    image_id = upload_synthetic(client, 4, "q.tif")
    job = wait(client, client.post("/api/jobs", json={"image_ids": [image_id]}).json()["id"])
    m = client.get(f"/api/analyses/{job['items'][0]['analysis_id']}/measurements").json()
    assert "qc_flags" in [c["name"] for c in m["columns"]]
    assert all(isinstance(r["qc_flags"], str) for r in m["rows"])


def test_past_analyses_listed_and_reopened(client):
    image_id = upload_synthetic(client, 5, "h.tif")
    for _ in range(2):
        wait(client, client.post("/api/jobs", json={"image_ids": [image_id]}).json()["id"])
    past = client.get(f"/api/images/{image_id}/analyses").json()
    assert len(past) == 2 and past[0]["method"] == "classical-watershed"
    a = client.get(f"/api/analyses/{past[0]['id']}").json()
    assert a["id"] == past[0]["id"] and len(a["seeds"]) == a["results"]["n_seeds"]


def test_manual_calibration_override_and_removal(client):
    image_id = upload_synthetic(client, 6, "c.tif")
    r = client.put(f"/api/images/{image_id}/calibration", json={"pixel_size_um": 0.65})
    assert r.status_code == 200
    cal = r.json()["metadata"]["calibration"]
    assert cal["pixel_size_x"] == 0.65 and cal["source"] == "user"
    job = wait(client, client.post("/api/jobs", json={"image_ids": [image_id]}).json()["id"])
    a = client.get(f"/api/analyses/{job['items'][0]['analysis_id']}").json()
    assert a["inputs"]["calibration"]["source"] == "user"
    assert "density_per_mm2" in a["results"]["summary"]
    assert client.put(f"/api/images/{image_id}/calibration",
                      json={"pixel_size_um": 500}).status_code == 422
    r = client.put(f"/api/images/{image_id}/calibration", json={"pixel_size_um": None})
    assert r.json()["metadata"]["calibration"]["source"] == "none"


def test_cancel_stops_batch_after_current_image_and_keeps_results(client, monkeypatch):
    import threading

    ids = [upload_synthetic(client, s, f"k{s}.tif") for s in (1, 2, 3)]
    gate = threading.Event()
    from bioimage_backend import jobs as jobs_mod

    real = jobs_mod.AnalysisStore.run_segmentation

    def slow(self, *a, **k):
        gate.wait(5)  # hold the first image until the cancel has been requested
        return real(self, *a, **k)

    monkeypatch.setattr(jobs_mod.AnalysisStore, "run_segmentation", slow)
    job_id = client.post("/api/jobs", json={"image_ids": ids}).json()["id"]
    r = client.post(f"/api/jobs/{job_id}/cancel")
    assert r.status_code == 200 and r.json()["cancel_requested"]
    gate.set()
    t0 = time.time()
    while client.get(f"/api/jobs/{job_id}").json()["status"] in ("queued", "running"):
        assert time.time() - t0 < 30
        time.sleep(0.05)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "cancelled"
    statuses = [i["status"] for i in job["items"]]
    assert statuses.count("cancelled") >= 2 and "running" not in statuses
    assert client.post("/api/jobs/" + "0" * 32 + "/cancel").status_code == 404


def test_flagged_layer_png(client):
    image_id = upload_synthetic(client, 7, "f.tif")
    job = wait(client, client.post("/api/jobs", json={"image_ids": [image_id]}).json()["id"])
    r = client.get(f"/api/analyses/{job['items'][0]['analysis_id']}/layers/flagged.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


def test_cell_cycle_reports_for_one_image_and_a_batch(client):
    ids = [upload_synthetic(client, s, f"img{s}.tif") for s in (1, 2)]
    job = wait(client, client.post("/api/jobs", json={"image_ids": ids}).json()["id"])
    one = client.get(f"/api/analyses/{job['items'][0]['analysis_id']}/cell-cycle").json()
    assert one["relative"] is False and "DNA content" in one["assumption"]
    r = one["result"]
    assert r["n_used"] + r["n_excluded"] == job["items"][0]["n_objects"]
    assert not r["ok"] and any("usable nuclei" in w for w in r["warnings"])  # ~60 nuclei only
    assert len(one["nuclei"]["dna"]) == len(one["nuclei"]["phase"]) == len(one["nuclei"]["label"])
    pooled = client.get(f"/api/jobs/{job['id']}/cell-cycle").json()
    assert pooled["relative"] is True and len(pooled["per_image"]) == 2
    assert set(pooled["nuclei"]["image"]) <= {"img1.tif", "img2.tif"}
    assert client.get("/api/analyses/" + "0" * 32 + "/cell-cycle").status_code == 404
