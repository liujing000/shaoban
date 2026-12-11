import { $,h,icon } from "./core.js?v=__APP_VERSION__";
import { api } from "./api.js?v=__APP_VERSION__";
import { currentUserId,sessionReady } from "./identity.js?v=__APP_VERSION__";

const PAGES={morningPanel:['每日晨报','天气、待办与计划，轻松开始新的一天。'],todosPanel:['待办事项','把要做的事记下来，一件一件完成。'],worklogPanel:['工作记录','留下真实进展，整理成自己的日报。'],schedulesPanel:['定时任务','把需要记住的时刻，交给少伴。'],capabilitiesPanel:['能力与状态','了解少伴能做什么，以及事情做到哪一步。'],todayPanel:['今日一览','看看天气，也看看今天要做的事。']};
const BUTTONS={morningPanel:'btnMorning',todosPanel:'btnTodos',worklogPanel:'btnWorklog',schedulesPanel:'btnSchedules',capabilitiesPanel:'btnCapabilities',todayPanel:'btnToday'};
let active='',dashboardRevision=0,weatherRevision=0,navOpen=false,mobile;
let dataOwner='';
const beijingDate=()=>new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',weekday:'long'}).format(new Date());
function panels(){return [...document.querySelectorAll('workspace-panel')];}
function paint(id){
 active=id;
 $('main').hidden=!!id;
 $('workspaceTitle').textContent=id?PAGES[id][0]:'与少伴对话';
 $('workspaceSubtitle').textContent=id?PAGES[id][1]:'有想法，有琐事，都可以从这里开始。';
 for(const [key,button] of Object.entries(BUTTONS)){
  $(button)?.setAttribute('aria-current',key===id?'page':'false');
  $(button)?.setAttribute('aria-expanded',key===id?'true':'false');
 }
 $('btnChat').setAttribute('aria-current',id?'false':'page');
 document.body.classList.toggle('workspace-detail',!!id);
 const summary=$('todaySummary'),dock=id==='todayPanel'?$('todayPageBody'):$('todayDock');
 if(summary&&dock)dock.append(summary);
 setNav(false);
}
function activate(id){
 if(!PAGES[id])return;
 for(const panel of panels())if(panel.id!==id&&panel.open)panel.close({returnToChat:false});
 paint(id);
}
export function showChat(){
 for(const panel of panels())if(panel.open)panel.close({returnToChat:false});
 paint('');
}
export function initWorkspace(){
 if(!customElements.get('workspace-panel'))customElements.define('workspace-panel',class extends HTMLElement{
  constructor(){super();this._open=false;}
  connectedCallback(){this.hidden=!this._open;this.setAttribute('role','region');}
  get open(){return this._open;}
  showModal(){activate(this.id);this._open=true;this.hidden=false;this.setAttribute('open','');const heading=this.querySelector('h2');if(heading){heading.setAttribute('tabindex','-1');heading.focus({preventScroll:true});}}
  close({returnToChat=true}={}){
   if(!this._open)return;
   this._open=false;this.hidden=true;this.removeAttribute('open');
   this.dispatchEvent(new Event('close'));
   if(returnToChat&&active===this.id){paint('');$('composerInput').focus();}
  }
 });
 $('btnChat').addEventListener('click',()=>{showChat();$('composerInput').focus();});
 $('btnToday').addEventListener('click',()=>{$('todayPanel').showModal();refreshDashboard();});
 $('btnTodayClose').addEventListener('click',()=>$('todayPanel').close());
 $('btnNavToggle').addEventListener('click',()=>setNav(!navOpen));
 $('navBackdrop').addEventListener('click',()=>setNav(false,true));
 $('workspaceSidebar').addEventListener('keydown',trapNav);
 mobile=matchMedia('(max-width: 760px)');
 mobile.addEventListener('change',()=>setNav(false));setNav(false);
 $('workspaceDate').textContent=beijingDate();
 $('btnDashboardRefresh').addEventListener('click',()=>refreshDashboard());
 $('btnWeatherRefresh').addEventListener('click',()=>refreshWeather());
 $('summaryTodosLink').addEventListener('click',()=>$('btnTodos').click());
 $('summaryMorningLink').addEventListener('click',()=>$('btnMorning').click());
 window.addEventListener('workspace-chat',showChat);
 window.addEventListener('workspace-refresh',()=>refreshDashboard());
 window.addEventListener('workspace-data',e=>refreshDashboard(!!e.detail?.weather));
 window.addEventListener('workspace-session-blocked',()=>{showChat();clearDashboard();});
 window.addEventListener('workspace-drawer-open',()=>setNav(false));
 window.addEventListener('workspace-drawer-close',()=>{if(mobile?.matches)$('btnNavToggle').focus();});
 document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'&&sessionReady())refreshDashboard();});
 paint('');
}
function setNav(open,restore=false){
 navOpen=!!open;
 document.body.classList.toggle('workspace-nav-open',navOpen);
 $('btnNavToggle').setAttribute('aria-expanded',String(navOpen));
 $('workspaceSidebar').inert=!!mobile?.matches&&!navOpen;
 $('navBackdrop').hidden=!navOpen;
 if(open)($('workspaceSidebar').querySelector('button')||$('btnNavToggle')).focus();
 if(restore)$('btnNavToggle').focus();
}
function trapNav(e){
 if(!mobile?.matches||!navOpen)return;
 if(e.key==='Escape'){e.preventDefault();setNav(false,true);return;}
 if(e.key!=='Tab')return;
 const items=[...$('workspaceSidebar').querySelectorAll('button')].filter(el=>!el.disabled);
 const first=items[0],last=items.at(-1);
 if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}
 else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
}
function dateTime(value){return new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(value));}
export function clearDashboard(){
 dashboardRevision++;weatherRevision++;dataOwner='';
 $('btnWeatherRefresh').disabled=false;
 $('summaryTodoList').replaceChildren(h('p',{class:'summary-empty',text:'正在确认你的今日安排…'}));
 $('summaryTodoCount').textContent='—';$('summaryOverdue').textContent='';
 $('summaryWeather').replaceChildren(h('p',{class:'summary-empty',text:'正在读取固定城市天气…'}));
}
export async function refreshDashboard(includeWeather=true){
 if(!sessionReady()){clearDashboard();return;}
 const owner=currentUserId(),revision=++dashboardRevision;
 if(dataOwner!==owner){clearDashboard();dataOwner=owner;return refreshDashboard(includeWeather);}
 const valid=()=>owner===currentUserId()&&revision===dashboardRevision&&sessionReady();
 $('workspaceDate').textContent=beijingDate();
 if(includeWeather)refreshWeather();
 const results=await Promise.allSettled([api.todos('today'),api.todos('overdue')]);
 if(!valid())return;
 const [today,late]=results;
 if(today.status==='fulfilled'){
  const rows=today.value.data;
  $('summaryTodoCount').textContent=String(rows.length);
  $('summaryTodoList').replaceChildren(...(rows.length?rows.slice(0,5).map(row=>h('button',{type:'button',class:'summary-task',onClick:()=>$('btnTodos').click()},[h('span',{class:'summary-check','aria-hidden':'true'}),h('span',{},[h('strong',{text:row.title}),h('small',{text:row.due_at?dateTime(row.due_at)+' · 北京时间':'今天截止 · 未指定钟点'})])])):[h('p',{class:'summary-empty',text:'今天没有到期的待办。留一点时间，做你想做的事。'})]));
 }else{
  $('summaryTodoCount').textContent='—';$('summaryTodoList').replaceChildren(h('p',{class:'summary-empty',text:'暂时无法读取今日待办，请稍后刷新。'}));
 }
 $('summaryOverdue').textContent=late.status==='fulfilled'?(late.value.data.length?`${late.value.data.length} 件事项已逾期，去待办里看看`:'没有逾期事项'):'逾期状态暂时不可用';
}
export async function refreshWeather(){
 if(!sessionReady())return;
 const revision=++weatherRevision,owner=currentUserId();
 $('btnWeatherRefresh').disabled=true;
 try{
  const res=await api.morningWeather();
  if(revision!==weatherRevision||owner!==currentUserId()||!sessionReady())return;
  const {weather,city}=res.data;
  if(weather.status!=='ok'){
   $('summaryWeather').replaceChildren(h('p',{class:'weather-city',text:city.city}),h('p',{class:'summary-empty',text:weather.status==='ambiguous'?'城市有同名地点，请在晨报中补选。':'暂时无法取得天气，请稍后刷新。'}));return;
  }
  $('summaryWeather').replaceChildren(h('p',{class:'weather-city',text:`${weather.city} · 固定城市`}),h('div',{class:'weather-main'},[h('strong',{text:`${Math.round(weather.current.temperature_2m)}°`}),h('span',{text:weather.weather})]),h('p',{class:'weather-feels',text:`体感 ${Math.round(weather.current.apparent_temperature)}°C`}),h('p',{class:'summary-source',text:`数据时间 ${dateTime(weather.data_time)} · 北京时间`}),h('p',{class:'summary-source',text:'Open-Meteo · 当前天气模型数据'}));
 }catch{
  if(revision===weatherRevision&&owner===currentUserId()&&sessionReady())$('summaryWeather').replaceChildren(h('p',{class:'summary-empty',text:'天气暂时无法连接，其他功能仍可使用。'}));
 }finally{
  if(revision===weatherRevision)$('btnWeatherRefresh').disabled=false;
 }
}
