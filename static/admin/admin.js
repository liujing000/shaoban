'use strict';
const $ = id => document.getElementById(id);
const state = {scopes: [], page: '', userOffset: 0, auditOffset: 0};
const pages = {overview: '总览', users: '用户', routes: '模型设置', invites: '邀请码', prompts: '提示词', audit: '审计'};
const permissions = {users: 'users:read', routes: 'routes:read', invites: 'invites:manage', audit: 'audit:read'};
const upcoming = key => key === 'prompts';
const can = scope => !scope || state.scopes.includes('*') || state.scopes.includes(scope);
const el = (tag, text, className) => { const node = document.createElement(tag); if(text !== undefined) node.textContent = text; if(className) node.className = className; return node; };
const json = value => JSON.stringify(value, null, 2);
const wrap = fn => async (...args) => { try { await fn(...args); } catch(e) { $('message').textContent = e.message; if($('drawer').open) { const p = el('p', e.message); p.setAttribute('role', 'alert'); $('detail').prepend(p); } } };
function button(text, fn, scope, kind) { const b = el('button', text, kind); b.type = 'button'; b.disabled = !can(scope); if(b.disabled) b.title = `需要 ${scope} 权限`; b.addEventListener('click', wrap(fn)); return b; }
function input(value = '', type = 'text') { const n = el('input'); n.type = type; n.value = value; return n; }
function label(text, control) { const n = el('label', text); n.append(control); return n; }
function select(options, value) { const n = el('select'); for(const [v,t] of options) { const o = el('option',t); o.value=v; n.append(o); } n.value=value; return n; }
function table(headers, rows) { const box = el('div', undefined, 'table-wrap'), t = el('table'), head=el('tr'), body=el('tbody'); headers.forEach(h=>head.append(el('th',h))); const th=el('thead'); th.append(head); t.append(th); for(const row of rows) { const tr=el('tr'); row.forEach(v=> {const td=el('td'); v instanceof Node ? td.append(v) : td.textContent=String(v ?? '—'); tr.append(td);}); body.append(tr); } t.append(body); box.append(t); if(!rows.length) box.append(el('p','暂无记录','empty')); return box; }
function drawer(title) { $('detail').replaceChildren(el('h2',title)); if(!$('drawer').open) $('drawer').showModal(); return $('detail'); }
function actions(...children) { const n=el('div',undefined,'actions'); n.append(...children); return n; }
function confirmAction(text) { $('confirm-text').textContent=text; $('confirm-input').value=''; $('confirm-ok').disabled=true; $('confirm').returnValue=''; $('confirm').showModal(); return new Promise(resolve=>$('confirm').addEventListener('close',()=>resolve($('confirm').returnValue==='yes'),{once:true})); }
$('confirm-input').addEventListener('input',()=>{$('confirm-ok').disabled=$('confirm-input').value!=='确认';});
$('close-drawer').onclick=()=>$('drawer').close();
async function api(path, method='GET', body) { const response=await fetch('/api/admin/'+path,{method,cache:'no-store',credentials:'omit',headers:{Authorization:'Bearer '+(sessionStorage.getItem('adminToken')||''),'Content-Type':'application/json'},body:body === undefined ? undefined : JSON.stringify(body)}); const data=await response.json().catch(()=>({})); if(!response.ok) { if(response.status===401) logout(); throw new Error(data.detail?.message || (typeof data.detail==='string' ? data.detail : `请求失败（${response.status}）`)); } return data.data || data; }
function logout(){$('confirm').close(); sessionStorage.removeItem('adminToken'); state.scopes=[]; $('token').value=''; $('drawer').close(); $('console').hidden=true; $('login').hidden=false; $('content').replaceChildren(); $('detail').replaceChildren();}
$('logout').onclick=logout;
$('login-form').addEventListener('submit',async e=>{e.preventDefault(); sessionStorage.setItem('adminToken',$('token').value.trim()); $('token').value=''; try {await boot();} catch(err) {logout(); $('login-error').textContent=err.message;}});
async function boot(){ const me=await api('me'); state.scopes=me.scopes; $('principal').textContent=me.principal; $('login').hidden=true; $('console').hidden=false; $('nav').replaceChildren(); for(const [key,title] of Object.entries(pages)){if(upcoming(key)){ const stub=el('span',title+' · 下一期','muted'); stub.setAttribute('aria-disabled','true'); $('nav').append(stub); continue; } if(!can(permissions[key]))continue; const a=el('a',title); a.href='#'+key; a.dataset.page=key; $('nav').append(a);} await render(); }
async function render(){state.page=location.hash.slice(1)||location.pathname.split('/')[2]||'overview'; if(!pages[state.page])state.page='overview'; $('title').textContent=pages[state.page]; $('message').textContent=''; $('content').replaceChildren(); document.querySelectorAll('nav a').forEach(n=>n.classList.toggle('active',n.dataset.page===state.page)); if(!can(permissions[state.page])) { $('content').append(el('p','当前令牌没有此页面的读取权限。')); return;} if(upcoming(state.page)){ $('content').append(el('p','下一期')); return; } await ({overview,users,routes,invites,audit}[state.page])();}
window.addEventListener('hashchange',wrap(async()=>{if(state.scopes.length)await render();}));
async function overview(){ const c=el('section',undefined,'card'); c.append(el('h2','管理服务已连接'),el('p','当前管理员鉴权与访问审计正常。按当前权限查看用户、模型设置和审计记录。')); c.append(el('p',`当前身份：${$('principal').textContent}`)); for(const [key,title] of Object.entries(pages)){if(key==='overview'||upcoming(key)||!can(permissions[key]))continue; c.append(button('打开'+title,()=>{location.hash=key;}));} $('content').append(c); }
async function users(){ const query=input(state.userQuery||''); query.placeholder='搜索用户 ID 或显示名'; query.setAttribute('aria-label','搜索用户'); const filter=select([['','全部状态'],['false','正常'],['true','禁用']],state.userFilter||''); const search=async()=>{state.userQuery=query.value;state.userFilter=filter.value;state.userOffset=0;await usersReload();}; const bar=actions(query,filter,button('搜索',search)); $('content').replaceChildren(bar); const params=new URLSearchParams({q:state.userQuery||'',limit:25,offset:state.userOffset}); if(state.userFilter)params.set('disabled',state.userFilter); const data=await api('users?'+params); $('content').append(table(['用户 ID','显示名','最后更新','状态','操作'],data.items.map(u=>[u.user_id,u.display_name,u.updated_at,u.disabled?'禁用':'正常',button('查看',()=>userDetail(u.user_id))]))); const prev=button('上一页',async()=>{state.userOffset=Math.max(0,state.userOffset-25);await usersReload();});prev.disabled=state.userOffset===0; const next=button('下一页',async()=>{state.userOffset+=25;await usersReload();});next.disabled=state.userOffset+25>=data.total; $('content').append(actions(prev,el('span',`共 ${data.total} 位用户`),next)); }
async function usersReload(){await users();}
async function userDetail(id,reveal=false){const u=await api('users/'+encodeURIComponent(id)+(reveal?'?reveal=1':'')); const d=drawer('用户详情 · '+(u.display_name||id));d.append(el('p',id),actions(button(u.disabled?'解禁用户':'禁用用户',async()=>{if(!await confirmAction(`将${u.disabled?'解禁':'禁用'}用户 ${id}，禁用后业务请求将被拒绝。`))return;await api(`users/${encodeURIComponent(id)}/${u.disabled?'enable':'disable'}`,'POST');await userDetail(id);await usersReload();},'users:write','danger'),button('显示记忆原文',async()=>{if(await confirmAction('显示此用户的记忆原文，本次查看将记录审计。'))await userDetail(id,true);}))); for(const [title,value] of [['档案快照（只读）',u.profile],['记忆'+(reveal?'原文':'（已脱敏）'),u.memory_facts],['用量（暂未聚合）',u.usage]])d.append(el('h2',title),el('pre',json(value)));}
async function audit(){const [events,changes]=await Promise.all([api('audit?limit=25&offset='+state.auditOffset),api('changes?limit=25&offset='+state.auditOffset)]);$('content').append(el('h2','访问审计'),table(['时间','管理员','结果','权限','请求'],events.events.map(e=>[e.at,e.principal||'匿名',e.outcome,e.scope,`${e.method} ${e.path}${e.query?'?'+e.query:''}`])),el('h2','变更日志'),table(['时间','管理员','对象','前 / 后哈希'],changes.items.map(c=>[c.at,c.principal,`${c.entity_type} / ${c.entity_id}`,el('pre',`${c.before_hash}\n${c.after_hash}`)])));const prev=button('上一页',async()=>{state.auditOffset=Math.max(0,state.auditOffset-25);await render();});prev.disabled=state.auditOffset===0;const next=button('下一页',async()=>{state.auditOffset+=25;await render();});next.disabled=state.auditOffset+25>=events.total&&changes.items.length<25;$('content').append(actions(prev,next));}
if(sessionStorage.getItem('adminToken'))boot().catch(e=>{logout();$('login-error').textContent=e.message;});else logout();

function modelFields(title, choices, entry, currentProvider) {
  const group = el('fieldset');
  const provider = select(choices.map(item => [item.id, item.label]), entry?.provider || 'deepseek');
  const address = el('output');
  const model = input(entry?.provider ? entry.model : '');
  model.required = true;
  model.maxLength = 128;
  model.placeholder = '填写服务商提供的模型 ID';
  const key = input('', 'password');
  key.autocomplete = 'new-password';
  key.maxLength = 512;

  function updateProvider() {
    address.textContent = choices.find(item => item.id === provider.value)?.url || '';
    key.placeholder = entry?.key_source === 'stored' && currentProvider === provider.value
      ? '留空保留已保存的密钥'
      : '留空使用该服务商的服务器密钥';
  }
  provider.addEventListener('change', updateProvider);
  updateProvider();
  group.append(el('legend', title), label('服务商', provider), label('API 地址', address),
    label('模型 ID', model), label('API Key', key));
  return {
    group, key,
    value: () => ({provider: provider.value, model: model.value.trim(), api_key: key.value}),
  };
}

async function routes() {
  const modelView = await api('model-routes');
  if (state.page !== 'routes' || !can('routes:read')) return;
  const box = el('section', undefined, 'card model-settings');
  box.append(el('h2', modelView.source === 'admin' ? '当前使用后台配置' : '当前使用服务器配置'));
  const saved = modelView.settings;
  const effective = modelView.effective;
  const current = saved || effective || {};
  const activeFast = current.fast;
  const activeStrong = current.strong || activeFast;
  if (activeFast) box.append(el('p', `FAST：${activeFast.model}　STRONG：${activeStrong.model}`));
  if (modelView.locked) box.append(el('p', '无法解密已启用的配置，请检查服务器加密密钥。'));
  else if (!modelView.can_encrypt) box.append(el('p', '服务器设置加密密钥后即可保存后台配置。'));

  const report = el('p');
  report.setAttribute('role', 'status');
  const form = el('form');
  form.addEventListener('submit', event => event.preventDefault());
  const fast = modelFields('FAST · 日常对话与工具选择', modelView.providers, activeFast, activeFast?.provider);
  const strong = modelFields('STRONG · 推理任务', modelView.providers, activeStrong, activeStrong?.provider);
  const separate = input('', 'checkbox');
  separate.checked = Boolean(saved?.strong || (effective?.strong && (
    effective.strong.model !== activeFast?.model || effective.strong.provider !== activeFast?.provider)));
  function updateStrong() {
    strong.group.hidden = !separate.checked;
    strong.group.disabled = !separate.checked;
  }
  separate.addEventListener('change', updateStrong);
  updateStrong();

  const controls = el('fieldset', undefined, 'model-controls');
  async function operate(method, path, body, message, reload = false) {
    controls.disabled = true;
    report.textContent = '正在处理…';
    try {
      await api(path, method, body);
      if (reload && state.page === 'routes' && can('routes:read')) await render();
      (reload ? $('message') : report).textContent = message;
    } catch (error) {
      report.textContent = error.message;
    } finally {
      controls.disabled = false;
    }
  }

  function payload() {
    if (!form.reportValidity()) return null;
    return {version: modelView.version, fast: fast.value(),
      strong: separate.checked ? strong.value() : null};
  }
  const test = button('测试连接', async () => {
    const data = payload();
    if (data) await operate('POST', 'model-routes/test', data, '连接测试通过。');
  }, 'routes:write');
  const publish = button('验证并启用', async () => {
    const data = payload();
    if (data) await operate('PUT', 'model-routes', data, '模型配置已启用。', true);
  }, 'routes:publish', 'primary');
  publish.disabled ||= !modelView.can_encrypt;
  const bar = actions(test, publish);
  if (modelView.source === 'admin') {
    bar.append(button('恢复服务器配置', async () => {
      if (await confirmAction('恢复服务器配置并移除后台保存的模型设置和密钥。')) {
        await operate('POST', 'model-routes/restore', {version: modelView.version}, '已恢复服务器配置。', true);
      }
    }, 'routes:publish'));
  }
  if (!modelView.locked) {
    controls.append(fast.group, label('单独配置 STRONG', separate), strong.group, bar);
  } else {
    controls.append(bar);
    test.hidden = publish.hidden = true;
  }
  form.append(controls);
  box.append(form, report);
  $('content').append(box);
  form.addEventListener('input', () => { report.textContent = ''; });
}

async function invites() {
  const data = await api('invites');
  if (state.page !== 'invites' || !can('invites:manage')) return;

  const card = el('section', undefined, 'card');
  const created = el('div');
  const inviteLabel = input();
  inviteLabel.maxLength = 80;
  inviteLabel.placeholder = '例如：给第一位试用者';
  const form = el('form');
  form.addEventListener('submit', event => event.preventDefault());
  const generate = button('生成邀请码', async () => {
    inviteLabel.value = inviteLabel.value.trim();
    if (!form.reportValidity()) return;
    generate.disabled = true;
    created.replaceChildren();
    try {
      const invite = await api('invites', 'POST', {label: inviteLabel.value});
      if (state.page !== 'invites' || !can('invites:manage')) return;
      inviteLabel.value = '';
      const code = input(invite.code);
      code.readOnly = true;
      code.autocomplete = 'off';
      created.replaceChildren(
        el('p', '邀请码仅展示这一次。请私下发给对方，下次登录仍需使用。'),
        label('新邀请码', code),
        button('复制邀请码', async () => {
          await navigator.clipboard.writeText(code.value);
          $('message').textContent = '已复制邀请码。';
        })
      );
      await refreshList();
    } finally {
      generate.disabled = false;
    }
  }, 'invites:manage', 'primary');
  inviteLabel.required = true;
  form.append(label('用途备注', inviteLabel), generate);
  card.append(el('p', data.required ? '邀请码登录已启用。' : '部署时设置 INVITE_REQUIRED=1，即可要求用邀请码登录。'),
    form, created);

  const list = el('div');
  function showList(items) {
    list.replaceChildren(table(['用途备注', '状态', '操作'], items.map(invite => [
      invite.label, invite.revoked ? '已撤销' : '有效',
      invite.revoked ? '—' : button('撤销', async () => {
        if (!await confirmAction('撤销后，此码及其现有会话将失去访问权限。')) return;
        await api('invites/' + encodeURIComponent(invite.id) + '/revoke', 'POST');
        await refreshList();
      }, 'invites:manage', 'danger'),
    ])));
  }
  async function refreshList() {
    const current = await api('invites');
    showList(current.items);
  }
  showList(data.items);
  $('content').append(card, list);
}
