"""Validated work records and trusted source snapshots for the draft workflow."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import threading
import uuid

from app.data_access import NotFound
from app.data_access import worklog as store
from app.privacy import redact_sensitive
from app.agent.harness.leak import memory_safe

ZONE = 'Asia/Shanghai'
CATEGORIES = {'done': '今日完成', 'progress': '进行中', 'blocked': '问题与阻塞', 'plan': '明日计划'}
LOCK = threading.RLock()


def now():
    return datetime.now(timezone.utc)


def day_value(day=''):
    if not day:
        return now().astimezone(ZoneInfo(ZONE)).date().isoformat()
    try:
        parsed = date.fromisoformat(day)
        if parsed.isoformat() != day:
            raise ValueError()
        return day
    except (ValueError, TypeError):
        raise ValueError('工作日期须为 YYYY-MM-DD') from None


def clean(uid, value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f'{label}须为 1 至 {maximum} 个字')
    text, kinds = redact_sensitive(value.strip())
    safe = memory_safe(text, uid)
    if kinds or safe != text:
        raise ValueError('工作记录包含敏感信息，请移除后再保存；密码请使用安全输入区')
    return safe


def record(uid, project, content, category='progress', work_date=''):
    if category not in CATEGORIES:
        raise ValueError('请选择已完成、进行中、阻塞或明日计划')
    return store.add(uid, {'project': clean(uid, project, '项目名称', 120),
                          'content': clean(uid, content, '工作内容', 1200),
                          'category': category, 'work_date': day_value(work_date)})


def entries(uid, day='', project=''):
    return store.listing(uid, day_value(day), project)


def edit(uid, entry_id, version, **patch):
    if not patch or set(patch) - {'project', 'content', 'category', 'work_date'}:
        raise ValueError('没有可修改的工作字段')
    if type(version) is not int or version < 1:
        raise ValueError('请提供记录版本')
    if 'category' in patch and patch['category'] not in CATEGORIES:
        raise ValueError('工作类别无效')
    for key, label, size in (('project', '项目名称', 120), ('content', '工作内容', 1200)):
        if key in patch:
            patch[key] = clean(uid, patch[key], label, size)
    if 'work_date' in patch:
        patch['work_date'] = day_value(patch['work_date'])
    return store.edit(uid, entry_id, version, patch)


def render_snapshot(snapshot, feedback=None):
    """Facts-only rendering; original entries and versions remain auditable."""
    rows = snapshot['entries']
    lines = [f"工作日报 · {snapshot['day']}"]
    for project in dict.fromkeys(e['project'] for e in rows):
        lines.extend(['', f'【{project}】'])
        for category, label in CATEGORIES.items():
            matching = [e for e in rows if e['project'] == project and e['category'] == category]
            if matching:
                lines.append(label)
                lines.extend(f"- {e['content']} （来源 #{e['id']}，v{e['version']}）" for e in matching)
    if not any(e['category'] == 'plan' for e in rows):
        lines.extend(['', '明日计划：未记录，待补充。'])
    if feedback:
        lines.extend(['', '待调整意见：' + '；'.join(feedback[-3:]), '请编辑草稿完成调整；未据此新增工作事实。'])
    body = '\n'.join(lines)
    if len(body) > 6000:
        raise ValueError('当天记录过多，请按项目分别生成日报，避免遗漏内容')
    return {'kind': 'article', 'title': f"{snapshot['day']} 工作日报", 'body': body}


def get_report(uid, report_id):
    from app.graph import get_thread_snapshot
    from app import confirm_store
    row = store.report_index(uid, report_id=report_id)
    if not row:
        raise NotFound()
    snap = get_thread_snapshot(row['thread_id'])
    if not snap['exists'] or snap['user_id'] != uid:
        raise NotFound()
    state = snap['values']
    confirmed = bool(state.get('confirmed'))
    # Later user decisions can override an already completed checkpoint.
    decision = confirm_store.get_decision(row['thread_id'])
    draft = dict(state.get('draft') or {})
    if decision:
        confirmed = bool(decision.get('confirmed'))
        if confirmed and not snap['next']:
            from app.agent.harness.guardrails import guard_text
            for key, maximum in (('title', 200), ('body', 6000)):
                value = (decision.get('edits') or {}).get(key)
                if isinstance(value, str) and value.strip():
                    draft[key] = guard_text(value[:maximum], user_id=uid, where='work_report_final')
    return {**row, 'draft': draft, 'confirmed': confirmed,
            'awaiting_confirm': bool(snap['next']), 'error': state.get('error'), 'empty': False}


def create_report(uid, day='', project='', period_key=''):
    from app.graph import run_action, new_thread_id
    day = day_value(day)
    with LOCK:
        if period_key:
            previous = store.report_index(uid, period_key=period_key)
            if previous:
                return get_report(uid, previous['id'])
        sources = entries(uid, day, project)
        if not sources:
            return {'empty': True, 'message': '这一天还没有工作记录，先记下进展再生成日报。'}
        snapshot = {'day': day, 'entries': sources}
        render_snapshot(snapshot)  # Refuse overlarge sources before creating a thread.
        tid = new_thread_id()
        out = run_action({'user_id': uid, 'action': 'draft', 'channel': 'web',
                          'message': f'根据工作记录生成 {day} 日报',
                          'draft_request': f'根据工作记录生成 {day} 日报', 'work_report': snapshot}, thread_id=tid)
        if out['state'].get('error') or not out.get('awaiting_confirm'):
            raise ValueError('日报草稿生成失败，请稍后重试')
        row = store.save_report(uid, day, project, tid, sources, period_key or uuid.uuid4().hex)
        return get_report(uid, row['id'])


def reports(uid, day=''):
    return [get_report(uid, r['id']) for r in store.reports(uid, day_value(day))]


def propose_schedule(uid):
    from app.agent.schedules import service
    existing = [s for s in service.list_schedules(uid) if s['job_kind'] == 'daily_report' and s['status'] != 'completed']
    if existing:
        return {'existing': existing[0]}
    return service.propose(uid, 'create', {'name': '工作日报', 'job_kind': 'daily_report',
        'trigger': {'type': 'cron', 'expr': '0 19 * * 1-5'}, 'tz': ZONE,
        'prompt_text': '按项目汇总当天工作记录，生成待确认日报', 'delivery': 'in_app'})


def produce(schedule):
    if schedule.get('_manual') or not schedule.get('next_run_at'):
        day = day_value()
    else:
        occurrence = datetime.fromisoformat(schedule['next_run_at'])
        if occurrence.tzinfo is None:
            occurrence = occurrence.replace(tzinfo=timezone.utc)
        day = occurrence.astimezone(ZoneInfo(ZONE)).date().isoformat()
    report = create_report(schedule['user_id'], day, period_key=f"daily:{schedule['id']}:{day}")
    if report['empty']:
        return {'title': f'{day} 暂无工作记录', 'body': report['message']}
    return {'title': '工作日报已生成，待你确认', 'body': '请到顶部「工作」查看日报，核对、编辑并确认后复制使用。',
            'payload': {'work_report_id': report['id']}, 'detail': {'work_report_id': report['id']}}
