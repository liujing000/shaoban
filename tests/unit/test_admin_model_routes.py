import json

import pytest
from fastapi import HTTPException

from app.admin import model_routes
from app.agent.harness.admin import AdminPrincipal
from app.gateway.config import get_config


def test_test_publish_replace_and_restore(monkeypatch):
    principal = AdminPrincipal("test-admin", "test", frozenset({"*"}))
    probes = []

    def probe(spec, **kwargs):
        from app.gateway.providers import Completion
        probes.append((spec.base_url, kwargs["api_key"]))
        return Completion(content='{"ok":true}')

    monkeypatch.setattr(model_routes.providers, "probe", probe)
    key = "synthetic-private-provider-key"
    request = model_routes.ModelUpdate(
        version=model_routes.view()["version"],
        fast={"provider": "deepseek", "model": "synthetic-model", "api_key": key},
    )
    assert model_routes.test_connection(request)["ok"]
    assert model_routes.view()["source"] == "server"
    saved = model_routes.publish(request, principal)
    assert saved["source"] == "admin"
    assert key not in json.dumps(saved)
    assert key not in repr(get_config())
    assert get_config().chain("fast")[0].api_key() == key
    assert get_config().chain("strong")[0].model == "synthetic-model"
    assert probes == [("https://api.deepseek.com/v1", key)] * 4
    with pytest.raises(HTTPException) as stale:
        model_routes.publish(request, principal)
    assert stale.value.status_code == 409
    restored = model_routes.restore(saved["version"], principal)
    assert restored["source"] == "server"
    assert get_config().chain("fast")[0].model != "synthetic-model"


def test_permissions_failure_and_sanitized_validation(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.admin.api import router

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    base = "/api/admin/model-routes"
    reader = "synthetic-read-only-admin-token"
    publisher = "synthetic-publish-admin-token"
    monkeypatch.setenv("HARNESS_ADMIN_TOKENS",
                       f"read:{reader}:routes:read,publish:{publisher}:routes:read|routes:write|routes:publish")
    before = model_routes.view()
    private = "synthetic-value-never-in-errors"
    payload = {"version": before["version"],
               "fast": {"provider": "deepseek", "model": "my-model", "api_key": private}}
    auth = lambda token: {"Authorization": f"Bearer {token}"}
    assert client.get(base).status_code == 401
    assert client.get(base, headers=auth(reader)).status_code == 200
    assert client.put(base, headers=auth(reader), json=payload).status_code == 403
    response = client.put(base, headers=auth(publisher), json={"fast": private})
    assert response.status_code == 422 and private not in response.text

    def fail(*args, **kwargs):
        raise model_routes.providers.ProviderError("auth", private)

    real_probe = model_routes.providers.probe
    monkeypatch.setattr(model_routes.providers, "probe", fail)
    response = client.put(base, headers=auth(publisher), json=payload)
    assert response.status_code == 422 and private not in response.text
    assert model_routes.view() == before

    from app.gateway import core, providers
    from app.admin.models import AdminModelConfig
    from app.data_access.admin import admin_session

    requests = []
    rejected = False

    def upstream(request):
        import httpx
        requests.append((request.url.host, json.loads(request.content)["model"]))
        assert request.headers["Authorization"] == f"Bearer {private}"
        if rejected:
            return httpx.Response(401, json={"message": private})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok":true}'}}]})

    monkeypatch.setattr(model_routes.providers, "probe", real_probe)
    import httpx
    providers.set_transport_factory(lambda: httpx.MockTransport(upstream))
    try:
        response = client.put(base, headers=auth(publisher), json=payload)
        assert response.status_code == 200 and private not in response.text
        with admin_session() as db:
            assert private not in db.get(AdminModelConfig, 1).ciphertext
        result = core.complete("Synthetic system", "Synthetic user", tier="fast", task="chat")
        assert result.ok and result.spec.model == "my-model"
        assert requests == [("api.deepseek.com", "my-model")] * 3
        rejected = True
        result = core.complete("Synthetic system", "Synthetic user", tier="fast", task="chat")
        assert not result.ok and "auth" in result.last_error and private not in result.last_error
        assert client.post(base + "/restore", headers=auth(publisher),
                           json={"version": response.json()["version"]}).status_code == 200
    finally:
        providers.set_transport_factory(None)
