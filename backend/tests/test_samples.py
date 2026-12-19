from fastapi.testclient import TestClient

from bioimage_backend.app import create_app


def test_samples_listed_and_loadable(tmp_path):
    client = TestClient(create_app(tmp_path))
    listed = {s["name"]: s for s in client.get("/api/samples").json()}
    assert listed["bbbc039"]["available"] and listed["bbbc039"]["kind"] == "real"
    rec = client.post("/api/samples/bbbc039").json()
    assert rec["metadata"]["width"] == 696 and rec["metadata"]["height"] == 520
    assert len(client.get("/api/images").json()) == 1


def test_unknown_sample_is_404(tmp_path):
    client = TestClient(create_app(tmp_path))
    assert client.post("/api/samples/..%2Fsecret").status_code == 404
    assert client.post("/api/samples/nope").status_code == 404
