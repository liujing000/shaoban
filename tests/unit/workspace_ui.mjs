import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync('static/js/workspace.js','utf8');
class Element extends EventTarget {
 constructor(){super();this.hidden=true;this.dataset={};this.attributes={};this.children=[];this.classList={toggle(){},add(){},remove(){}};}
 setAttribute(k,v){this.attributes[k]=String(v);}
 removeAttribute(k){delete this.attributes[k];}
 getAttribute(k){return this.attributes[k];}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.children=items;}
 focus(){this.focused=true;}
 contains(){return false;}
 querySelector(){return null;}
 querySelectorAll(){return [];}
}
const ids={};const $=id=>ids[id]??=new Element();
const definitions={};const window=new EventTarget();
const h=(tag,props={})=>Object.assign(new Element(),props);
let owner='one';let todosResolve;
const context=vm.createContext({HTMLElement:Element,Event,CustomEvent:class extends Event{constructor(name,options={}){super(name);this.detail=options.detail;}},customElements:{define:(name,cls)=>definitions[name]=cls,get:name=>definitions[name]},document:{querySelectorAll:()=>Object.values(ids).filter(el=>el.isPanel),body:new Element(),addEventListener(){},activeElement:null},window,$,h,icon:()=>new Element(),currentUserId:()=>owner,sessionReady:()=>true,api:{},Intl,Date,setTimeout,clearTimeout,requestAnimationFrame:fn=>fn(),matchMedia:()=>({matches:false,addEventListener(){}})});
vm.runInContext(source.replace(/^import .*;\n/gm,'').replace(/^export /gm,''),context);
context.initWorkspace();
const Panel=definitions['workspace-panel'];assert.ok(Panel);
const first=new Panel();first.id='morningPanel';first.isPanel=true;ids.morningPanel=first;
const second=new Panel();second.id='todosPanel';second.isPanel=true;ids.todosPanel=second;
let closed=0;first.addEventListener('close',()=>closed++);
first.showModal();assert.equal(first.open,true);assert.equal($('main').hidden,true);
second.showModal();assert.equal(first.open,false);assert.equal(closed,1);assert.equal(second.open,true);
second.close();assert.equal($('main').hidden,false);assert.equal($('composerInput').focused,true,'closing a page restores composer focus');
assert.equal($('workspaceTitle').textContent,'与少伴对话');
console.log('PASS embedded pages preserve open/close semantics and return to chat');
const pending={};
context.api.todos=view=>new Promise(resolve=>pending[view]=resolve);
const loading=context.refreshDashboard(false);
owner='two';
pending.today({data:[{title:'previous private task',due_at:'',id:1}]});pending.overdue({data:[]});
await loading;
assert.notEqual($('summaryTodoCount').textContent,'1');
let resolveWeather;
context.api.morningWeather=()=>new Promise(resolve=>resolveWeather=resolve);
const fetching=context.refreshWeather();
assert.equal($('btnWeatherRefresh').disabled,true);
window.dispatchEvent(new Event('workspace-session-blocked'));
assert.equal($('btnWeatherRefresh').disabled,false);
resolveWeather({data:{city:{city:'previous city'},weather:{status:'unavailable'}}});await fetching;
assert.ok(!JSON.stringify($('summaryWeather').children).includes('previous city'));
console.log('PASS stale owner responses ignored and expired session clears dashboard');
let weatherCalls=0;
const todoQueue=[];
context.api.todos=()=>new Promise(resolve=>todoQueue.push(resolve));
context.api.morningWeather=async()=>{weatherCalls++;return {data:{city:{city:'太原'},weather:{status:'unavailable'}}};};
const weatherAndTasks=context.refreshDashboard(true);
assert.equal(weatherCalls,1,'weather starts independently of todo reads');
const tasksOnly=context.refreshDashboard(false);
for(const resolve of todoQueue)resolve({data:[]});
await Promise.all([weatherAndTasks,tasksOnly]);
assert.equal(weatherCalls,1);
console.log('PASS todo-only refresh cannot cancel an independent weather request');
