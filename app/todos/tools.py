from functools import wraps
from app.agent.tool_registry import tool, ToolError
from app.data_access import NotFound
from . import service

def validation(fn):
    @wraps(fn)
    def run(*a,**kw):
        try: return fn(*a,**kw)
        except (ValueError,NotFound) as exc: raise ToolError('todo_validation',str(exc) or '找不到这条待办') from exc
    return run

@tool('todo.create',risk_level='self_write',description='创建本人的待办事项。 Create a versioned personal task.',when_to_use='用户明确要求记待办或新增要做的事。 Use for explicit task creation.',when_not_to_use='不是定时提醒，不从闲聊推断任务。 Do not create reminders or infer tasks.')
@validation
def create(user_id:str,title:str,project:str='',due_text:str='',request_id:str='')->dict:
    return {'todo':service.create(user_id,title,project,due_text,request_id)}

@tool('todo.list',risk_level='read',description='查询本人待办与逾期事项。 List owned personal tasks and deadlines.',when_to_use='用户询问待办、今日安排或逾期事项。 Use to inspect task progress.',when_not_to_use='不查询他人任务，不创建任务。 Never reads other users or creates tasks.')
@validation
def listing(user_id:str,view:str='open',project:str='')->dict:
    return {'todos':service.listing(user_id,view,project)}

@tool('todo.update',risk_level='self_write',description='修改、延期、完成、取消或重新打开指定待办。 Update a versioned personal task.',when_to_use='用户明确要求修改已有待办或标记完成。 Use for an explicit task transition.',when_not_to_use='目标不唯一时追问，完成不自动记工作。 Clarify targets; never automatically logs work.')
@validation
def update(user_id:str,todo_id:int,version:int,patch:dict)->dict:
    return {'todo':service.change(user_id,todo_id,version,**patch)}

@tool('assistant.status',risk_level='read',description='查询少伴当前能力边界、模型与定时执行开关。 Inspect actual capabilities and runtime switches.',when_to_use='用户问能做什么、执行限制或服务状态时。 Use for capability and execution availability questions.',when_not_to_use='不据此声称某项写操作已经成功。 Never infers successful mutations from configuration.')
def status(user_id:str)->dict:
    from app.agent.execution import capabilities_view
    return {'capabilities':capabilities_view()}
