"""Todos do not create reminders. Worklog linkage requires an explicit decision."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from uuid import uuid4
from app.data_access import todos as store
from app.db import memory_transaction
from app.worklog.service import clean
from app.time_resolution import resolve_time

ZONE=ZoneInfo('Asia/Shanghai')
def now(): return datetime.now(timezone.utc)

def deadline(text):
    if not isinstance(text,str) or len(text)>200: raise ValueError('请提供有效截止时间')
    if not text: return {'due_at':'','due_date':''}
    result=resolve_time(text,at=now(),require_clock=False)
    if result['status'] not in ('ok','date_only'): raise ValueError(result['question'])
    return {'due_at':result.get('value',''),'due_date':result['date']}

def decorate(row):
    today=now().astimezone(ZONE).date().isoformat()
    overdue=bool(row['status']=='open' and ((row['due_at'] and datetime.fromisoformat(row['due_at'])<now()) or (not row['due_at'] and row['due_date'] and row['due_date']<today)))
    return {**row,'overdue':overdue,'offer_worklog':row['status']=='done' and not row['work_entry_id'],
            'deadline_display':(datetime.fromisoformat(row['due_at']).astimezone(ZONE).strftime('%Y年%m月%d日 %H:%M · 北京时间') if row['due_at'] else row['due_date']+'（仅日期）' if row['due_date'] else '无截止时间')}

def create(uid,title,project='',due_text='',request_id=''):
    if not isinstance(request_id,str) or len(request_id)>128: raise ValueError('无效请求编号')
    title=clean(uid,title,'待办标题',256)
    project=clean(uid,project,'项目',120) if project else ''
    if request_id:
        existing=store.by_request(uid,request_id)
        if existing:
            if (existing['title'],existing['project'],existing['due_input'])!=(title,project,due_text): raise ValueError('请求编号已用于其他待办，请刷新后重试')
            return decorate(existing)
    stamp=now().isoformat()
    return decorate(store.create(uid,{'title':title,'project':project,'due_input':due_text,**deadline(due_text),'request_id':request_id or uuid4().hex,'created_at':stamp,'updated_at':stamp}))

def listing(uid,view='open',project=''):
    if view not in ('all','open','done','cancelled','today','overdue'): raise ValueError('未知待办筛选')
    rows=[decorate(r) for r in store.listing(uid)]
    today=now().astimezone(ZONE).date().isoformat()
    return [r for r in rows if (not project or r['project']==project) and (view=='all' or (view=='overdue' and r['overdue']) or (view=='today' and r['status']=='open' and r['due_date']==today) or r['status']==view)]

def change(uid,tid,version,**patch):
    if isinstance(version,bool) or not isinstance(version,int) or version<1: raise ValueError('请提供有效版本')
    if not patch or set(patch)-{'title','project','due_text','status'}: raise ValueError('无效修改字段')
    values={}
    if 'title' in patch: values['title']=clean(uid,patch['title'],'待办标题',256)
    if 'project' in patch and not isinstance(patch['project'],str): raise ValueError('无效项目名称')
    if 'project' in patch: values['project']=clean(uid,patch['project'],'项目',120) if patch['project'] else ''
    if 'due_text' in patch: values.update(deadline(patch['due_text']))
    if 'status' in patch:
        status=patch['status']
        if status not in ('open','done','cancelled'): raise ValueError('无效待办状态')
        with memory_transaction() as session:
            row=store.owned(session,uid,tid)
            if row.status==status: raise ValueError('待办已经是这个状态，请刷新查看')
            values.update(status=status,completed_at=now().isoformat() if status=='done' else '',work_entry_id=None)
            return decorate(store.change(uid,tid,version,values,now().isoformat()))
    return decorate(store.change(uid,tid,version,values,now().isoformat()))

def link_worklog(uid,tid,version,confirmed):
    if confirmed is not True: raise ValueError('请先确认加入工作记录')
    from app.worklog import service as worklog
    with memory_transaction() as session:
        row=store.owned(session,uid,tid)
        if row.status!='done': raise ValueError('只有已完成待办可以加入工作记录')
        if row.work_entry_id: return decorate(store.serialize(row))
        if row.version!=version: raise ValueError('待办已更新，请刷新后再确认')
        entry=worklog.record(uid,row.project or '个人事项',row.title,'done',datetime.fromisoformat(row.completed_at).astimezone(ZONE).date().isoformat())
        return decorate(store.change(uid,tid,version,{'work_entry_id':entry['id']},now().isoformat()))

def history(uid,tid): return store.history(uid,tid)
