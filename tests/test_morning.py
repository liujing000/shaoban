from datetime import datetime, timezone
import pytest
from app.data_access import user_scope,NotFound
from app.morning import service
from app.todos import service as todos
from app.worklog import service as worklog

AT=datetime(2026,12,10,0,tzinfo=timezone.utc)
WEATHER={'status':'ok','location_id':123,'city':'太原','region':'山西省','country':'中国','country_code':'CN','timezone':'Asia/Shanghai','weather':'晴','current':{'temperature_2m':5,'apparent_temperature':3},'data_time':AT.isoformat(),'fetched_at':AT.isoformat(),'attribution':'Open-Meteo'}
@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(service,'now',lambda:AT)
    monkeypatch.setattr(todos,'now',lambda:datetime(2026,12,9,0,tzinfo=timezone.utc))
    monkeypatch.setattr(service,'lookup_weather',lambda **kw:dict(WEATHER))

def test_owned_fixed_city_and_version(uid):
    assert service.settings(uid)['city']=='太原市'
    saved=service.save_settings(uid,0,'太原市','山西省','CN')
    assert saved['version']==1 and saved['location_id']==123
    with pytest.raises(ValueError): service.save_settings(uid,0,'太原市','山西省','CN')
    with user_scope('other'):
        assert service.settings('other')['version']==0


def test_snapshot_sources_date_boundary_and_partial_weather(uid,monkeypatch):
    due=todos.create(uid,'今日折纸',due_text='明天下午三点')
    late=todos.create(uid,'昨日阅读',due_text='今天上午九点')
    todos.create(uid,'无期限事项')
    worklog.record(uid,'纸飞机','明天折三个','plan','2026-12-09')
    worklog.record(uid,'纸飞机','已经折好','done','2026-12-09')
    monkeypatch.setattr(service,'lookup_weather',lambda **kw:{'status':'unavailable'})
    row=service.generate(uid)
    assert row['day']=='2026-12-10' and row['partial']
    assert [r['id'] for r in row['sources']['today']]==[due['id']]
    assert [r['id'] for r in row['sources']['overdue']]==[late['id']]
    assert len(row['sources']['plans'])==1
    assert '天气暂时不可用' in row['body'] and '无期限事项' not in row['body']
    todos.change(uid,due['id'],1,title='后续修改')
    assert service.get_brief(uid,row['id'])['sources']['today'][0]['title']=='今日折纸'
    with user_scope('other'):
        assert service.history('other')==[]
        with pytest.raises(NotFound):service.get_brief('other',row['id'])


def test_automatic_dedup_and_stale_day_skip(uid,monkeypatch):
    a=service.generate(uid,period_key='automatic:2026-12-10')
    monkeypatch.setattr(service,'lookup_weather',lambda **kw:(_ for _ in ()).throw(AssertionError('must reuse snapshot')))
    assert service.generate(uid,period_key='automatic:2026-12-10')['id']==a['id']
    assert service.produce({'user_id':uid,'id':1,'next_run_at':'2026-12-09T00:00:00+00:00'})['skipped']=='stale_morning'


def test_morning_schedule_is_confirmed_daily_eight_and_web_only(uid):
    from app.agent.schedules import service as schedules
    result=service.propose_schedule(uid)
    proposal=result['proposal'];preview=proposal['preview']
    assert preview['job_kind']=='morning_brief' and preview['trigger']['expr']=='0 8 * * *'
    assert preview['delivery']=='in_app' and schedules.list_schedules(uid)==[]
    schedules.decide(uid,proposal['id'],True)
    assert service.propose_schedule(uid).get('existing')


def test_morning_switch_does_not_activate_old_reminders(monkeypatch):
    from app.agent.proactive.config import ProactiveConfig
    monkeypatch.setenv('PROACTIVE_ENABLED','0');monkeypatch.setenv('WORKLOG_REPORTS_ENABLED','0');monkeypatch.setenv('MORNING_BRIEFS_ENABLED','1')
    cfg=ProactiveConfig.from_env()
    assert cfg.enabled and cfg.allows('morning_brief')
    assert not cfg.allows('one_shot_reminder') and not cfg.allows('daily_report')


def test_http_identity_settings_and_snapshots(client,auth,uid):
    headers=auth(uid)
    r=client.post('/api/morning/generate',headers=headers,json={})
    assert r.status_code==200,r.text
    rid=r.json()['data']['id']
    assert client.get(f'/api/morning/briefs/{rid}',headers=auth('other')).status_code==404
    assert client.put('/api/morning/settings',headers=headers,json={'city':'太原市','version':0}).status_code==200
    assert client.put('/api/morning/settings',headers=headers,json={'city':'太原市','version':0}).status_code==422


def test_same_name_city_requires_explicit_selection(uid,monkeypatch):
    from app.data_access import morning as store
    monkeypatch.setattr(service,'lookup_weather',lambda **kw:{'status':'ambiguous','candidates':[{'id':123,'name':'太原','region':'山西省'}]})
    result=service.save_settings(uid,0,'太原')
    assert result['needs_selection'] and store.settings(uid) is None


def test_settings_failure_keeps_last_city(uid,monkeypatch):
    service.save_settings(uid,0,'太原市','山西省')
    monkeypatch.setattr(service,'lookup_weather',lambda **kw:{'status':'unavailable'})
    with pytest.raises(ValueError):service.save_settings(uid,1,'上海市')
    assert service.settings(uid)['location_id']==123


def test_runner_generates_one_inbox_and_snapshot(uid,monkeypatch):
    from app.agent.schedules import service as schedules,runner
    from app.agent.proactive.config import ProactiveConfig
    from app.agent.proactive.store import list_pending
    monkeypatch.setattr(schedules,'now',lambda:datetime(2026,12,9,1,tzinfo=timezone.utc))
    schedule=schedules.mutate(uid,'create',{'name':'晨报','job_kind':'morning_brief','tz':'Asia/Shanghai','trigger':{'type':'cron','expr':'0 8 * * *'},'delivery':'in_app'})
    cfg=ProactiveConfig(enabled=True,worklog_only=True,morning_enabled=True,worklog_enabled=False)
    out=runner.run_schedule(uid,schedule['id'],at=AT,cfg=cfg)
    assert out['ok'] and out['morning_brief_id']
    assert len(service.history(uid))==1
    assert len([r for r in list_pending(uid) if r['kind']=='morning_brief'])==1
    runner.run_schedule(uid,schedule['id'],at=AT,cfg=cfg)
    assert len(service.history(uid))==1
    # The suite shares a database. Retire the recurring task created with a past clock.
    schedules.mutate(uid, 'delete', {'id': schedule['id']})


def test_morning_chat_returns_factual_snapshot(uid):
    from app.morning.chat import respond
    out=respond(uid,'morning.brief','生成晨报')
    assert out['execution']['state']=='succeeded'
    assert 'Open-Meteo' in out['messages'][0]['content']
    assert '昨日没有记录' in out['messages'][0]['content']


def test_morning_frontend():
    import subprocess
    result=subprocess.run(['node','tests/unit/morning_ui.mjs'],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stdout+result.stderr


def test_privacy_sandbox_hides_source_fields_and_old_snapshots(uid):
    from app import db
    worklog.record(uid,'纸飞机','晨报隐私样本','plan','2026-12-09')
    row=service.generate(uid)
    db.save_profile(uid,{'privacy_sandbox':['晨报隐私样本']})
    import json
    assert '晨报隐私样本' not in json.dumps(service.get_brief(uid,row['id']),ensure_ascii=False)
    assert 'original_content' not in json.dumps(service.generate(uid),ensure_ascii=False)


def test_two_pending_cards_cannot_create_two_morning_schedules(uid):
    from app.agent.schedules import service as schedules
    a=service.propose_schedule(uid)['proposal'];b=service.propose_schedule(uid)['proposal']
    schedules.decide(uid,a['id'],True)
    with pytest.raises(ValueError,match='晨报|晨间'):schedules.decide(uid,b['id'],True)
    assert len(schedules.list_schedules(uid,'morning_brief'))==1


def test_morning_disallows_external_delivery(uid):
    from app.agent.schedules import service as schedules
    with pytest.raises(ValueError,match='站内'):
        schedules.mutate(uid,'create',{'name':'晨报','job_kind':'morning_brief','delivery':'email','trigger':{'type':'cron','expr':'0 8 * * *'}})


def test_midnight_weather_fetch_never_saves_previous_day(uid,monkeypatch):
    moments=iter([datetime(2026,12,10,15,59,tzinfo=timezone.utc),datetime(2026,12,10,16,1,tzinfo=timezone.utc)])
    monkeypatch.setattr(service,'now',lambda:next(moments))
    out=service.produce({'user_id':uid,'id':1,'next_run_at':'2026-12-10T00:00:00+00:00'})
    assert out.get('skipped')=='stale_morning' and service.history(uid)==[]


def test_conflict_recovery_returns_winner_or_stale_version(uid,monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from app.data_access import morning as store
    winner=service.generate(uid,period_key='automatic:2026-12-10')
    def conflict(*a,**kw):raise IntegrityError('synthetic',{},Exception())
    monkeypatch.setattr(store,'_save',conflict)
    assert store.save(uid,'2026-12-10','automatic:2026-12-10',{},AT.isoformat())['id']==winner['id']
    monkeypatch.setattr(store,'_save_settings',conflict)
    with pytest.raises(ValueError,match='已更新'):store.save_settings(uid,0,{})


def test_stranded_previous_day_claim_advances_without_replay(uid,monkeypatch):
    from app.agent.schedules import service as schedules,runner
    from app.agent.schedules.models import ScheduleRun
    from app.data_access.session import SessionLocal
    monkeypatch.setattr(schedules,'now',lambda:datetime(2026,12,8,1,tzinfo=timezone.utc))
    schedule=schedules.mutate(uid,'create',{'name':'晨报','job_kind':'morning_brief','delivery':'in_app','trigger':{'type':'cron','expr':'0 8 * * *'},'tz':'Asia/Shanghai'})
    with SessionLocal() as session,session.begin():
        session.add(ScheduleRun(schedule_id=schedule['id'],user_id=uid,period_key=schedule['next_run_at']))
    result=runner.run_schedule(uid,schedule['id'],at=AT)
    assert result['skipped']
    assert schedules.get_schedule(uid,schedule['id'])['next_run_at']>AT.isoformat()
    assert service.history(uid)==[]
    schedules.mutate(uid, 'delete', {'id': schedule['id']})


def test_existing_other_task_cannot_be_converted_to_duplicate_morning(uid):
    from app.agent.schedules import service as schedules
    first=service.propose_schedule(uid)['proposal']
    schedules.decide(uid,first['id'],True)
    other=schedules.mutate(uid,'create',{'name':'手动任务','job_kind':'custom_nl','prompt_text':'读取本人记录','delivery':'in_app','trigger':{'type':'cron','expr':'0 9 * * *'}})
    with pytest.raises(ValueError,match='晨间'):
        schedules.mutate(uid,'update',{'id':other['id'],'patch':{'job_kind':'morning_brief'}})


def test_dashboard_weather_uses_current_owners_fixed_city(client,auth,uid,monkeypatch):
    captured=[]
    def lookup(**kw):captured.append(kw);return dict(WEATHER)
    monkeypatch.setattr(service,'lookup_weather',lookup)
    service.save_settings(uid,0,'太原市','山西省')
    r=client.get('/api/morning/weather',headers=auth(uid))
    assert r.status_code==200,r.text
    assert r.json()['data']['weather']['status']=='ok'
    assert captured[-1]['location_id']==123
    assert service.history(uid)==[]
    client.get('/api/morning/weather',headers=auth('other'))
    assert captured[-1]['location_id']==0
