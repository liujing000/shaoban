import { $, h, toast } from "./core.js?v=__APP_VERSION__";
import { api, friendlyError } from "./api.js?v=__APP_VERSION__";
import { currentUserId } from "./identity.js?v=__APP_VERSION__";
import { presentWorkReport } from "./flows.js?v=__APP_VERSION__";
import { scheduleConfirmCard } from "./schedules.js?v=__APP_VERSION__";

const CATEGORIES = { done: "今日完成", progress: "进行中", blocked: "问题与阻塞", plan: "明日计划" };
let panel, body, day = "", project = "", ticket = 0;
const today = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const button = (text, click, primary = false) => h("button", { type: "button", class: `btn btn-${primary ? "primary" : "ghost"} btn-sm`, text, onClick: click });
const field = (label, input) => h("label", {}, [h("span", { text: label }), input]);
const displayTime = value => new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

function errorMessage(err) {
  return err.status === 422 && err.message ? err.message : friendlyError(err).text;
}

export function initWorklog() {
  panel = $("worklogPanel"); body = $("worklogBody");
  $("btnWorklog").addEventListener("click", () => { day = today(); project = ""; panel.showModal(); $("btnWorklog").setAttribute("aria-expanded", "true"); load(); });
  $("btnWorklogClose").addEventListener("click", () => panel.close());
  panel.addEventListener("close", () => { ticket++; body.replaceChildren(); $("btnWorklog").setAttribute("aria-expanded", "false"); $("btnWorklog").focus(); });
  window.addEventListener("worklog-report", async e => {
    const owner = currentUserId();
    try {
      const res = await api.workReport(e.detail);
      if (currentUserId() !== owner) return;
      presentWorkReport(res.data);
    } catch (err) { if (currentUserId() === owner) toast(errorMessage(err)); }
  });
}

async function load() {
  const revision = ++ticket, owner = currentUserId();
  body.replaceChildren(h("p", { text: "正在读取工作记录…" }));
  try {
    const [entries, reports, schedules, health] = await Promise.all([
      api.workEntries(day, project), api.workReports(day), api.schedules(), api.health(),
    ]);
    if (revision !== ticket || owner !== currentUserId()) return;
    body.replaceChildren(h("p", { class: "drawer-tip", text: "随手记进展，按项目留存。日报只汇总已记录的事实，经你确认后复制使用。" }));
    const filter = h("form", { class: "schedule-form worklog-filter" });
    const date = h("input", { type: "date", required: true, value: day, "aria-label": "工作日期" });
    const filterProject = h("input", { value: project, placeholder: "全部项目", "aria-label": "筛选项目" });
    filter.append(field("日期 · 北京时间", date), field("项目筛选", filterProject), h("button", { type: "submit", class: "btn btn-ghost btn-sm", text: "查询" }));
    filter.addEventListener("submit", e => { e.preventDefault(); day = date.value; project = filterProject.value.trim(); load(); });
    body.append(filter);
    const active = schedules.data.schedules.find(s => s.job_kind === "daily_report" && s.status !== "completed");
    const scheduling = h("section", { class: "worklog-scheduling" }, [h("h3", { text: "自动日报" })]);
    const enabled = !!(health.proactive && health.proactive.enabled);
    scheduling.append(h("p", { class: "dw-note", text: active
      ? `${active.enabled ? "已启用" : "已暂停"} · ${active.trigger.type === "cron" && active.trigger.expr === "0 19 * * 1-5" ? "周一至周五 19:00 · 北京时间" : "已自定义时间，可在「定时」查看"}${active.next_run_at ? ` · 下次 ${displayTime(active.next_run_at)}` : ""}`
      : "尚未启用 · 预设周一至周五 19:00 · 北京时间" }));
    scheduling.append(h("p", { class: "dw-note", text: enabled ? "调度器已开启，本地服务需持续运行；结果保存在站内，确认前不会定稿或外发。" : "调度器当前关闭，任务到点不会执行；仍可手动生成日报。" }));
    if (!active) scheduling.append(button("启用工作日 19:00 日报", async e => {
      const btn = e.currentTarget; btn.disabled = true;
      try {
        const res = await api.proposeWorkSchedule();
        if (owner !== currentUserId() || revision !== ticket) return;
        if (res.data.existing) { load(); return; }
        const entry = { data: { proposal: res.data.proposal } };
        scheduling.append(scheduleConfirmCard(entry, { save() { load(); } }));
      } catch (err) { if (owner === currentUserId() && revision === ticket) scheduling.append(h("p", { role: "alert", text: errorMessage(err) })); }
      finally { btn.disabled = false; }
    }));
    body.append(scheduling, h("h3", { class: "worklog-heading", text: "记录一条进展" }));
    body.append(entryForm(null, owner));
    body.append(h("h3", { class: "worklog-heading", text: `${day} · 工作记录` }));
    if (!entries.data.length) body.append(h("p", { class: "dw-empty", text: "这一天还没有记录。也可以在聊天里说「记一下少伴项目：今天完成了……」。" }));
    for (const row of entries.data) {
      const item = h("article", { class: "worklog-entry" }, [
        h("div", { class: "schedule-row-head" }, [h("strong", { text: row.project }), h("span", { class: "badge", text: CATEGORIES[row.category] })]),
        h("p", { class: "worklog-content", text: row.content }),
        h("p", { class: "dw-note", text: `来源 #${row.id} · 版本 ${row.version}` }),
      ]);
      item.append(button("修改记录", () => item.replaceChildren(entryForm(row, owner))));
      body.append(item);
    }
    const status = h("p", { role: "status" });
    body.append(h("div", { class: "card-actions" }, [button("生成这一天的日报", async e => {
      const btn = e.currentTarget; btn.disabled = true; status.textContent = "正在整理已记录的工作…";
      try {
        const res = await api.createWorkReport(day, project);
        if (owner !== currentUserId() || revision !== ticket) return;
        if (res.data.empty) { status.textContent = res.data.message; return; }
        panel.close(); presentWorkReport(res.data);
      } catch (err) { if (owner === currentUserId() && revision === ticket) status.textContent = errorMessage(err); }
      finally { btn.disabled = false; }
    }, true)]), status);
    body.append(h("h3", { class: "worklog-heading", text: "日报草稿与定稿" }));
    if (!reports.data.length) body.append(h("p", { class: "dw-empty", text: "尚未生成日报。新增或修改记录后，可重新生成一版；旧版本保留。" }));
    for (const report of reports.data) body.append(h("article", { class: "worklog-entry" }, [
      h("strong", { text: report.draft.title }),
      h("p", { class: "dw-note", text: `${report.confirmed ? "已定稿" : report.awaiting_confirm ? "待确认" : "未定稿"} · ${report.sources.length} 条来源 · ${displayTime(report.created_at)}` }),
      button(report.confirmed ? "查看定稿并复制" : "核对并确认", () => { panel.close(); presentWorkReport(report); }),
    ]));
  } catch (err) {
    if (owner === currentUserId() && revision === ticket) body.replaceChildren(h("p", { role: "alert", text: errorMessage(err) }), button("重试", load));
  }
}

function entryForm(row, owner) {
  const form = h("form", { class: "schedule-form" });
  const entryProject = h("input", { required: true, maxlength: 120, value: row ? row.project : project, placeholder: "例如：少伴项目" });
  const category = h("select", {}, Object.entries(CATEGORIES).map(([value, text]) => h("option", { value, text })));
  category.value = row ? row.category : "progress";
  const content = h("textarea", { required: true, maxlength: 1200, rows: 3, value: row ? row.content : "", placeholder: "写下实际进展，不必组织成完整日报。不同类别可分开记录。" });
  const entryDay = h("input", { type: "date", required: true, value: row ? row.work_date : day });
  const status = h("p", { role: "status" });
  const submit = h("button", { type: "submit", class: "btn btn-primary btn-sm", text: row ? "保存修改" : "保存工作记录" });
  form.append(field("项目", entryProject), field("分类", category), field("工作日期 · 北京时间", entryDay), field("工作内容", content), submit, status);
  if (row) form.append(button("取消修改", load));
  form.addEventListener("submit", async e => {
    e.preventDefault(); if (submit.disabled) return; submit.disabled = true;
    const revision = ticket;
    try {
      await api.saveWorkEntry({ project: entryProject.value.trim(), content: content.value.trim(), category: category.value,
        work_date: entryDay.value, ...(row ? { version: row.version } : {}) }, row ? row.id : null);
      if (owner === currentUserId() && revision === ticket) { toast(row ? "工作记录已更新" : "已记下这条工作进展"); load(); }
    } catch (err) { if (owner === currentUserId() && revision === ticket) status.textContent = errorMessage(err); }
    finally { submit.disabled = false; }
  });
  return form;
}
