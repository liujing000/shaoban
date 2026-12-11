from datetime import datetime, timezone

import pytest

from app.data_access import NotFound, user_scope
from app.worklog import service


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(service, 'now', lambda: datetime(2030, 10, 18, 11, tzinfo=timezone.utc))


def test_entries_are_owned_dated_and_versioned(uid):
    entry = service.record(uid, '少伴', '修复提醒名称', category='done')
    assert entry['work_date'] == '2030-10-18'
    assert entry['version'] == 1
    assert service.entries(uid, '2030-10-18', '另一个项目') == []
    assert service.entries(uid, '2030-10-19') == []
    with user_scope('other-user'):
        assert service.entries('other-user', '2030-10-18') == []
        with pytest.raises(NotFound):
            service.edit('other-user', entry['id'], 1, content='偷改')
    edited = service.edit(uid, entry['id'], 1, content='修复名称并完成回归测试')
    assert edited['version'] == 2
    assert edited['original_content'] == '修复提醒名称'
    with pytest.raises(ValueError, match='已更新'):
        service.edit(uid, entry['id'], 1, content='旧版本覆盖')


@pytest.mark.parametrize('patch', [dict(project=''), dict(content=''), dict(category='invented'),
                                  dict(work_date='tomorrow'), dict(content='密码是 Abc123456')])
def test_invalid_or_sensitive_entries_are_not_stored(uid, patch):
    data = dict(project='少伴', content='完成测试', category='done', work_date='2030-10-18')
    data.update(patch)
    with pytest.raises(ValueError):
        service.record(uid, **data)
    assert service.entries(uid, '2030-10-18') == []


def test_local_day_uses_beijing_midnight(uid, monkeypatch):
    monkeypatch.setattr(service, 'now', lambda: datetime(2030, 10, 18, 16, 1, tzinfo=timezone.utc))
    assert service.record(uid, '少伴', '夜间排查')['work_date'] == '2030-10-19'


def test_report_empty_day_does_not_fabricate(uid):
    result = service.create_report(uid)
    assert result['empty'] is True
    assert not result.get('thread_id')


def test_report_freezes_sources_uses_existing_confirmation_and_can_be_reopened(uid, client, auth):
    a = service.record(uid, '少伴', '修复任务名称', category='done')
    service.record(uid, '少伴', '日期解析仍在排查', category='blocked')
    service.record(uid, '学习', '阅读两章', category='progress')
    report = service.create_report(uid)
    assert report['awaiting_confirm'] is True
    assert report['confirmed'] is False
    assert '少伴' in report['draft']['body'] and '学习' in report['draft']['body']
    assert '日期解析仍在排查' in report['draft']['body']
    assert f"#{a['id']}" in report['draft']['body']
    service.edit(uid, a['id'], 1, content='后续修改')
    assert service.get_report(uid, report['id'])['sources'][0]['content'] == '修复任务名称'
    headers = auth(uid)
    tid = report['thread_id']
    token = client.post(f'/api/confirm/{tid}/token', headers=headers).json()['data']['confirm_token']
    response = client.post('/api/confirm', headers=headers, json={
        'thread_id': tid, 'confirmed': True, 'confirm_token': token,
        'edits': {'body': '这是用户核对后的日报。'}})
    assert response.status_code == 200, response.text
    final = service.get_report(uid, report['id'])
    assert final['confirmed'] is True
    assert final['draft']['body'] == '这是用户核对后的日报。'
    token = client.post(f'/api/confirm/{tid}/token', headers=headers).json()['data']['confirm_token']
    r = client.post('/api/confirm', headers=headers, json={'thread_id': tid,
        'confirmed': True, 'confirm_token': token, 'edits': {'body': '重新打开后再次校正的定稿。'}})
    assert r.status_code == 200, r.text
    assert r.json()['data']['draft']['body'] == '重新打开后再次校正的定稿。'
    assert service.get_report(uid, report['id'])['draft']['body'] == '重新打开后再次校正的定稿。'
    token = client.post(f'/api/confirm/{tid}/token', headers=headers).json()['data']['confirm_token']
    client.post('/api/confirm', headers=headers, json={'thread_id': tid, 'confirmed': True, 'confirm_token': token})
    assert service.get_report(uid, report['id'])['draft']['body'] == '重新打开后再次校正的定稿。'
    with user_scope('other-user'):
        with pytest.raises(NotFound):
            service.get_report('other-user', report['id'])


def test_report_period_is_idempotent(uid):
    service.record(uid, '少伴', '记录测试')
    a = service.create_report(uid, period_key='scheduled:2030-10-18')
    b = service.create_report(uid, period_key='scheduled:2030-10-18')
    assert a['id'] == b['id'] and a['thread_id'] == b['thread_id']


def test_worklog_http_identity_and_edit_conflict(client, auth, uid):
    headers = auth(uid)
    r = client.post('/api/worklog/entries', headers=headers, json={'project': '少伴', 'content': '完成一项测试'})
    assert r.status_code == 200, r.text
    entry = r.json()['data']
    assert client.get('/api/worklog/entries?day=2030-10-18', headers=auth('other')).json()['data'] == []
    r = client.patch(f"/api/worklog/entries/{entry['id']}", headers=headers,
                     json={'version': 1, 'content': '补充测试结果'})
    assert r.status_code == 200
    r = client.patch(f"/api/worklog/entries/{entry['id']}", headers=headers,
                     json={'version': 1, 'content': '旧值'})
    assert r.status_code == 422


def test_daily_schedule_preview_requires_confirmation(uid):
    from app.agent.schedules import service as schedules
    result = service.propose_schedule(uid)
    assert not schedules.list_schedules(uid)
    preview = result['proposal']['preview']
    assert preview['job_kind'] == 'daily_report'
    assert preview['trigger'] == {'type': 'cron', 'expr': '0 19 * * 1-5'}
    assert preview['tz'] == 'Asia/Shanghai'
    row = schedules.decide(uid, result['proposal']['id'], True)['schedule']
    assert row['delivery'] == 'in_app'


def test_daily_schedule_produces_draft_and_does_not_duplicate(uid, monkeypatch):
    from app.agent.schedules import service as schedules, runner
    from app.agent.proactive.store import list_pending
    service.record(uid, '少伴', '完成功能验证', category='done')
    monkeypatch.setattr(schedules, 'now', service.now)
    proposal = service.propose_schedule(uid)['proposal']
    row = schedules.decide(uid, proposal['id'], True)['schedule']
    instant = datetime.fromisoformat(row['next_run_at'])
    monkeypatch.setattr(service, 'now', lambda: instant)
    service.record(uid, '少伴', '当天进展', category='progress')
    first = runner.run_schedule(uid, row['id'], at=instant)
    assert first['ok'], first
    second = runner.run_schedule(uid, row['id'], at=instant)
    assert second.get('skipped')
    items = [i for i in list_pending(uid) if i['kind'] == 'daily_report']
    assert len(items) == 1
    assert items[0]['payload']['work_report_id']
    report = service.get_report(uid, items[0]['payload']['work_report_id'])
    assert report['awaiting_confirm'] and not report['confirmed']


def test_conversation_records_original_message_and_clarifies_missing_project(uid, monkeypatch):
    from app.worklog.chat import respond
    from app.gateway import llm_gateway
    monkeypatch.setattr(llm_gateway, 'chat_json', lambda *a, **k: {'args': {
        'project': '少伴', 'category': 'done'}})
    message = '记一下少伴项目：今天修复了提醒名称。'
    result = respond(uid, 'worklog.record', message)
    assert result['work_entry']['original_content'] == message
    assert result['work_entry']['project'] == '少伴'
    monkeypatch.setattr(llm_gateway, 'chat_json', lambda *a, **k: {'question': '属于哪个项目？'})
    result = respond(uid, 'worklog.record', '记一下今天完成的工作')
    assert result['_pending_worklog']['tool'] == 'worklog.record'
    assert len(service.entries(uid)) == 1


def test_report_rejection_keeps_unconfirmed_and_sources(uid, client, auth):
    service.record(uid, '少伴', '调试中', category='progress')
    report = service.create_report(uid)
    headers = auth(uid)
    token = client.post(f"/api/confirm/{report['thread_id']}/token", headers=headers).json()['data']['confirm_token']
    r = client.post('/api/confirm', headers=headers, json={'thread_id': report['thread_id'],
        'confirmed': False, 'reason': '明日计划需要补充', 'confirm_token': token})
    assert r.status_code == 200, r.text
    updated = service.get_report(uid, report['id'])
    assert not updated['confirmed']
    assert '调试中' in updated['draft']['body']
    assert updated['sources'] == report['sources']


def test_report_only_scheduler_does_not_activate_other_reminders(uid, monkeypatch):
    from app.agent.proactive.config import ProactiveConfig
    from app.agent.schedules import service as schedules, runner
    monkeypatch.setenv('PROACTIVE_ENABLED', '0')
    monkeypatch.setenv('WORKLOG_REPORTS_ENABLED', '1')
    cfg = ProactiveConfig.from_env()
    assert cfg.enabled and cfg.worklog_only
    schedules.mutate(uid, 'create', {'name': '原来的提醒', 'job_kind': 'one_shot_reminder',
        'prompt_text': '不应因启用日报而触发', 'trigger': {'type': 'once', 'run_at': '2035-01-01T15:00:00+08:00'}})
    assert runner.run_due(cfg, at=datetime(2035, 1, 1, 8, tzinfo=timezone.utc)) == []


def test_worklog_frontend_flow():
    import subprocess
    result = subprocess.run(['node', 'tests/unit/worklog_ui.mjs'], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_chat_report_tool_uses_real_source_and_confirmation(uid, monkeypatch):
    from app.worklog.chat import respond
    from app.gateway import llm_gateway
    service.record(uid, '少伴', '完成校验', category='done')
    monkeypatch.setattr(llm_gateway, 'chat_json', lambda *a, **k: {'args': {}})
    result = respond(uid, 'worklog.report', '帮我生成今天的日报')
    assert result['work_report']['awaiting_confirm'], result
    assert '完成校验' in result['work_report']['draft']['body']


def test_cancelled_clarification_does_not_force_old_recording_task(uid, monkeypatch):
    from app.worklog.chat import respond
    from app.gateway import llm_gateway
    monkeypatch.setattr(llm_gateway, 'chat_json', lambda *a, **k: {'unrelated': True})
    assert respond(uid, 'worklog.record', '取消，先聊别的', {'tool': 'worklog.record', 'original': '记一下工作'}) is None
    assert service.entries(uid) == []


def test_overdue_automatic_report_uses_occurrence_date_but_manual_uses_today(uid, monkeypatch):
    service.record(uid, '少伴', '周五的工作', work_date='2030-10-18')
    service.record(uid, '少伴', '周六的工作', work_date='2030-10-19')
    monkeypatch.setattr(service, 'now', lambda: datetime(2030, 10, 19, 2, tzinfo=timezone.utc))
    schedule = {'id': 999, 'user_id': uid, 'next_run_at': '2030-10-18T11:00:00+00:00'}
    content = service.produce(schedule)
    automatic = service.get_report(uid, content['payload']['work_report_id'])
    assert automatic['work_date'] == '2030-10-18'
    assert '周五的工作' in automatic['draft']['body']
    manual = service.produce({**schedule, '_manual': True})
    assert service.get_report(uid, manual['payload']['work_report_id'])['work_date'] == '2030-10-19'


def test_multiple_clarifications_preserve_project_and_original_source(uid, monkeypatch):
    from app.worklog.chat import respond
    from app.gateway import llm_gateway
    replies = iter([{'question': '哪个项目？'},
                    {'question': '记录什么进展？', 'args': {'project': '少伴'}},
                    {'args': {'category': 'done'}}])
    monkeypatch.setattr(llm_gateway, 'chat_json', lambda *a, **k: next(replies))
    a = respond(uid, 'worklog.record', '记一下工作')
    b = respond(uid, 'worklog.record', '少伴项目', a['_pending_worklog'])
    c = respond(uid, 'worklog.record', '完成提醒修复', b['_pending_worklog'])
    assert c['work_entry']['project'] == '少伴'
    assert '完成提醒修复' in c['work_entry']['content']
    assert '记一下工作' in c['work_entry']['original_content']
