# 待办、时间核对与能力状态

顶部「待办」支持新增、项目与状态筛选、延期、完成、重新打开、取消和操作历史；聊天也可提出这些请求。待办只管理事项，截止时间不会创建提醒。

日期采用北京时间。支持今天、明天、后天、周几、下周几、年月日、中文钟点和分钟/小时后。一次性提醒必须有具体钟点；待办可仅有日期或没有截止时间。含糊的上午/下午、已过时间、无效日期和夏令时切换需要澄清，不默默顺延。模型产生的一次性提醒日期会按用户原话重新核对。

完成待办后会询问是否加入工作记录。面板「已完成 → 加入工作记录 → 确认加入」才写入，以完成当天的北京时间归档。重复确认不重复写入；重新打开不删除历史工作记录，再次完成视为新一轮。待办与工作记录的关联在同一数据库事务中完成。

顶部「能力与状态」展示实际模型配置、调度器开关、渠道、功能边界和最近30条工具执行回执。待补充、待确认、已完成、未完成、结果待核实、暂不支持各有区别；结果待核实的写操作先查看面板，不能直接重试。配置已开启不代表某次操作成功。浏览器网络中断时同样需先刷新核对。

数据在现有数据库 profiles.db 的 todos、todo_events、execution_receipts 表；沿用会话身份、DAL所有权过滤和Postgres RLS元数据。修改采用版本校验，创建支持请求编号去重。工具 todo.create/list/update 与 assistant.status 均注册风险等级；完成后加入工作记录不暴露为模型可直接调用的工具。

接口：GET/POST /api/todos，PATCH /api/todos/{id}，GET /api/todos/{id}/history，POST /api/todos/{id}/worklog（严格 confirmed:true + version），GET /api/execution-status。所有接口只处理当前会话本人数据。

测试：tests/test_time_resolution.py、tests/test_todos.py、tests/test_execution_status.py、tests/unit/todos_ui.mjs。
