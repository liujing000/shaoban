from datetime import datetime, timezone

import pytest

from app.time_resolution import resolve_time

AT = datetime(2026, 12, 10, 2, tzinfo=timezone.utc)  # Thursday 10:00 Beijing


@pytest.mark.parametrize('text,expected', [
    ('明天下午三点提醒我交报告', '2026-12-11T15:00:00+08:00'),
    ('今天下午三点', '2026-12-10T15:00:00+08:00'),
    ('下周五晚上七点', '2026-12-18T19:00:00+08:00'),
    ('周五上午九点半', '2026-12-11T09:30:00+08:00'),
    ('后天早上8:15', '2026-12-12T08:15:00+08:00'),
    ('十分钟后', '2026-12-10T10:10:00+08:00'),
    ('半小时后', '2026-12-10T10:30:00+08:00'),
    ('2026-12-12 16:20', '2026-12-12T16:20:00+08:00'),
    ('12月12日下午3点', '2026-12-12T15:00:00+08:00'),
])
def test_specific_times(text, expected):
    result = resolve_time(text, at=AT)
    assert result['status'] == 'ok', result
    assert result['value'] == expected
    assert '2026' in result['display']


@pytest.mark.parametrize('text', ['明天三点', '今天上午九点', '下午', '下班前', '月底', '2026-02-30 18:00'])
def test_ambiguous_or_past_times_are_not_silently_changed(text):
    result = resolve_time(text, at=AT)
    assert result['status'] in ('needs_clarification', 'invalid')
    assert not result.get('value')


def test_date_only_preserves_precision():
    result = resolve_time('明天', at=AT, require_clock=False)
    assert result['status'] == 'date_only' and result['date'] == '2026-12-11'
    assert not result.get('value')
    assert resolve_time('明天', at=AT)['status'] == 'needs_clarification'


def test_relative_date_crosses_year_and_uses_beijing_day():
    at = datetime(2026, 12, 31, 16, 10, tzinfo=timezone.utc)
    assert resolve_time('明天下午三点', at=at)['value'] == '2027-01-02T15:00:00+08:00'


def test_expired_implicit_today_does_not_roll_to_tomorrow():
    at = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    result = resolve_time('下午三点提醒我', at=at)
    assert result['status'] == 'needs_clarification'
    assert '已过' in result['question']


def test_multiple_dates_need_clarification():
    assert resolve_time('明天或后天下午三点', at=AT)['status'] == 'needs_clarification'


def test_dst_fold_is_not_guessed():
    at = datetime(2026, 10, 30, 10, tzinfo=timezone.utc)
    assert resolve_time('2026-11-01 01:30', at=at, tz='America/New_York')['status'] == 'needs_clarification'


def test_schedule_reviews_model_date(uid,monkeypatch):
    from app.agent.schedules import chat, service
    monkeypatch.setattr(service,'now',lambda:AT)
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'schedule':{'name':'交报告','job_kind':'one_shot_reminder','tz':'Asia/Shanghai','prompt_text':'交报告','trigger':{'type':'once','run_at':'2028-01-01T15:00:00+08:00'}}}})
    seen=[]
    monkeypatch.setattr(chat,'invoke_tool',lambda n,args:seen.append(args) or {'proposal':{'id':1}})
    result=chat.respond(uid,'schedule.create','明天下午三点提醒我交报告')
    assert seen[0]['schedule']['trigger']['run_at']=='2026-12-11T15:00:00+08:00'
    assert '2026年12月11日' in result['messages'][0]['content']


def test_schedule_latest_clarification_overrides_old_clock(uid,monkeypatch):
    from app.agent.schedules import chat,service
    monkeypatch.setattr(service,'now',lambda:AT)
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'schedule':{'name':'报告','job_kind':'one_shot_reminder','prompt_text':'报告','trigger':{'type':'once','run_at':'2026-12-11T09:00:00+08:00'}}}})
    seen=[]
    monkeypatch.setattr(chat,'invoke_tool',lambda n,args:seen.append(args) or {'proposal':{'id':1}})
    chat.respond(uid,'schedule.create','改成上午九点',pending={'turns':[{'role':'user','content':'明天下午三点交报告'}]})
    assert seen[0]['schedule']['trigger']['run_at']=='2026-12-11T09:00:00+08:00'


@pytest.mark.parametrize('text',['明天17:00和后天18:00','今天上午15:00','下午00:30'])
def test_conflicting_dates_and_periods_are_clarified(text):
    assert resolve_time(text,at=AT)['status'] in ('needs_clarification','invalid')


def test_latest_answer_resolves_previous_multiple_options():
    from app.time_resolution import merge_time_evidence
    text=merge_time_evidence(['明天三点或后天四点','后天下午四点'])
    assert resolve_time(text,at=AT)['value']=='2026-12-12T16:00:00+08:00'


def test_explicit_year_and_offset():
    assert resolve_time('明年1月2日下午三点',at=AT)['value']=='2027-01-02T15:00:00+08:00'
    assert resolve_time('2026-12-11T15:00:00+00:00',at=AT)['value']=='2026-12-11T23:00:00+08:00'


def test_old_relative_day_keeps_original_anchor():
    from app.time_resolution import merge_time_evidence
    text=merge_time_evidence([{'content':'明天三点','at':'2026-12-10T15:59:00+00:00'},{'content':'下午','at':'2026-12-10T16:01:00+00:00'}])
    assert resolve_time(text,at=datetime(2026,12,10,16,1,tzinfo=timezone.utc))['value']=='2026-12-11T15:00:00+08:00'


def test_schedule_update_uses_existing_timezone(uid,monkeypatch):
    from app.agent.schedules import chat,service
    monkeypatch.setattr(service,'now',lambda:AT)
    monkeypatch.setattr(service,'list_schedules',lambda uid:[{'id':1,'tz':'America/Los_Angeles'}])
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'schedule_id':1,'patch':{'trigger':{'type':'once','run_at':'bad'}}}})
    seen=[]
    monkeypatch.setattr(chat,'invoke_tool',lambda n,args:seen.append(args) or {'proposal':{'id':1}})
    chat.respond(uid,'schedule.update','改成明天上午九点')
    assert seen[0]['patch']['trigger']['run_at']=='2026-12-10T09:00:00-08:00'


def test_evidence_preserves_explicit_offset():
    from app.time_resolution import merge_time_evidence
    result=resolve_time(merge_time_evidence(['2026-12-11T15:00:00+00:00']),at=AT)
    assert result['value']=='2026-12-11T23:00:00+08:00'


SCREENSHOT_REQUEST='给我记一条明天的待办事项，明天早晨9点去上班。'

@pytest.mark.parametrize('text',[
    SCREENSHOT_REQUEST,
    '明天早晨9点去上班',
    '明天清晨九点去上班',
    '明天早间九点去上班',
    '明天早上9点去上班，9点到公司',
    '明天或明天早晨9点去上班',
    '明天（12月11日）早晨9点去上班',
])
def test_repeated_equivalent_times_and_morning_synonyms(text):
    result=resolve_time(text,at=AT)
    assert result['status']=='ok',result
    assert result['value']=='2026-12-11T09:00:00+08:00'


def test_duplicate_tomorrow_in_followup_keeps_original_clock():
    from app.time_resolution import merge_time_evidence
    turns=[{'content':SCREENSHOT_REQUEST,'at':AT.isoformat()},
           {'content':'明天嘛，明天的待办，你自己不知道日期吗？','at':AT.isoformat()}]
    result=resolve_time(merge_time_evidence(turns),at=AT)
    assert result.get('value')=='2026-12-11T09:00:00+08:00',result


@pytest.mark.parametrize('text',['明天早晨9点或后天早晨9点','明天上午9点或下午9点','明天早晨9点、10点去上班'])
def test_distinct_dates_or_clocks_still_require_clarification(text):
    assert resolve_time(text,at=AT)['status']=='needs_clarification'


@pytest.mark.parametrize('text',[
    '明天下午9点或09:00',
    '2026-12-11T09:00:00+08:00 或 2026-12-11T09:00:00+00:00',
    '2026-12-11T09:00:00+08:00 或 2026-12-11T09:00:59+08:00',
    '明天或后天早上11点',
])
def test_distinct_instants_remain_ambiguous_through_evidence_merge(text):
    from app.time_resolution import merge_time_evidence
    assert resolve_time(text,at=AT)['status']=='needs_clarification'
    assert resolve_time(merge_time_evidence([text]),at=AT)['status']=='needs_clarification'


def test_explicit_colon_evidence_is_retained_when_spoken_clock_repeats():
    from app.time_resolution import merge_time_evidence
    assert resolve_time(merge_time_evidence(['明天9点（09:00）']),at=AT)['value']=='2026-12-11T09:00:00+08:00'


def test_same_offset_instant_preserves_seconds_through_merge():
    from app.time_resolution import merge_time_evidence
    text='2026-12-11T09:00:59+08:00 或 2026-12-11T01:00:59+00:00'
    assert resolve_time(text,at=AT)['value']=='2026-12-11T09:00:59+08:00'
    assert resolve_time(merge_time_evidence([text]),at=AT)['value']=='2026-12-11T09:00:59+08:00'
