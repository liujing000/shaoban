from app.agent.tool_registry import invoke_tool
from app.agent.execution import receipt
from app.agent.harness.guardrails import guard_text

def respond(uid,tool,message):
    out=invoke_tool(tool,{})
    if out.get('morning_brief'):
        text=out['morning_brief']['body'];state='succeeded'
    elif 'morning_history' in out:
        text='\n'.join(f"{r['title']} · 生成于 {r['created_at']}" for r in out['morning_history']) or '尚未生成晨报。可以在顶部「晨报」设置固定城市并生成。';state='succeeded'
    elif out.get('status')=='unknown' or ('ok' in out and out['ok'] is None):
        text='结果待核实，请先到顶部「晨报」查看历史，不要重复生成。';state='unknown'
    else:
        text='晨报未能生成，请到顶部「晨报」核对城市后重试。';state='failed'
    return {**out,'execution':receipt(state),'messages':[{'role':'assistant','content':guard_text(text,user_id=uid,inputs=(message,),where='morning_reply')}]}
