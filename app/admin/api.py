"""Users endpoints; every operation uses the existing harness dependencies."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from typing import Annotated

from app.agent.harness.admin import ALL_SCOPES, AdminPrincipal, AuditedAdminRoute, require_scope
from app.admin import invites, model_routes, users
from app.admin.models import AdminChangeLog
from app.admin.store import session

router = APIRouter(prefix="/api/admin", tags=["admin"], route_class=AuditedAdminRoute)


@router.get("/me")
def me(principal: AdminPrincipal = Depends(require_scope(""))):
    return {"principal": principal.name, "scopes": sorted(principal.scopes), "available_scopes": ALL_SCOPES}


@router.get("/users", dependencies=[Depends(require_scope("users:read"))])
def user_list(q: str = Query("", max_length=128), disabled: bool | None = None,
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return users.list_users(q, disabled, limit, offset)


@router.get("/schedules", dependencies=[Depends(require_scope("users:read"))])
def schedules(user_id: str | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    from app.agent.schedules.models import Schedule
    from app.agent.schedules.service import serialize
    with session() as s:
        query = select(Schedule).where(Schedule.status != 'deleted')
        if user_id is not None:
            query = query.where(Schedule.user_id == user_id)
        # Operations metadata only: no prompts, names or private output bodies.
        fields = {'id', 'user_id', 'job_kind', 'enabled', 'status', 'paused_by_idle',
                  'next_run_at', 'last_run_at', 'last_status', 'run_count', 'success_count', 'fail_count'}
        return {'items': [{k: v for k, v in serialize(row).items() if k in fields}
                          for row in s.scalars(query.order_by(Schedule.id).offset(offset).limit(limit))]}


@router.get("/users/{user_id}", dependencies=[Depends(require_scope("users:read"))])
def user_detail(user_id: str, reveal: bool = False):
    return users.detail(user_id, reveal)


@router.post("/users/{user_id}/disable")
def disable(user_id: str, principal: AdminPrincipal = Depends(require_scope("users:write"))):
    return users.set_disabled(user_id, True, principal)


@router.post("/users/{user_id}/enable")
def enable(user_id: str, principal: AdminPrincipal = Depends(require_scope("users:write"))):
    return users.set_disabled(user_id, False, principal)


@router.get("/changes", dependencies=[Depends(require_scope("audit:read"))])
def changes(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    with session() as s:
        return {"items": [{c.name: getattr(row, c.name) for c in AdminChangeLog.__table__.columns}
                          for row in s.scalars(select(AdminChangeLog).order_by(
                              AdminChangeLog.id.desc()).offset(offset).limit(limit))]}


def _admin_body(schema, error="模型配置格式无效，请检查服务商、模型名称和 API Key"):
    async def parse(request: Request):
        # Validate explicitly so FastAPI cannot echo invalid secret-bearing inputs.
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 8192:
                raise HTTPException(413, "模型配置内容过长")
            body.extend(chunk)
        try:
            return schema.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, error) from None
    return parse


@router.get("/model-routes", dependencies=[Depends(require_scope("routes:read"))])
def get_model_routes():
    return model_routes.view()


@router.post("/model-routes/test")
def test_model_routes(principal: AdminPrincipal = Depends(require_scope("routes:write")),
                      data=Depends(_admin_body(model_routes.ModelUpdate))):
    return model_routes.test_connection(data)


@router.put("/model-routes")
def publish_model_routes(principal: AdminPrincipal = Depends(require_scope("routes:publish")),
                         data=Depends(_admin_body(model_routes.ModelUpdate))):
    return model_routes.publish(data, principal)


@router.post("/model-routes/restore")
def restore_model_routes(principal: AdminPrincipal = Depends(require_scope("routes:publish")),
                         data=Depends(_admin_body(model_routes.RestoreInput))):
    return model_routes.restore(data.version, principal)


class InviteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


@router.get("/invites", dependencies=[Depends(require_scope("invites:manage"))])
def invite_list():
    return {"items": invites.list_invites(), "required": invites.required()}


@router.post("/invites", status_code=201)
def invite_create(principal: AdminPrincipal = Depends(require_scope("invites:manage")),
                  data=Depends(_admin_body(InviteInput, "请填写 1 至 80 个字符的用途备注"))):
    from fastapi.responses import JSONResponse

    return JSONResponse(invites.create(data.label, principal), status_code=201, headers={"Cache-Control": "no-store"})


@router.post("/invites/{invite_id}/revoke")
def invite_revoke(invite_id: str, principal: AdminPrincipal = Depends(require_scope("invites:manage"))):
    return invites.revoke(invite_id, principal)
