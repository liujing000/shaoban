from tests.conftest import RawTestClient

from app.auth import mint_user_token
from app.main import app


def test_invite_gate_login_isolation_and_revocation(monkeypatch):
    monkeypatch.setenv("INVITE_REQUIRED", "1")
    monkeypatch.setenv("AUTH_SECRET", "synthetic-auth-secret")
    monkeypatch.setenv("HARNESS_ADMIN_TOKENS", "test:synthetic-invite-admin-token:invites:manage")
    auth = {"Authorization": "Bearer synthetic-invite-admin-token"}
    admin = RawTestClient(app)
    guest = RawTestClient(app)
    other_device = RawTestClient(app)
    old_auth = {"Authorization": "Bearer " + mint_user_token("synthetic-previous-user")}
    path = "/api/admin/invites"

    assert guest.get("/", follow_redirects=False).headers["location"] == "/invite"
    assert guest.post("/api/session").status_code == 401
    assert guest.post("/api/session", headers=old_auth).status_code == 401
    assert guest.get("/api/todos", headers=old_auth).status_code == 401
    assert guest.post(path, json={"label": "guest"}).status_code == 401
    invalid = "synthetic-invalid-invite"
    reply = guest.post("/api/invite/login", json={"code": invalid})
    assert reply.status_code == 401 and invalid not in reply.text

    created = admin.post(path, headers=auth, json={"label": "guest"})
    assert created.status_code == 201, created.text
    invite = created.json()
    code = invite["code"]
    assert code not in admin.get(path, headers=auth).text

    cross_origin = guest.post("/api/invite/login", json={"code": code},
                              headers={"Origin": "https://another.example"})
    assert cross_origin.status_code == 403
    proxy_login = RawTestClient(app).post("/api/invite/login", json={"code": code},
                                         headers={"Origin": "https://testserver"})
    assert proxy_login.status_code == 200 and "Secure" in proxy_login.headers["set-cookie"]

    first = guest.post("/api/invite/login", json={"code": code})
    assert first.status_code == 200 and "HttpOnly" in first.headers["set-cookie"]
    uid = first.json()["data"]["user_id"]
    assert guest.get("/").status_code == 200
    assert guest.get("/api/todos").status_code == 200
    assert other_device.post("/api/invite/login", json={"code": code}).json()["data"]["user_id"] == uid
    second = admin.post(path, headers=auth, json={"label": "other"}).json()
    assert second["user_id"] != uid
    assert guest.get("/api/todos", params={"user_id": second["user_id"]}).status_code == 404

    assert admin.post(f"{path}/{invite['id']}/revoke", headers=auth).status_code == 200
    assert guest.get("/api/todos").status_code == 401
    assert guest.post("/api/session").status_code == 401
    assert other_device.post("/api/invite/login", json={"code": code}).status_code == 401

    monkeypatch.setenv("INVITE_REQUIRED", "0")
    assert guest.get("/api/todos").status_code == 403
