"""An invitation is a revocable login credential for one independent account."""
import hashlib
import os
import re
import secrets

from fastapi import HTTPException
from sqlalchemy import select

from app.admin.models import AdminInvite, AdminUserFlag, now
from app.admin.store import change, session
from app.data_access.admin import admin_session


def required() -> bool:
    return os.getenv("INVITE_REQUIRED", "").strip().lower() in {"1", "true", "yes", "on"}


def _public(row):
    return {"id": row.id, "label": row.label, "user_id": row.user_id,
            "created_at": row.created_at.isoformat(), "revoked": row.revoked_at is not None}


def list_invites():
    with session() as db:
        rows = db.scalars(select(AdminInvite).order_by(AdminInvite.created_at.desc(), AdminInvite.id))
        return [_public(row) for row in rows]


def _digest(code):
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def create(label, principal):
    code = "sbi_" + secrets.token_urlsafe(24)
    with session(write=True) as db:
        row = AdminInvite(id=secrets.token_hex(16), user_id="u_" + secrets.token_hex(12),
                          label=label, code_hash=_digest(code), created_at=now())
        db.add(row)
        public = _public(row)
        change(db, principal, "invite", row.id, {}, public)
    return {**public, "code": code}


def revoke(invite_id, principal):
    with session(write=True) as db:
        row = db.get(AdminInvite, invite_id)
        if row is None:
            raise HTTPException(404, "未找到邀请码")
        if row.revoked_at is None:
            before = _public(row)
            row.revoked_at = now()
            # The existing access flag keeps this account disabled even if
            # the operator later switches the installation to public mode.
            flag = db.get(AdminUserFlag, row.user_id)
            if flag is None:
                db.add(AdminUserFlag(user_id=row.user_id, disabled_at=row.revoked_at))
            elif flag.disabled_at is None:
                flag.disabled_at = row.revoked_at
            change(db, principal, "invite", row.id, before, _public(row))
        return _public(row)


def owner_for_code(code: str) -> str | None:
    if not re.fullmatch(r"sbi_[A-Za-z0-9_-]{32}", code):
        return None
    with admin_session() as db:
        return db.scalar(select(AdminInvite.user_id).where(
            AdminInvite.code_hash == _digest(code), AdminInvite.revoked_at.is_(None)))


def permits(user_id: str | None) -> bool:
    if not user_id:
        return False
    if not required():
        return True
    with admin_session() as db:
        return db.scalar(select(AdminInvite.id).where(
            AdminInvite.user_id == user_id, AdminInvite.revoked_at.is_(None))) is not None
