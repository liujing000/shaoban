from app.agent.execution import receipt, capabilities_view

def test_receipt_never_calls_unknown_success():
    assert receipt('unknown')['label']=='结果待核实'
    assert '重复' in receipt('unknown')['next_action']
    assert receipt('awaiting_confirmation')['label']=='待确认'

def test_capabilities_reflect_report_only(monkeypatch):
    monkeypatch.setenv('WORKLOG_REPORTS_ENABLED','1'); monkeypatch.setenv('PROACTIVE_ENABLED','0')
    result=capabilities_view()
    assert result['scheduler']=='仅自动日报'
    assert any('不会自动提醒' in s for s in result['features'])


def test_schedule_skip_is_not_success(uid,monkeypatch):
    from app.agent.schedules import chat
    monkeypatch.setattr(chat.llm_gateway,'chat_json',lambda *a,**k:{'args':{'schedule_id':1}})
    monkeypatch.setattr(chat,'invoke_tool',lambda *a,**k:{'ok':True,'skipped':True,'reason':'inactive'})
    assert chat.respond(uid,'schedule.run_now','运行任务')['execution']['state']=='skipped'


def test_todo_reads_do_not_fill_action_history(uid,client,auth):
    from app.data_access.execution_receipts import recent
    headers=auth(uid)
    client.post('/api/todos',headers=headers,json={'title':'折纸'})
    for i in range(3): client.get('/api/todos',headers=headers)
    assert len(recent(uid))==1


def test_redrafted_confirmation_stays_pending():
    from app.agent.execution import confirmation_receipt
    assert confirmation_receipt(False,True)['state']=='awaiting_confirmation'
    assert confirmation_receipt(False,False)['state']=='cancelled'
    assert confirmation_receipt(True,False)['state']=='succeeded'
