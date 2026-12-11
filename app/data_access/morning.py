"""Owned fixed-city preferences and immutable morning snapshots."""
import json
import uuid
from sqlalchemy import text,String,Text,Integer,UniqueConstraint,select,update
from sqlalchemy.orm import Mapped,mapped_column
from sqlalchemy.exc import IntegrityError
from app.db import Base,init_db
from app.data_access import NotFound
from app.data_access.session import memory_session,write_session

MORNING_SCHEDULE_PREDICATE=text("job_kind = 'morning_brief' AND status NOT IN ('deleted','completed')")

class MorningSettings(Base):
    __tablename__='morning_settings'
    user_id:Mapped[str]=mapped_column(String(128),primary_key=True)
    city:Mapped[str]=mapped_column(String(100))
    region:Mapped[str]=mapped_column(String(100),default='')
    country_code:Mapped[str]=mapped_column(String(2),default='')
    location_id:Mapped[int]=mapped_column(Integer,default=0)
    version:Mapped[int]=mapped_column(Integer,default=1)

class MorningBrief(Base):
    __tablename__='morning_briefs'
    __table_args__=(UniqueConstraint('user_id','period_key',name='uq_morning_period'),)
    id:Mapped[str]=mapped_column(String(32),primary_key=True,default=lambda:uuid.uuid4().hex)
    user_id:Mapped[str]=mapped_column(String(128),index=True)
    day:Mapped[str]=mapped_column(String(10),index=True)
    period_key:Mapped[str]=mapped_column(String(128))
    snapshot:Mapped[str]=mapped_column(Text)
    created_at:Mapped[str]=mapped_column(String(64))

def settings(uid):
    init_db()
    with memory_session() as session:
        row=session.scalar(select(MorningSettings).where(MorningSettings.user_id==uid))
        return {c.name:getattr(row,c.name) for c in row.__table__.columns if c.name!='user_id'} if row else None

def _save_settings(uid,version,data):
    init_db()
    with write_session() as session:
        row=session.scalar(select(MorningSettings).where(MorningSettings.user_id==uid).with_for_update())
        if row is None:
            if version!=0:raise ValueError('设置已更新，请刷新后重试')
            row=MorningSettings(user_id=uid,version=1,**data);session.add(row)
        else:
            count=session.execute(update(MorningSettings).where(MorningSettings.user_id==uid,MorningSettings.version==version).values(**data,version=version+1)).rowcount
            if count!=1:raise ValueError('设置已更新，请刷新后重试')
        session.flush();session.refresh(row)
        return {c.name:getattr(row,c.name) for c in row.__table__.columns if c.name!='user_id'}

def unpack(row):
    return {'id':row.id,'day':row.day,'created_at':row.created_at,**json.loads(row.snapshot)}

def get(uid,brief_id=None,period_key=None):
    init_db()
    with memory_session() as session:
        query=select(MorningBrief).where(MorningBrief.user_id==uid)
        query=query.where(MorningBrief.id==brief_id) if brief_id else query.where(MorningBrief.period_key==period_key)
        row=session.scalar(query)
        return unpack(row) if row else None

def _save(uid,day,period_key,snapshot,at):
    init_db()
    with write_session() as session:
        row=session.scalar(select(MorningBrief).where(MorningBrief.user_id==uid,MorningBrief.period_key==period_key))
        if row:return unpack(row)
        row=MorningBrief(user_id=uid,day=day,period_key=period_key,snapshot=json.dumps(snapshot,ensure_ascii=False),created_at=at)
        session.add(row);session.flush();return unpack(row)

def history(uid):
    init_db()
    with memory_session() as session:
        return [{'id':r.id,'day':r.day,'created_at':r.created_at,'title':json.loads(r.snapshot)['title'],'partial':json.loads(r.snapshot)['partial']} for r in session.scalars(select(MorningBrief).where(MorningBrief.user_id==uid).order_by(MorningBrief.created_at.desc(),MorningBrief.id).limit(30))]


def save_settings(uid,version,data):
    try:return _save_settings(uid,version,data)
    except IntegrityError as exc:raise ValueError('设置已更新，请刷新后重试') from exc


def save(uid,day,period_key,snapshot,at):
    try:return _save(uid,day,period_key,snapshot,at)
    except IntegrityError:
        existing=get(uid,period_key=period_key)
        if existing:return existing
        raise
