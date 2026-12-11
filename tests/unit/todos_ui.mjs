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
const elements = Object.fromEntries(['todosPanel','todosBody','btnTodos','btnTodosClose'].map(id=>[id,new Element('div')]));
let owner='one', rows=[], links=0;
const calls=[];
const context=vm.createContext({h,$:id=>elements[id],currentUserId:()=>owner,crypto:{randomUUID:()=>"request-one"},friendlyError:e=>({text:e.message}),window:{addEventListener(){}},api:{
 todos:async()=>({data:rows}),
 createTodo:async data=>{calls.push(data);rows=[{...data,id:1,version:1,status:'open',deadline_display:'无截止时间'}];},
 editTodo:async(id,data)=>{calls.push(data);rows=[{...rows[0],...data,version:2,offer_worklog:true}];},
 linkTodoWorklog:async()=>{links++;rows[0].offer_worklog=false;rows[0].work_entry_id=99;},
}});
vm.runInContext(fs.readFileSync('static/js/todos.js','utf8').replace(/^import .*;\n/gm,'').replace(/^export /gm,''),context);
context.initTodos();
const flush=()=>new Promise(r=>setImmediate(r));
const click=el=>el.events.click({currentTarget:el});
click(elements.btnTodos);await flush();
const body=elements.todosBody;
let form=body.querySelectorAll('form')[1];
form.querySelectorAll('input')[0].value='折纸';
await form.events.submit({preventDefault(){}});await flush();
assert.equal(calls[0].request_id,'request-one');
assert.equal(calls[0].due_text,'');
await click(body.querySelectorAll('button').find(b=>b.textContent==='完成'));await flush();
assert.equal(links,0);
assert.ok(body.textContent.includes('确认前不会加入'));
click(body.querySelectorAll('button').find(b=>b.textContent==='加入工作记录'));
assert.equal(links,0);
await click(body.querySelectorAll('button').find(b=>b.textContent==='确认加入'));await flush();
assert.equal(links,1);
assert.ok(body.textContent.includes('已加入工作记录 #99'));
console.log('PASS todo creation, completion, separate explicit worklog confirmation');
