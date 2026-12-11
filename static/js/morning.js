import { $,h } from "./core.js?v=__APP_VERSION__";
import { api,friendlyError } from "./api.js?v=__APP_VERSION__";
import { currentUserId } from "./identity.js?v=__APP_VERSION__";
import { scheduleConfirmCard } from "./schedules.js?v=__APP_VERSION__";
let panel,body,ticket=0;
const button=(text,onClick)=>h("button",{type:"button",class:"btn btn-ghost btn-sm",text,onClick});
const field=(text,input)=>h("label",{},[h("span",{text}),input]);
const error=e=>e.status===422?e.message:e.status>=500||["timeout","network","parse"].includes(e.kind)?"结果待核实，请刷新晨报历史核对后再操作。":friendlyError(e).text;
const date=v=>new Date(v).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"});
export function initMorning(){
 panel=$("morningPanel");body=$("morningBody");
 $("btnMorning").addEventListener("click",()=>{panel.showModal();$("btnMorning").setAttribute("aria-expanded","true");load();});
 $("btnMorningClose").addEventListener("click",()=>panel.close());
 panel.addEventListener("close",()=>{ticket++;body.replaceChildren();$("btnMorning").setAttribute("aria-expanded","false");$("btnMorning").focus();});
 window.addEventListener("morning-brief",e=>{if(!panel.open)panel.showModal();$("btnMorning").setAttribute("aria-expanded","true");showBrief(e.detail);});
}
async function load(){
 const revision=++ticket,owner=currentUserId(),valid=()=>revision===ticket&&owner===currentUserId();
 body.replaceChildren(h("p",{text:"正在读取晨报设置…"}));
 try{
  const [settings,history,schedules,caps]=await Promise.all([api.morningSettings(),api.morningHistory(),api.schedules(),api.capabilities()]);if(!valid())return;
  const config=settings.data;
  body.replaceChildren(h("p",{class:"drawer-tip",text:"每天早上，把当前天气、今天截止的待办、此前逾期事项和昨日记录的今日计划放在一起。天气只提供当前状况；所有内容保留生成时的快照。"}));
  const form=h("form",{class:"schedule-form"});
  const city=h("input",{value:config.city,required:true,maxlength:100,placeholder:"例如：太原市"});
  const region=h("input",{value:config.region,maxlength:100,placeholder:"例如：山西省，同名城市请补充地区"});
  const status=h("p",{role:"status"});
  const submit=h("button",{type:"submit",class:"btn btn-primary btn-sm",text:"保存固定城市"});
  form.append(field("固定城市",city),field("省份 / 地区",region),h("p",{class:"dw-note",text:"由你指定城市，不读取IP或设备定位。保存城市不会自动启用晨报定时任务。"}),submit,status);body.append(form);
  async function save(locationId=0){
   if(submit.disabled)return;submit.disabled=true;city.disabled=true;region.disabled=true;
   const query={city:city.value.trim(),region:region.value.trim()};
   try{
    const result=await api.saveMorningSettings({city:query.city,region:query.region,country_code:"",location_id:locationId,version:config.version});if(!valid())return;
    if(result.data.needs_selection){
     status.replaceChildren(h("p",{text:"找到多个地点，请选定固定城市："}));
     for(const candidate of result.data.candidates)status.append(button([candidate.name,candidate.district,candidate.region,candidate.country].filter(Boolean).join(" · "),()=>{if(city.value.trim()!==query.city||region.value.trim()!==query.region){status.textContent="城市已修改，请重新保存并选择地点。";return;}save(candidate.id);}));
    }else load();
   }catch(err){if(valid())status.textContent=error(err);}finally{submit.disabled=false;city.disabled=false;region.disabled=false;}
  }
  for(const input of [city,region])input.addEventListener("input",()=>status.replaceChildren());
  form.addEventListener("submit",e=>{e.preventDefault();save();});
  const active=schedules.data.schedules.find(s=>s.job_kind==="morning_brief"&&s.status!=="completed");
  const runtime=caps.personal_assistant.scheduler;
  const scheduling=h("section",{class:"worklog-scheduling"},[h("h3",{text:"自动晨报"}),h("p",{text:active?`${active.enabled?"已启用":"已暂停"} · ${active.trigger.type==="cron"&&active.trigger.expr==="0 8 * * *"?"每天08:00 · 北京时间":"时间已自定义，请在「定时」查看"}${active.next_run_at?" · 下次 "+date(active.next_run_at):""}`:"尚未启用 · 默认每天08:00 · 北京时间"}),h("p",{class:"dw-note",text:`调度器：${runtime}。本地服务需持续运行；到点保存站内简报，重新打开页面后也可查看。暂停、恢复和修改时间请到「定时」。`})]);
  if(!active)scheduling.append(button("启用每天08:00晨报",async e=>{
   const btn=e.currentTarget;btn.disabled=true;
   try{const res=await api.proposeMorningSchedule();if(!valid())return;if(res.data.existing){load();return;}
    scheduling.append(scheduleConfirmCard({data:{proposal:res.data.proposal}},{save(){if(valid())load();}}));
   }catch(err){if(valid())scheduling.append(h("p",{role:"alert",text:error(err)}));}finally{btn.disabled=false;}
  }));body.append(scheduling);
  const generation=h("p",{role:"status"});
  body.append(button("现在生成晨报",async e=>{
   const btn=e.currentTarget;btn.disabled=true;generation.textContent="正在核对待办、工作记录和当前天气…";
   try{const res=await api.generateMorning();if(valid()){generation.textContent="已保存晨报快照。";body.append(briefView(res.data),button("刷新历史",load));}}
   catch(err){if(valid())generation.textContent=error(err);}finally{btn.disabled=false;}
  }),generation,h("h3",{text:"最近30份晨报"}));
  for(const row of history.data)body.append(h("article",{class:"worklog-entry"},[h("strong",{text:row.title}),h("p",{class:"dw-note",text:`生成于 ${date(row.created_at)}${row.partial?" · 天气不可用，其余已生成":""}`}),button("查看快照",()=>showBrief(row.id))]));
  if(!history.data.length)body.append(h("p",{class:"dw-empty",text:"还没有晨报，可以先手动生成一份。"}));
 }catch(err){if(valid())body.replaceChildren(h("p",{role:"alert",text:error(err)}),button("刷新核对",load));}
}
function briefView(row){return h("article",{class:"worklog-entry"},[h("h3",{text:row.title}),h("p",{class:"dw-note",text:`生成于 ${date(row.created_at)} · 固定城市 ${row.city.city}`}),h("p",{class:"worklog-content",text:row.body})]);}
async function showBrief(id){
 const revision=++ticket,owner=currentUserId();body.replaceChildren(h("p",{text:"正在读取晨报…"}));
 try{const res=await api.morningBrief(id);if(revision===ticket&&owner===currentUserId())body.replaceChildren(button("返回设置与历史",load),briefView(res.data));}
 catch(err){if(revision===ticket&&owner===currentUserId())body.replaceChildren(h("p",{role:"alert",text:error(err)}),button("返回",load));}
}
