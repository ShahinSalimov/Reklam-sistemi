import importlib

from fastapi.testclient import TestClient


def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "gizli-parol-123")
    import app.main
    return TestClient(importlib.reload(app.main).app, base_url="https://testserver")


def test_without_password_is_closed(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get("/api/clients").status_code == 401
    assert c.get("/?key=sehv").status_code == 401


def test_invite_link_signs_in_and_hides_key(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    r = c.get("/?key=gizli-parol-123", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "gizli-parol-123" not in cookie
    assert c.get("/api/clients").status_code == 200


def test_install_files_are_public(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    for path in ("/manifest.json", "/icon.png", "/icon-192.png", "/logo.svg"):
        assert c.get(path).status_code == 200, path
