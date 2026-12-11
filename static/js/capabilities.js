import { $, h } from "./core.js?v=__APP_VERSION__";
import { api, friendlyError } from "./api.js?v=__APP_VERSION__";
import { currentUserId } from "./identity.js?v=__APP_VERSION__";
let ticket=0;
export function initCapabilities(){
 const panel=$("capabilitiesPanel"),body=$("capabilitiesBody");
 $("btnCapabilitiesClose").addEventListener("click",()=>panel.close());
 panel.addEventListener("close",()=>{ticket++;body.replaceChildren();$("btnCapabilities").setAttribute("aria-expanded","false");$("btnCapabilities").focus();});
 $("btnCapabilities").addEventListener("click",async()=>{
  panel.showModal();$("btnCapabilities").setAttribute("aria-expanded","true");const revision=++ticket,owner=currentUserId();body.replaceChildren(h("p",{text:"正在读取实际配置…"}));
  try{const [caps,history]=await Promise.all([api.capabilities(),api.executionStatus()]);if(ticket!==revision||owner!==currentUserId())return;
   const data=caps.personal_assistant;
   body.replaceChildren(h("p",{text:data.server_time}),h("p",{text:`模型：${data.model} · 调度器：${data.scheduler} · 渠道：${data.channels.join("、")}`}));
   for(const text of data.features)body.append(h("p",{class:"worklog-entry",text}));
   body.append(h("h3",{text:"最近执行记录"}),h("p",{class:"dw-note",text:"仅展示有工具回执的操作；没有记录不代表操作失败。配置已开启也不代表某次请求已经成功。"}));
   for(const r of history.data)body.append(h("article",{class:"worklog-entry"},[h("strong",{text:r.label}),h("p",{text:new Date(r.at).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"})}),h("p",{text:r.summary||r.next_action})]));
   if(!history.data.length)body.append(h("p",{text:"还没有执行回执。"}));
  }catch(err){if(ticket===revision&&owner===currentUserId())body.replaceChildren(h("p",{role:"alert",text:friendlyError(err).text}));}
 });
}
