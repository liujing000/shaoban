"""Operator-managed chat models. Provider addresses are server controlled."""
import json
import re
from dataclasses import replace
from typing import Annotated, Literal

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints
from sqlalchemy.exc import ProgrammingError, OperationalError

from app.admin.models import AdminModelConfig, now
from app.admin.store import change, session
from app.data_access.admin import admin_session
from app.gateway import providers
from app.gateway.config import ModelSpec, TIERS
from app.secrets_vault import VaultUnavailable, _fernet, is_configured

PROVIDERS = {
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1", ("DEEPSEEK_API_KEY",)),
    "kimi": ("Kimi", "https://api.moonshot.cn/v1", ("KIMI_API_KEY", "MOONSHOT_API_KEY")),
    "qwen": ("通义千问", "https://dashscope.aliyuncs.com/compatible-mode/v1", ("DASHSCOPE_API_KEY",)),
    "openai": ("OpenAI", "https://api.openai.com/v1", ("ADMIN_OPENAI_API_KEY",)),
}


class ModelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["deepseek", "kimi", "qwen", "openai"]
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128,
                                            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]
    api_key: SecretStr = Field(default=SecretStr(""), max_length=512)


class ModelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0, strict=True)
    fast: ModelInput
    strong: ModelInput | None = None


class RestoreInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0, strict=True)


def _read():
    try:
        with admin_session() as db:
            row = db.get(AdminModelConfig, 1)
            return (row.version, row.ciphertext) if row else (0, "")
    except (OperationalError, ProgrammingError) as exc:
        # CLI callers and existing deployments may run before schema provisioning.
        if getattr(exc.orig, "sqlstate", "") == "42P01" or "no such table: admin_model_config" in str(exc.orig):
            return 0, ""
        raise


def _decode(ciphertext):
    if not ciphertext:
        return {}
    try:
        return json.loads(_fernet().decrypt(ciphertext.encode()))
    except (InvalidToken, VaultUnavailable, ValueError):
        raise HTTPException(503, "无法解密已启用的模型配置，请检查服务器加密密钥") from None


def _spec(tier, entry):
    _, url, names = PROVIDERS[entry["provider"]]
    return ModelSpec(
        id=f"admin-{tier}", model=entry["model"], vendor=entry["provider"],
        base_url=url, api_key_env=names, credential=entry["api_key"], admin_managed=True,
        params={"thinking": {"type": "disabled"}} if entry["provider"] == "deepseek" and tier == "fast" else {},
    )


def apply_override(config):
    _, ciphertext = _read()
    if not ciphertext:
        return config
    try:
        entries = _decode(ciphertext)
    except HTTPException:
        return replace(config, tiers={}, tasks={}, task_chains={}, sources=[*config.sources, "admin_locked"])
    models = dict(config.models)
    specs = {}
    for tier in TIERS:
        spec = _spec(tier, entries.get(tier) or entries["fast"])
        model_id = spec.id
        while model_id in models:
            model_id = "_" + model_id
        specs[tier] = replace(spec, id=model_id)
        models[model_id] = specs[tier]
    return replace(config, models=models, tiers={tier: [spec.id] for tier, spec in specs.items()},
                   task_chains={}, tasks={task: value if value in TIERS else "fast"
                                          for task, value in config.tasks.items()},
                   sources=[*config.sources, "admin"])


def view():
    return _view(*_read())


def _view(version, ciphertext):
    from app.gateway.config import build_config
    if ciphertext:
        try:
            entries = _decode(ciphertext)
        except HTTPException:
            return {"version": version, "source": "admin", "locked": True, "providers": _providers()}
        settings = {
            tier: {"provider": entry["provider"], "model": entry["model"],
                   "key_source": "stored" if entry["api_key"] else "server",
                   "has_key": _spec(tier, entry).has_key()}
            for tier, entry in entries.items()
        }
        return {"version": version, "source": "admin", "settings": settings,
                "providers": _providers(), "can_encrypt": is_configured()}
    config = build_config()
    effective = {}
    for tier in TIERS:
        spec = next((item for item in config.chain(tier) if item.has_key()), None)
        if spec:
            provider = next((key for key, (_, url, _) in PROVIDERS.items()
                             if url == spec.base_url.rstrip("/")), None)
            effective[tier] = {"provider": provider, "model": spec.model}
    return {"version": version, "source": "server", "effective": effective,
            "providers": _providers(), "can_encrypt": is_configured()}


def _providers():
    return [{"id": key, "label": name, "url": url} for key, (name, url, _) in PROVIDERS.items()]


def _check_version(actual, expected):
    if actual != expected:
        raise HTTPException(409, "模型配置已更新，请重新打开此页面后再操作")


def _candidate(request):
    version, ciphertext = _read()
    _check_version(version, request.version)
    old = _decode(ciphertext)
    settings = {}
    for tier, entry in (("fast", request.fast), ("strong", request.strong)):
        if entry is None:
            continue
        last = old.get(tier) or (old.get("fast") if tier == "strong" else None) or {}
        key = entry.api_key.get_secret_value().strip()
        if not key and last.get("provider") == entry.provider:
            key = last["api_key"]
        if key and (not re.fullmatch(r"[!-~]{1,512}", key) or key in entry.model):
            raise HTTPException(422, "请检查 API Key 和模型名称")
        settings[tier] = {"provider": entry.provider, "model": entry.model, "api_key": key}
    return settings


def _probe(settings):
    for tier in TIERS:
        spec = _spec(tier, settings.get(tier) or settings["fast"])
        key = spec.api_key()
        if not key:
            raise HTTPException(422, f"{tier.upper()} 缺少 API Key，请填写或配置服务器密钥")
        try:
            result = providers.probe(spec, api_key=key, system="This is a connection check.",
                                    user='Return only {"ok":true}.', tier=tier,
                                    timeout=10, temperature=0.3, max_tokens=512)
        except providers.ProviderError as exc:
            messages = {"auth": "密钥无效或没有权限", "rate_limited": "请求过多或额度不足",
                        "timeout": "连接超时", "bad_request": "请检查模型名称、额度和服务权限"}
            raise HTTPException(422, f"{tier.upper()} 测试失败。{messages.get(exc.kind, '模型服务暂不可用')}") from None
        except Exception:
            raise HTTPException(422, f"{tier.upper()} 测试失败。模型服务响应异常") from None
        try:
            decoded = json.loads(result.content)
        except ValueError:
            decoded = None
        if not isinstance(decoded, dict) or set(decoded) != {"ok"} or decoded["ok"] is not True:
            raise HTTPException(422, f"{tier.upper()} 测试失败。模型没有按要求返回 JSON")


def test_connection(request):
    _probe(_candidate(request))
    return {"ok": True}


def _write(version, ciphertext, principal):
    with session(write=True) as db:
        row = db.get(AdminModelConfig, 1)
        _check_version(row.version if row else 0, version)
        before = row.ciphertext if row else ""
        if row is None:
            row = AdminModelConfig(id=1)
            db.add(row)
        row.version = version + 1
        row.ciphertext = ciphertext
        row.updated_at = now()
        change(db, principal, "model_routes", "global",
               {"version": version, "active": bool(before)},
               {"version": row.version, "active": bool(ciphertext)})
    return _view(version + 1, ciphertext)


def publish(request, principal):
    try:
        encryption = _fernet()
    except VaultUnavailable:
        raise HTTPException(503, "请先配置服务器加密密钥 SECRETS_FERNET_KEY") from None
    settings = _candidate(request)
    _probe(settings)
    ciphertext = encryption.encrypt(json.dumps(settings).encode()).decode()
    return _write(request.version, ciphertext, principal)


def restore(version, principal):
    return _write(version, "", principal)
