"""Private execution history stores controlled receipts, never raw prompts."""
import json
from datetime import datetime, timezone
from sqlalchemy import String, Text, select
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base, init_db
from app.data_access.session import memory_session
class ExecutionReceipt(Base):
    __tablename__='execution_receipts'
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[str]=mapped_column(String(128),index=True)
    thread_id:Mapped[str]=mapped_column(String(128))
    operation:Mapped[str]=mapped_column(String(32))
    payload:Mapped[str]=mapped_column(Text)
    at:Mapped[str]=mapped_column(String(64))
def add(uid,tid,operation,receipt):
    init_db()
    with memory_session() as session:
        session.add(ExecutionReceipt(user_id=uid,thread_id=tid or '',operation=operation,payload=json.dumps(receipt,ensure_ascii=False),at=datetime.now(timezone.utc).isoformat()))
def recent(uid):
    init_db()
    with memory_session() as session:
        return [{'id':r.id,'operation':r.operation,'at':r.at,**json.loads(r.payload)} for r in session.scalars(select(ExecutionReceipt).where(ExecutionReceipt.user_id==uid).order_by(ExecutionReceipt.id.desc()).limit(30))]
