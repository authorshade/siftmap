import subprocess
import sys
import time

import pytest
from conftest import write
from fastapi.testclient import TestClient

from siftmap import actions, embeddings
from siftmap.server import create_app

BASE = "http://127.0.0.1:8737"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(embeddings, "load_embedder", embeddings.WordEmbedder)
    monkeypatch.setattr(actions, "move_to_trash", lambda path: path.unlink())
    home = tmp_path / "app-home"
    home.mkdir()
    app = create_app("secret", home)
    yield app
    app.state.session.cache.close()


@pytest.fixture
def client(app):
    client = TestClient(app, base_url=BASE)
    assert client.get("/?token=secret").status_code == 200
    return client


def scan(client, root):
    response = client.post("/api/scan", json={"path": str(root)})
    assert response.status_code == 200, response.text
    for _ in range(200):
        status = client.get("/api/status").json()
        if status["scan"] is None:
            assert status["error"] == ""
            return client.get("/api/graph").json()
        time.sleep(0.02)
    pytest.fail("scan did not finish")


def test_needs_the_token(app):
    stranger = TestClient(app, base_url=BASE)
    assert stranger.get("/").status_code == 401
    assert stranger.get("/?token=wrong").status_code == 401
    assert stranger.get("/api/status").status_code == 401
    assert stranger.get("/static/app.js").status_code == 401


def test_rejects_other_hosts_and_origins(client):
    assert client.get("/api/status", headers={"Host": "evil.example:8737"}).status_code == 403
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/undo", json={}, headers=evil).status_code == 403
    same = {"Origin": BASE}
    assert client.post("/api/scan/cancel", json={}, headers=same).status_code == 200


def test_whole_round(client, library):
    assert client.get("/api/graph").status_code == 409
    page = scan(client, library)
    [group] = page["duplicates"]

    refused = client.post("/api/trash", json={"ids": group["files"]})
    assert refused.status_code == 409 and refused.json()["code"] == "last_copy"
    extra = [i for i in group["files"] if i != group["keep"]]
    assert client.post("/api/trash", json={"ids": extra}).json()["done"] == extra
    assert client.get("/api/graph").json()["duplicates"] == []

    cluster = next(c for c in page["clusters"] if "bread" in c["label"])
    moved = client.post("/api/collect", json={"ids": cluster["files"], "name": "Bread"})
    assert len(moved.json()["done"]) == 2
    assert client.get("/api/status").json()["undo"]["files"] == 2
    assert len(client.post("/api/undo", json={}).json()["done"]) == 2
    assert (library / "recipes/bread.md").exists()


def test_previews(client, library):
    write(library / "page.html", "<script>alert(1)</script>" + "words here " * 10)
    nodes = {n["name"]: n["id"] for n in scan(client, library)["nodes"]}
    image = client.get(f"/api/files/{nodes['beach.png']}/thumbnail")
    assert image.headers["content-type"] == "image/png"
    details = client.get(f"/api/files/{nodes['bread.md']}").json()
    assert details["snippet"].startswith("Sourdough")
    assert client.get(f"/api/files/{nodes['bread.md']}/thumbnail").status_code == 404
    assert client.get("/api/files/9999").status_code == 404


def test_folder_picker(client, library):
    listing = client.get("/api/folders", params={"path": str(library)}).json()
    assert [f["name"] for f in listing["folders"]] == ["downloads", "home", "photos", "recipes"]
    assert client.get("/api/folders", params={"path": "relative"}).status_code == 404


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows file attributes")
def test_folder_picker_leaves_out_hidden_links(client, tmp_path):
    import _winapi

    (tmp_path / "Documents").mkdir()
    link = tmp_path / "Application Data"
    _winapi.CreateJunction(str(tmp_path / "Documents"), str(link))
    subprocess.run(["attrib", "+h", "+s", "/l", str(link)], check=True)
    listing = client.get("/api/folders", params={"path": str(tmp_path)}).json()
    assert "Application Data" not in [f["name"] for f in listing["folders"]]


def test_offers_a_new_scan_once_the_model_is_there(client, monkeypatch):
    monkeypatch.setattr(embeddings, "download_model", lambda: None)
    client.post("/api/model", json={})
    for _ in range(100):
        if client.get("/api/status").json()["model"] != "downloading":
            break
        time.sleep(0.02)
    assert client.get("/api/status").json()["model"] == "ready"
