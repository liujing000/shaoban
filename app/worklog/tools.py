"""Worklog tools; identities are injected by the registry, never by the model."""
from app.agent.tool_registry import tool
from . import service


@tool('worklog.record', risk_level='self_write',
      description='保存本人按项目归档的工作记录。 Save a project work entry.',
      when_to_use='用户明确要求记录工作进展时使用。 Use for explicit work logging requests.',
      when_not_to_use='不从普通闲聊推断成果，不保存密码。 Do not infer achievements from casual chat.')
def record(user_id: str, project: str, content: str, category: str = 'progress', work_date: str = '') -> dict:
    return {'work_entry': service.record(user_id, project, content, category, work_date)}


@tool('worklog.list', risk_level='read',
      description='按日期和项目查询本人工作记录。 List owned work entries.',
      when_to_use='用户查看工作记录、项目进展或日报依据。 Use to inspect recorded work.',
      when_not_to_use='不修改记录或读取他人数据。 Never edits or reads another user’s data.')
def listing(user_id: str, day: str = '', project: str = '') -> dict:
    return {'entries': service.entries(user_id, day, project)}


@tool('worklog.update', risk_level='self_write',
      description='按编号和版本修改本人工作记录。 Edit a versioned work entry.',
      when_to_use='用户明确要修正一条已有工作记录。 Use to correct a specified entry.',
      when_not_to_use='目标不明确时追问，不猜测编号和版本。 Clarify ambiguous targets.')
def update(user_id: str, entry_id: int, version: int, patch: dict) -> dict:
    return {'work_entry': service.edit(user_id, entry_id, version, **patch)}


@tool('worklog.report', risk_level='self_write', timeout=60,
      description='根据工作记录生成待确认日报。 Create a source-backed daily report draft.',
      when_to_use='用户要求汇总今日或指定日期的工作日报。 Use for daily reports from saved entries.',
      when_not_to_use='不编造工作成果，不发送或直接定稿。 Never fabricates, sends or finalizes a report.')
def report(user_id: str, day: str = '', project: str = '') -> dict:
    return {'work_report': service.create_report(user_id, day, project)}
