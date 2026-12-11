import pytest
from datetime import datetime, timezone
from app.data_access import user_scope, NotFound
from app.todos import service
from app.worklog import service as worklog

@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(service, 'now', lambda: datetime(2026,12,10,2,tzinfo=timezone.utc))


def test_lifecycle_confirmation_and_duplicate_link(uid):
    row = service.create(uid, '折三只纸飞机', '纸飞机小队', '明天', 'request-one')
    assert row['due_date'] == '2026-12-11' and not row['due_at']
    assert service.create(uid, '折三只纸飞机', '纸飞机小队', '明天', 'request-one')['id'] == row['id']
    done = service.change(uid, row['id'], 1, status='done')
    assert done['offer_worklog'] and not done['work_entry_id']
    with pytest.raises(ValueError): service.link_worklog(uid, row['id'], done['version'], False)
    linked = service.link_worklog(uid, row['id'], done['version'], True)
    assert service.link_worklog(uid, row['id'], done['version'], True)['work_entry_id'] == linked['work_entry_id']
    assert len(worklog.entries(uid,'2026-12-10')) == 1
    with pytest.raises(ValueError): service.change(uid,row['id'],1,status='open')
    reopened = service.change(uid,row['id'],linked['version'],status='open')
    assert not reopened['work_entry_id']
    assert len(service.history(uid,row['id'])) >= 4


def test_isolation_validation_and_precision(uid):
    row = service.create(uid,'读一章')
    assert not row['due_at'] and not row['due_date']
    with user_scope('another'):
        assert service.listing('another') == []
        with pytest.raises(NotFound): service.change('another',row['id'],1,status='done')
    for due in ['明天三点','今天上午九点','2026-02-30']:
        with pytest.raises(ValueError): service.create(uid,'读一章',due_text=due)
    with pytest.raises(ValueError): service.create(uid,'密码是 Abc123456')
    with pytest.raises(ValueError): service.change(uid,row['id'],1,arbitrary='no')


def test_overdue_and_http_identity(uid,client,auth,monkeypatch):
    row=service.create(uid,'读一章',due_text='今天下午三点')
    monkeypatch.setattr(service,'now',lambda:datetime(2026,12,10,8,tzinfo=timezone.utc))
    assert service.listing(uid,'overdue')[0]['id']==row['id']
    headers=auth(uid)
    assert client.get('/api/todos',headers=headers).status_code==200
    r=client.post('/api/todos',headers=headers,json={'title':'折纸','request_id':'http-one'})
    assert r.status_code==200,r.text
    rid=r.json()['data']['id']
    assert client.patch(f'/api/todos/{rid}',headers=auth('another'),json={'version':1,'status':'done'}).status_code==404
    assert client.post(f'/api/todos/{rid}/worklog',headers=headers,json={'version':1,'confirmed':True}).status_code==422


def test_link_rollback_and_private_receipts(uid,monkeypatch):
    row=service.create(uid,'折纸')
    done=service.change(uid,row['id'],1,status='done')
    from app.data_access import todos as store
    original=store.change
    def fail(*a,**kw): raise RuntimeError('synthetic failure')
    monkeypatch.setattr(store,'change',fail)
    with pytest.raises(RuntimeError): service.link_worklog(uid,row['id'],done['version'],True)
    assert worklog.entries(uid,'2026-12-10')==[]
    monkeypatch.setattr(store,'change',original)
    assert not service.listing(uid,'done')[0]['work_entry_id']
    from app.data_access.execution_receipts import add,recent
    from app.agent.execution import receipt
    add(uid,'','todos',receipt('unknown'))
    with user_scope('another'): assert recent('another')==[]


def test_todo_chat_clarifies_time_and_never_logs_work(uid,monkeypatch):
    from app.todos import chat
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'title':'折纸','due_text':'明天三点'}})
    result=chat.respond(uid,'todo.create','明天三点折纸')
    assert result['execution']['state']=='needs_input'
    assert service.listing(uid)==[]
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'title':'折纸','due_text':'明天下午三点'}})
    result=chat.respond(uid,'todo.create','明天下午三点折纸')
    row=result['todo']
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'todo_id':row['id'],'version':1,'patch':{'status':'done'}}})
    result=chat.respond(uid,'todo.update','折纸完成了')
    assert result['todo']['offer_worklog']
    assert worklog.entries(uid,'2026-12-10')==[]


def test_http_rejects_null_and_false_confirmation(uid,client,auth):
    row=service.create(uid,'折纸')
    headers=auth(uid)
    for patch in ({'due_text':None},{'project':None},{'title':None}):
        assert client.patch(f"/api/todos/{row['id']}",headers=headers,json={'version':1,**patch}).status_code==422


def test_todo_frontend_confirmation_flow():
    import subprocess
    result=subprocess.run(['node','tests/unit/todos_ui.mjs'],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stdout+result.stderr


def test_relative_deadline_retry_keeps_original_result(uid,monkeypatch):
    row=service.create(uid,'折纸',due_text='十分钟后',request_id='retry-relative')
    monkeypatch.setattr(service,'now',lambda:datetime(2026,12,11,2,tzinfo=timezone.utc))
    assert service.create(uid,'折纸',due_text='十分钟后',request_id='retry-relative')['due_at']==row['due_at']
    with pytest.raises(ValueError): service.create(uid,'折纸',due_text='半小时后',request_id='retry-relative')


def test_malformed_model_patch_does_not_crash(uid,monkeypatch):
    from app.todos import chat
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'patch':'done'}})
    assert chat.respond(uid,'todo.update','完成折纸')['execution']['state']=='needs_input'


def test_screenshot_request_and_existing_pending_can_create_tomorrow_morning(uid,monkeypatch):
    from app.todos import chat
    original='给我记一条明天的待办事项，明天早晨9点去上班。'
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**kw:{'args':{'title':'去上班','due_text':'明天早晨9点'}})
    first=chat.respond(uid,'todo.create',original)
    assert first['execution']['state']=='succeeded',first
    assert first['todo']['due_at']=='2026-12-11T09:00:00+08:00'
    # A thread left pending by the old parser must be recoverable after upgrade.
    pending={'tool':'todo.create','turns':[{'content':original,'at':service.now().isoformat()}]}
    followup=chat.respond(uid,'todo.create','明天嘛，明天的待办，你自己不知道日期吗？',pending)
    assert followup['execution']['state']=='succeeded',followup
    assert followup['todo']['due_at']=='2026-12-11T09:00:00+08:00'


def test_http_repeated_tomorrow_creates_owned_todo_without_clarification(uid,client,auth,monkeypatch):
    from app.gateway import llm_gateway
    def model(system,user,**kwargs):
        if 'Select one tool' in system:return {'tool':'todo.create','confidence':.99}
        return {'args':{'title':'去上班','due_text':'明天早晨9点'}}
    monkeypatch.setattr(llm_gateway,'has_llm',lambda *a:True)
    monkeypatch.setattr(llm_gateway,'chat_json',model)
    r=client.post('/api/chat',headers=auth(uid),json={'message':'给我记一条明天的待办事项，明天早晨9点去上班。'})
    assert r.status_code==200,r.text
    out=r.json()
    assert out['status']=='todos' and out['data']['execution']['state']=='succeeded'
    assert out['data']['todo']['due_at']=='2026-12-11T09:00:00+08:00'
    assert len(service.listing(uid))==1


@pytest.mark.parametrize('selected',['assistant.status','todo.list'])
def test_date_complaint_does_not_route_existing_todo_to_capability_status(uid,client,auth,monkeypatch,selected):
    from app.gateway import llm_gateway
    from app.graph import update_thread_state,new_thread_id
    original='给我记一条明天的待办事项，明天早晨9点去上班。'
    tid=new_thread_id()
    update_thread_state(tid,{'user_id':uid,'thread_id':tid,'pending_todo':{'tool':'todo.create','turns':[{'content':original,'at':service.now().isoformat()}]}})
    def model(system,user,**kw):
        if 'Select one tool' in system:return {'tool':selected,'confidence':.99}
        return {'args':{'title':'去上班','due_text':'明天早晨9点'}}
    monkeypatch.setattr(llm_gateway,'has_llm',lambda *a:True)
    monkeypatch.setattr(llm_gateway,'chat_json',model)
    r=client.post('/api/chat',headers=auth(uid),json={'thread_id':tid,'message':'明天嘛，明天的待办，你自己不知道日期吗？'})
    assert r.status_code==200,r.text
    assert r.json()['data'].get('todo'),r.json()
    assert r.json()['data']['todo']['due_at']=='2026-12-11T09:00:00+08:00'


def test_explicit_capability_question_can_leave_pending_todo(uid,client,auth,monkeypatch):
    from app.gateway import llm_gateway
    from app.graph import update_thread_state,new_thread_id,get_thread_snapshot
    tid=new_thread_id()
    update_thread_state(tid,{'user_id':uid,'thread_id':tid,'pending_todo':{'tool':'todo.create','turns':[{'content':'记一个待办','at':service.now().isoformat()}]}})
    def model(system,user,**kw):
        if 'Select one tool' in system:return {'tool':'assistant.status','confidence':.99}
        return {'unrelated':True}
    monkeypatch.setattr(llm_gateway,'has_llm',lambda *a:True)
    monkeypatch.setattr(llm_gateway,'chat_json',model)
    out=client.post('/api/chat',headers=auth(uid),json={'thread_id':tid,'message':'换个话题，你现在支持哪些功能？'}).json()
    assert out['data']['execution']['state']=='succeeded'
    assert '待办' in out['data']['messages'][0]['content']
    assert service.listing(uid)==[]
    assert not get_thread_snapshot(tid)['values'].get('pending_todo')


def test_explicit_list_request_does_not_execute_pending_create(uid,client,auth,monkeypatch):
    from app.gateway import llm_gateway
    from app.graph import update_thread_state,new_thread_id,get_thread_snapshot
    import json
    tid=new_thread_id()
    update_thread_state(tid,{'user_id':uid,'thread_id':tid,'pending_todo':{'tool':'todo.create','turns':[{'content':'明天9点去上班','at':service.now().isoformat()}]}})
    def model(system,user,**kw):
        if 'Select one tool' in system:return {'tool':'todo.list','confidence':.99}
        payload=json.loads(user)
        return {'unrelated':True} if payload.get('pending') else {'args':{}}
    monkeypatch.setattr(llm_gateway,'has_llm',lambda *a:True)
    monkeypatch.setattr(llm_gateway,'chat_json',model)
    out=client.post('/api/chat',headers=auth(uid),json={'thread_id':tid,'message':'先别创建，列出全部待办'}).json()
    assert out['data']['execution']['state']=='succeeded'
    assert '没有待办' in out['data']['messages'][0]['content']
    assert service.listing(uid)==[]
    assert not get_thread_snapshot(tid)['values'].get('pending_todo')
