"""Owner scoped, versioned todos and immutable transition history."""
from sqlalchemy import String, Text, Integer, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base, init_db
from app.data_access import NotFound
from app.data_access.session import write_session, memory_session
import json

class Todo(Base):
    __tablename__ = 'todos'
    __table_args__ = (UniqueConstraint('user_id','request_id',name='uq_todo_request'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(Text)
    project: Mapped[str] = mapped_column(String(120),default='')
    due_at: Mapped[str] = mapped_column(String(64),default='')
    due_input: Mapped[str] = mapped_column(String(200),default='')
    due_date: Mapped[str] = mapped_column(String(10),default='')
    status: Mapped[str] = mapped_column(String(16),default='open')
    version: Mapped[int] = mapped_column(Integer,default=1)
    request_id: Mapped[str] = mapped_column(String(128))
    completed_at: Mapped[str] = mapped_column(String(64),default='')
    work_entry_id: Mapped[int | None] = mapped_column(Integer,nullable=True)
    created_at: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[str] = mapped_column(String(64))

class TodoEvent(Base):
    __tablename__ = 'todo_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128),index=True)
    todo_id: Mapped[int] = mapped_column(Integer,index=True)
    detail: Mapped[str] = mapped_column(Text)
    at: Mapped[str] = mapped_column(String(64))

def serialize(row):
    return {c.name:getattr(row,c.name) for c in row.__table__.columns if c.name not in ('user_id','request_id')}

def owned(session,uid,tid):
    row=session.scalar(select(Todo).where(Todo.user_id==uid,Todo.id==tid).with_for_update())
    if row is None: raise NotFound()
    return row

def event(session,uid,row,kind,at):
    session.add(TodoEvent(user_id=uid,todo_id=row.id,detail=json.dumps({'action':kind,'version':row.version},ensure_ascii=False),at=at))

def create(uid,data):
    init_db()
    with write_session() as session:
        existing=session.scalar(select(Todo).where(Todo.user_id==uid,Todo.request_id==data['request_id']))
        if existing:
            if any(getattr(existing,k)!=data[k] for k in ('title','project','due_input')): raise ValueError('请求编号已用于其他待办，请刷新后重试')
            return serialize(existing)
        row=Todo(user_id=uid,**data); session.add(row); session.flush()
        event(session,uid,row,'create',data['created_at'])
        return serialize(row)

def listing(uid):
    init_db()
    with memory_session() as session:
        return [serialize(r) for r in session.scalars(select(Todo).where(Todo.user_id==uid).order_by(Todo.id.desc()))]

def change(uid,tid,version,patch,at):
    init_db()
    with write_session() as session:
        row=owned(session,uid,tid)
        if row.version!=version: raise ValueError('待办已更新，请刷新后再操作')
        count=session.execute(update(Todo).where(Todo.user_id==uid,Todo.id==tid,Todo.version==version).values(**patch,version=version+1,updated_at=at)).rowcount
        if count!=1: raise ValueError('待办已更新，请刷新后再操作')
        session.refresh(row); event(session,uid,row,','.join(sorted(patch)),at)
        return serialize(row)

def history(uid,tid):
    with memory_session() as session:
        owned(session,uid,tid)
        return [{'at':r.at,**json.loads(r.detail)} for r in session.scalars(select(TodoEvent).where(TodoEvent.user_id==uid,TodoEvent.todo_id==tid).order_by(TodoEvent.id))]


def by_request(uid,request_id):
    init_db()
    with memory_session() as session:
        row=session.scalar(select(Todo).where(Todo.user_id==uid,Todo.request_id==request_id))
        return serialize(row) if row else None
