"""Factual receipts supplied by execution adapters, never inferred from prose."""
LABELS={'skipped':('未执行','请核对任务启用状态、执行次数与运行历史。'),'needs_input':('待补充','补充缺少的信息后继续。'),'awaiting_confirmation':('待确认','请核对确认卡；确认前尚未保存或定稿。'),'succeeded':('已完成','可在对应面板核对保存结果。'),'failed':('未完成','核对错误原因后再试。'),'unknown':('结果待核实','先到对应面板核对，不要重复操作。'),'cancelled':('已取消','本次未继续执行。'),'unsupported':('暂不支持','请查看「能力与状态」了解当前边界。')}
def receipt(state,summary=''):
    label,next_action=LABELS[state]
    return {'state':state,'label':label,'summary':summary,'next_action':next_action}

def capabilities_view():
    from app.agent.proactive.config import get_config
    from app.gateway import llm_gateway
    from app.channels.registry import list_adapters
    config=get_config()
    return {'server_time':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).astimezone(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).strftime('%Y年%m月%d日 %H:%M · 北京时间'),
      'scheduler':'关闭' if not config.enabled else ('仅晨报和日报' if config.morning_enabled and config.worklog_enabled else '仅晨间简报' if config.morning_enabled else '仅自动日报') if config.worklog_only else '已开启',
      'model':'已配置（请求仍可能失败）' if llm_gateway.has_llm(llm_gateway.route('tool_selection')) else '离线演示模式',
      'channels':['网页']+[a.name for a in list_adapters() if a.enabled()],
      'features':['晨间简报：固定城市当前天气、今日截止待办、此前逾期和昨日记录的今日计划；每天08:00需在晨报面板启用并确认。','待办：新增、修改、延期、完成、重新打开、取消；不会自动提醒。','工作记录与日报：只汇总已记录事实，完成待办需另行确认后加入。','定时任务：创建和修改需确认；只有调度器允许的任务会到点执行，本地服务需持续运行。','天气：支持指定城市当前天气，需联网；不支持未来预报或历史天气。','写作：生成草稿并核对确认，尚未自动发送给他人。','长期记忆：保存个人档案与工作记录；可查看和修改。','日期核对：使用北京时间，日期或上午下午不明确时追问，不自动顺延过期时间。']}


def save_receipt(uid,tid,operation,outcome):
    try:
        from app.data_access.execution_receipts import add
        add(uid,tid,operation,outcome)
    except Exception:
        __import__('logging').getLogger(__name__).warning('Execution receipt unavailable',exc_info=False)


def confirmation_receipt(confirmed,awaiting):
    if awaiting:
        return receipt('awaiting_confirmation','已重新生成草稿，仍需核对确认。')
    return receipt('succeeded' if confirmed else 'cancelled','已确认草稿，尚未自动外发。' if confirmed else '已拒绝这一版草稿。')
