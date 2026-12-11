from app.agent.tool_registry import tool
from . import service

@tool('morning.brief',risk_level='self_write',timeout=60,
      description='按固定城市与本人记录生成晨间简报快照。 Generate an owned morning briefing snapshot.',
      when_to_use='用户要求今日晨报或汇总天气待办与计划。 Use for an explicit personal morning brief.',
      when_not_to_use='不提供未来天气预报，不编造计划或发送给他人。 Never invent plans, forecast or send externally.')
def brief(user_id:str)->dict:
    return {'morning_brief':service.generate(user_id)}

@tool('morning.list',risk_level='read',
      description='查询本人最近保存的晨间简报。 List saved personal morning briefing history.',
      when_to_use='用户查看以前晨报或最近简报记录。 Use to inspect previously generated briefings.',
      when_not_to_use='不生成新简报，不读取其他用户资料。 Never generates new content or reads other users.')
def listing(user_id:str)->dict:
    return {'morning_history':service.history(user_id)}
