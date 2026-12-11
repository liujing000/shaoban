import { $, h } from "./core.js?v=__APP_VERSION__";
import { api, friendlyError } from "./api.js?v=__APP_VERSION__";
import { currentUserId } from "./identity.js?v=__APP_VERSION__";
let panel,body,ticket=0,view="open",project="";
const labels={open:"待完成",done:"已完成",cancelled:"已取消"};
const button=(text,click)=>h("button",{type:"button",class:"btn btn-ghost btn-sm",text,onClick:click});
const field=(text,input)=>h("label",{},[h("span",{text}),input]);
const error=err=>err.status===422?err.message:err.status>=500||err.kind==="parse"||err.kind==="network"||err.kind==="timeout"?"结果待核实：请先刷新列表核对，不要重复提交。":friendlyError(err).text;
export function initTodos(){
 panel=$("todosPanel");body=$("todosBody");
 $("btnTodos").addEventListener("click",()=>{view="open";panel.showModal();$("btnTodos").setAttribute("aria-expanded","true");load();});
 $("btnTodosClose").addEventListener("click",()=>panel.close());
 panel.addEventListener("close",()=>{ticket++;body.replaceChildren();$("btnTodos").setAttribute("aria-expanded","false");$("btnTodos").focus();});
 window.addEventListener("identity-changed",()=>{panel.close();});
}
async function load(){
 const revision=++ticket,owner=currentUserId();
 const valid=()=>revision===ticket&&owner===currentUserId();
 body.replaceChildren(h("p",{text:"正在读取待办…"}));
 try{
  const res=await api.todos(view,project);if(!valid())return;
  body.replaceChildren(h("p",{class:"drawer-tip",text:"先记下要做的事，完成后再确认是否加入工作记录。截止时间不会自动触发提醒，需要提醒请另建定时任务。"}));
  const filters=h("form",{class:"schedule-form worklog-filter"});
  const select=h("select",{},Object.entries({...labels,all:"全部",today:"今天截止",overdue:"已逾期"}).map(([value,text])=>h("option",{value,text})));select.value=view;
  const proj=h("input",{value:project,placeholder:"全部项目","aria-label":"筛选项目"});
  filters.append(field("状态",select),field("项目",proj),h("button",{type:"submit",class:"btn btn-ghost btn-sm",text:"查询"}));
  filters.addEventListener("submit",e=>{e.preventDefault();view=select.value;project=proj.value.trim();load();});body.append(filters);
  body.append(h("h3",{text:"新增待办"}),form(null,valid));
  if(!res.data.length)body.append(h("p",{class:"dw-empty",text:"这里还没有待办。也可以在聊天里说：帮我记个待办，明天下午三点前整理资料。"}));
  for(const row of res.data){
   const item=h("article",{class:"worklog-entry"},[h("strong",{text:`#${row.id} · ${row.title}`}),h("p",{text:`${labels[row.status]}${row.overdue?" · 已逾期":""} · ${row.project||"个人事项"}`}),h("p",{class:"dw-note",text:row.deadline_display})]);
   const actions=h("div",{class:"card-actions"});
   async function mutate(btn,patch){btn.disabled=true;try{await api.editTodo(row.id,{version:row.version,...patch});if(valid())load();}catch(err){if(valid())item.append(h("p",{role:"alert",text:error(err)}));}finally{btn.disabled=false;}}
   if(row.status==="open")actions.append(button("完成",e=>mutate(e.currentTarget,{status:"done"})),button("修改 / 延期",()=>item.replaceChildren(form(row,valid))),button("取消待办",e=>mutate(e.currentTarget,{status:"cancelled"})));
   else actions.append(button("重新打开",e=>mutate(e.currentTarget,{status:"open"})));
   if(row.offer_worklog){
    item.append(h("p",{text:"已完成。是否加入完成当天的工作记录？确认前不会加入。"}));
    actions.append(button("加入工作记录",()=>{
     const decision=h("div",{class:"worklog-scheduling"},[h("p",{text:`确认将「${row.title}」作为已完成事项，加入「${row.project||"个人事项"}」的工作记录？`})]);
     decision.append(button("确认加入",async e=>{const btn=e.currentTarget;btn.disabled=true;try{await api.linkTodoWorklog(row.id,row.version);if(valid())load();}catch(err){if(valid())decision.append(h("p",{role:"alert",text:error(err)}));}finally{btn.disabled=false;}}),button("暂不加入",()=>decision.remove()));item.append(decision);
    }));
   }else if(row.work_entry_id)item.append(h("p",{class:"dw-note",text:`已加入工作记录 #${row.work_entry_id}`}));
   actions.append(button("操作历史",async e=>{const btn=e.currentTarget;btn.disabled=true;try{const history=await api.todoHistory(row.id);if(valid())item.append(h("p",{class:"dw-note",text:history.data.map(r=>`${new Date(r.at).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"})} · 版本 ${r.version}`).join("；")}));}catch(err){if(valid())item.append(h("p",{role:"alert",text:error(err)}));}finally{btn.disabled=false;}}));
   item.append(actions);body.append(item);
  }
 }catch(err){if(valid())body.replaceChildren(h("p",{role:"alert",text:error(err)}),button("刷新核对",load));}
}
function form(row,valid){
 const el=h("form",{class:"schedule-form"}),requestId=crypto.randomUUID();
 const title=h("input",{required:true,maxlength:256,value:row?.title||"",placeholder:"要做什么？"});
 const proj=h("input",{maxlength:120,value:row?.project||project,placeholder:"可留空"});
 const due=h("input",{maxlength:200,value:row?.due_at?row.due_at.slice(0,16).replace("T"," "):row?.due_date||"",placeholder:"可留空，或填明天下午三点 / 2026-12-18"});
 const status=h("p",{role:"status"}),submit=h("button",{type:"submit",class:"btn btn-primary btn-sm",text:row?"保存修改":"保存待办"});
 el.append(field("待办内容",title),field("项目",proj),field("截止 · 北京时间",due),h("p",{class:"dw-note",text:"只填日期不会补成某个钟点；不填表示无截止时间。"}),submit,status);
 if(row)el.append(button("取消修改",load));
 el.addEventListener("submit",async e=>{e.preventDefault();if(submit.disabled)return;submit.disabled=true;try{
  const data={title:title.value.trim(),project:proj.value.trim(),due_text:due.value.trim()};
  if(row){if(data.due_text===(row.due_at?row.due_at.slice(0,16).replace("T"," "):row.due_date))delete data.due_text;await api.editTodo(row.id,{version:row.version,...data});}
  else await api.createTodo({...data,request_id:requestId});
  if(valid())load();
 }catch(err){if(valid())status.textContent=error(err);}finally{submit.disabled=false;}});return el;
}
