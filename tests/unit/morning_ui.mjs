import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.events = {}; this.disabled = false; }
  get value() { return this.tag === 'select' ? this.children.find(c => c.selected)?.value || '' : this._value || ''; }
  set value(v) { if (this.tag === 'select') for (const c of this.children) c.selected = c.value === v; else this._value = v; }
  append(...c) { this.children.push(...c.filter(Boolean)); }
  replaceChildren(...c) { this.children = []; this.append(...c); }
  setAttribute(k, v) { this[k] = v; }
  addEventListener(k, fn) { this.events[k] = fn; }
  showModal() { this.open = true; }
  close() { this.open = false; this.events.close?.(); }
  focus() {}
  get textContent() { return (this.text || '') + this.children.map(c => c.textContent || '').join(''); }
  set textContent(v) { this.text = v; this.children = []; }
  querySelectorAll(tag) { return this.children.flatMap(c => [...(c.tag === tag ? [c] : []), ...c.querySelectorAll(tag)]); }
}
const h = (tag, props = {}, children = []) => {
  const el = new Element(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === 'onClick') el.events.click = value;
    else if (key === 'text') el.textContent = value;
    else el[key] = value;
  }
  el.append(...children); return el;
};
const elements=Object.fromEntries(['morningPanel','morningBody','btnMorning','btnMorningClose'].map(id=>[id,new Element('div')]));
let owner='one',config={city:'太原市',region:'山西省',version:0},history=[],generated=0,scheduled=0,saved=0;
const listeners={};
const snapshot={id:'brief1',title:'今日晨报',created_at:'2026-12-10T00:00:00Z',city:{city:'太原市'},body:'今日折纸',partial:false};
const context=vm.createContext({h,$:id=>elements[id],currentUserId:()=>owner,friendlyError:e=>({text:e.message}),window:{addEventListener:(name,fn)=>listeners[name]=fn},scheduleConfirmCard:()=>new Element('section'),api:{
 morningSettings:async()=>({data:config}),morningHistory:async()=>({data:history}),schedules:async()=>({data:{schedules:[]}}),capabilities:async()=>({personal_assistant:{scheduler:'仅晨报和日报'}}),
 saveMorningSettings:async data=>{saved++;assert.equal(data.version,0);config={...data,version:1};return {data:config};},
 generateMorning:async()=>{generated++;history=[snapshot];return {data:snapshot};},
 proposeMorningSchedule:async()=>{scheduled++;return {data:{proposal:{id:'proposal1'}}};},
 morningBrief:async()=>({data:snapshot}),
}});
vm.runInContext(fs.readFileSync('static/js/morning.js','utf8').replace(/^import .*;\n/gm,'').replace(/^export /gm,''),context);
context.initMorning();
const flush=()=>new Promise(r=>setImmediate(r));
const click=el=>el.events.click({currentTarget:el});
click(elements.btnMorning);await flush();
assert.equal(elements.morningPanel.open,true);assert.equal(saved,0);assert.equal(scheduled,0);
const body=elements.morningBody;
assert.ok(body.textContent.includes('尚未启用'));
const form=body.querySelectorAll('form')[0];
form.querySelectorAll('input')[0].value='上海市';
await form.events.submit({preventDefault(){}});await flush();assert.equal(saved,1);assert.equal(scheduled,0);
assert.equal(body.querySelectorAll('input')[0].value,'上海市');
await click(body.querySelectorAll('button').find(b=>b.textContent==='现在生成晨报'));await flush();
assert.equal(generated,1);assert.ok(body.textContent.includes('今日折纸'));
await click(body.querySelectorAll('button').find(b=>b.textContent==='启用每天08:00晨报'));assert.equal(scheduled,1);
await listeners['morning-brief']({detail:'brief1'});await flush();
assert.ok(body.textContent.includes('今日折纸'));
assert.ok(body.textContent.includes('返回设置与历史'));
elements.morningPanel.close();assert.equal(body.textContent,'');
let candidateSaves=0;
context.api.saveMorningSettings=async()=>{candidateSaves++;return {data:{needs_selection:true,candidates:[{id:12,name:'旧城市',region:'旧地区'}]}};};
click(elements.btnMorning);await flush();
const candidateForm=body.querySelectorAll('form')[0];
await candidateForm.events.submit({preventDefault(){}});await flush();
const oldChoice=body.querySelectorAll('button').find(b=>b.textContent.includes('旧城市'));
candidateForm.querySelectorAll('input')[0].value='新城市';
await click(oldChoice);assert.equal(candidateSaves,1);
assert.ok(body.textContent.includes('城市已修改'));
console.log('PASS fixed city save / manual snapshot / explicit schedule proposal / inbox detail');
