"""Owner-scoped work records; report text lives in existing graph checkpoints."""
from datetime import datetime, timezone
import json
import uuid

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, init_db
from app.data_access import NotFound
from app.data_access.session import memory_session


class WorkEntry(Base):
    __tablename__ = 'work_entries'
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True)
    project: Mapped[str] = mapped_column(String(120), index=True)
    work_date: Mapped[str] = mapped_column(String(10), index=True)
    category: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    original_content: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class WorkReport(Base):
    __tablename__ = 'work_reports'
    __table_args__ = (UniqueConstraint('user_id', 'period_key', name='uq_work_report_period'),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    user_id: Mapped[str] = mapped_column(String(128), index=True)
    work_date: Mapped[str] = mapped_column(String(10), index=True)
    project: Mapped[str] = mapped_column(String(120), default='')
    thread_id: Mapped[str] = mapped_column(String(64), unique=True)
    period_key: Mapped[str] = mapped_column(String(128))
    sources_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def serialize(row):
    out = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    out.pop('user_id', None)
    for key in ('created_at', 'updated_at'):
        if key in out:
            out[key] = out[key].replace(tzinfo=timezone.utc).isoformat()
    if 'sources_json' in out:
        out['sources'] = json.loads(out.pop('sources_json'))
    return out


def add(uid, data):
    init_db()
    with memory_session() as session:
        row = WorkEntry(user_id=uid, original_content=data['content'], **data)
        session.add(row)
        session.flush()
        return serialize(row)


def listing(uid, day, project=''):
    init_db()
    with memory_session() as session:
        query = select(WorkEntry).where(WorkEntry.user_id == uid, WorkEntry.work_date == day)
        if project:
            query = query.where(WorkEntry.project == project)
        return [serialize(r) for r in session.scalars(query.order_by(WorkEntry.id))]


def edit(uid, entry_id, version, patch):
    init_db()
    with memory_session() as session:
        row = session.scalar(select(WorkEntry).where(WorkEntry.user_id == uid, WorkEntry.id == entry_id))
        if row is None:
            raise NotFound()
        count = session.execute(update(WorkEntry).where(WorkEntry.user_id == uid, WorkEntry.id == entry_id,
                    WorkEntry.version == version).values(**patch, version=version + 1,
                    updated_at=datetime.now(timezone.utc))).rowcount
        if count != 1:
            raise ValueError('这条记录已更新，请刷新后重试')
        session.refresh(row)
        return serialize(row)


def report_index(uid, *, report_id=None, period_key=None):
    init_db()
    with memory_session() as session:
        query = select(WorkReport).where(WorkReport.user_id == uid)
        query = query.where(WorkReport.id == report_id) if report_id else query.where(WorkReport.period_key == period_key)
        row = session.scalar(query)
        return serialize(row) if row else None


def save_report(uid, day, project, thread_id, sources, period_key):
    with memory_session() as session:
        row = WorkReport(user_id=uid, work_date=day, project=project, thread_id=thread_id,
                         sources_json=json.dumps(sources, ensure_ascii=False), period_key=period_key)
        session.add(row)
        session.flush()
        return serialize(row)


def reports(uid, day):
    init_db()
    with memory_session() as session:
        return [serialize(r) for r in session.scalars(select(WorkReport).where(
            WorkReport.user_id == uid, WorkReport.work_date == day).order_by(WorkReport.created_at.desc()))]
