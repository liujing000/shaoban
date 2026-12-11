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
const elements = Object.fromEntries(['worklogPanel', 'worklogBody', 'btnWorklog', 'btnWorklogClose'].map(id => [id, new Element('div')]));
const calls = [], shown = [], listeners = {};
let records = [], owner = 'owner';
const report = { id: 'report-1', thread_id: 'thread-1', empty: false, awaiting_confirm: true,
  confirmed: false, draft: { title: '日报', body: '修复提醒名称' }, sources: [] };
const context = vm.createContext({ h, $: id => elements[id], toast() {}, currentUserId: () => owner,
  presentWorkReport: r => shown.push(r), scheduleConfirmCard: () => new Element('section'),
  friendlyError: e => ({ text: e.message }), window: { addEventListener: (key, fn) => listeners[key] = fn },
  api: {
    workEntries: async () => ({ data: records }), workReports: async () => ({ data: [] }),
    schedules: async () => ({ data: { schedules: [] } }), health: async () => ({ proactive: { enabled: true } }),
    saveWorkEntry: async (entry, id) => { calls.push({ entry, id }); records = [{ ...entry, id: 1, version: 1 }]; },
    createWorkReport: async (day, project) => { calls.push({ day, project }); return { data: report }; },
    workReport: async () => ({ data: report }),
  },
});
vm.runInContext(fs.readFileSync('static/js/worklog.js', 'utf8').replace(/^import .*;\n/gm, '').replace(/^export /gm, ''), context);
context.initWorklog();
const flush = () => new Promise(resolve => setImmediate(resolve));
const click = el => el.events.click({ currentTarget: el });
click(elements.btnWorklog); await flush();
assert.equal(elements.worklogPanel.open, true);
const body = elements.worklogBody;
assert.ok(body.textContent.includes('周一至周五 19:00'));
const form = body.querySelectorAll('form')[1];
form.querySelectorAll('input')[0].value = '少伴';
form.querySelectorAll('select')[0].value = 'done';
form.querySelectorAll('textarea')[0].value = '修复提醒名称';
await form.events.submit({ preventDefault() {} }); await flush();
assert.equal(calls[0].entry.project, '少伴');
assert.equal(calls[0].entry.content, '修复提醒名称');
assert.equal(calls[0].entry.category, 'done');
assert.ok(body.textContent.includes('修复提醒名称'));
click(body.querySelectorAll('button').find(b => b.textContent === '修改记录'));
const edit = body.querySelectorAll('form').at(-1);
edit.querySelectorAll('textarea')[0].value = '修复名称并通过测试';
await edit.events.submit({ preventDefault() {} }); await flush();
assert.equal(calls.at(-1).entry.version, 1);
assert.equal(calls.at(-1).id, 1);
await click(body.querySelectorAll('button').find(b => b.textContent === '生成这一天的日报'));
assert.equal(elements.worklogPanel.open, false);
assert.equal(shown.at(-1).thread_id, 'thread-1');
await listeners['worklog-report']({ detail: 'report-1' });
assert.equal(shown.length, 2);
console.log('PASS worklog record / edit / report / inbox flow');
