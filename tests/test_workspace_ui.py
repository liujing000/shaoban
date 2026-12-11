"""Workspace UI regression: real Chrome, synthetic local APIs, no user account."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json
import re
import shutil
import subprocess
import threading

import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_workspace_state_machine():
    result=subprocess.run(['node','tests/unit/workspace_ui.mjs'],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stdout+result.stderr


@pytest.mark.parametrize('width,height,capture',[(1440,1000,'chat'),(390,844,'chat'),(1440,1000,'morning'),(390,844,'todos'),(1440,1000,'interaction')])
def test_native_workspace_navigation_and_layout(tmp_path,width,height,capture):
    browser=shutil.which('google-chrome') or '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    if not Path(browser).exists():pytest.skip('Chrome unavailable')
    scripts=r'''
    <script>
    const check=(value,message)=>{if(!value)throw new Error(message)};
    const until=async fn=>{for(let i=0;i<80;i++){if(fn())return;await new Promise(r=>setTimeout(r,50));}throw new Error('timed out waiting for UI')};
    window.addEventListener('load',async()=>{
      try{
        await until(()=>document.getElementById('hero')&&customElements.get('workspace-panel'));
        check(document.documentElement.scrollWidth<=innerWidth+1,'horizontal overflow at '+innerWidth);
        check(document.getElementById('composerInput').getBoundingClientRect().bottom<=innerHeight,'composer visible');
        if(innerWidth<761){
          const menu=document.getElementById('btnNavToggle');menu.click();
          check(menu.getAttribute('aria-expanded')==='true','menu opened');
          check(!document.getElementById('workspaceSidebar').inert,'navigation accessible');
          document.getElementById('btnProfile').click();
          await until(()=>document.getElementById('drawer').classList.contains('is-open'));
          check(menu.getAttribute('aria-expanded')==='false','profile closes mobile navigation');
          document.getElementById('btnDrawerClose').click();
          check(document.activeElement===menu,'profile close returns keyboard focus to menu');
          menu.click();
        }
        document.getElementById('btnMorning').click();
        await until(()=>document.getElementById('morningBody').textContent.includes('保存固定城市'));
        check(document.getElementById('morningPanel').open,'morning view open');
        check(document.documentElement.scrollWidth<=innerWidth+1,'no morning form overflow');
        check(document.getElementById('main').hidden,'chat hidden on morning page');
        check(!document.getElementById('morningPanel').hasAttribute('aria-modal'),'page is not modal');
        document.getElementById('btnTodos').click();
        await until(()=>document.getElementById('todosBody').textContent.includes('保存待办'));
        check(!document.getElementById('morningPanel').open,'previous page closed');
        check(document.documentElement.scrollWidth<=innerWidth+1,'no todo form overflow');
        check(document.getElementById('morningBody').textContent==='','previous async surface cleared');
        document.getElementById('btnWorklog').click();
        await until(()=>document.getElementById('worklogBody').textContent.includes('保存工作记录'));
        document.getElementById('btnToday').click();
        await until(()=>document.getElementById('summaryWeather').textContent.includes('Open-Meteo'));
        check(document.getElementById('todayPageBody').contains(document.getElementById('todaySummary')),'today accessible as page');
        document.getElementById('btnChat').click();
        check(!document.getElementById('main').hidden,'returned to chat');
        check(document.getElementById('todayDock').contains(document.getElementById('todaySummary')),'summary returned to right rail');
        check(document.documentElement.scrollWidth<=innerWidth+1,'no overflow after navigation');
        if('CAPTURE_PAGE'==='interaction'){
          const originalFetch=window.fetch.bind(window);let release;
          window.fetch=(url,opts)=>String(url)==='/api/chat'?new Promise(resolve=>release=()=>resolve(new Response(JSON.stringify({status:'chat',thread_id:'test-thread',data:{messages:[{role:'assistant',content:'界面测试回复已到达。'}]}}),{status:200,headers:{'Content-Type':'application/json'}}))):originalFetch(url,opts);
          const input=document.getElementById('composerInput');input.value='界面测试消息';input.dispatchEvent(new Event('input',{bubbles:true}));
          document.getElementById('composer').requestSubmit();await until(()=>release);
          document.getElementById('btnTodos').click();await until(()=>document.getElementById('todosPanel').open);
          release();await until(()=>!document.getElementById('main').hidden&&document.getElementById('log').textContent.includes('界面测试回复已到达'));
          let releaseMemory;
          window.fetch=(url,opts)=>String(url).includes('/card')?new Promise(resolve=>releaseMemory=()=>resolve(new Response(JSON.stringify({data:{facts:[],episodes:[]}}),{status:200,headers:{'Content-Type':'application/json'}}))):originalFetch(url,opts);
          document.getElementById('btnMemory').click();await until(()=>releaseMemory);
          document.getElementById('btnWorklog').click();await until(()=>document.getElementById('worklogPanel').open);
          releaseMemory();await until(()=>!document.getElementById('main').hidden&&document.querySelector('.card-memory'));
        }
        if('CAPTURE_PAGE'==='morning'){document.getElementById('btnMorning').click();await until(()=>document.getElementById('morningBody').textContent.includes('保存固定城市'));}
        if('CAPTURE_PAGE'==='todos'){document.getElementById('btnTodos').click();await until(()=>document.getElementById('todosBody').textContent.includes('保存待办'));}
        const result=document.createElement('pre');result.id='workspaceResult';result.textContent='PASS workspace native navigation '+innerWidth;result.hidden=true;document.body.append(result);if(parent!==window)parent.postMessage(result.textContent,'*');
      }catch(error){const result=document.createElement('pre');result.id='workspaceResult';result.textContent='FAIL '+error.stack;document.body.append(result);if(parent!==window)parent.postMessage(result.textContent,'*');}
    });
    </script>
    '''
    scripts=scripts.replace('CAPTURE_PAGE',capture)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):self.do_GET()
        def do_GET(self):
            path=self.path.split('?')[0]
            payload=None
            if path=='/api/session':payload={'data':{'user_id':'workspace-test'}}
            elif path in ('/api/health','/health'):payload={'llm':'mock','proactive':{'enabled':True}}
            elif path=='/api/capabilities':payload={'personal_assistant':{'scheduler':'仅晨报和日报','server_time':'测试时间','model':'离线测试','channels':['网页'],'features':[]}}
            elif path=='/api/morning/settings':payload={'data':{'city':'太原市','region':'山西省','version':0}}
            elif path=='/api/morning/weather':payload={'data':{'city':{'city':'太原市'},'weather':{'status':'ok','city':'太原','weather':'晴','current':{'temperature_2m':5,'apparent_temperature':3},'data_time':'2026-12-10T00:00:00+00:00'}}}
            elif path=='/api/schedules':payload={'data':{'schedules':[],'stats':{'run_count':0,'success_count':0,'fail_count':0}}}
            elif path in ('/api/todos','/api/morning/briefs','/api/worklog/entries','/api/worklog/reports','/api/execution-status'):payload={'data':[]}
            elif path.startswith('/api/profile'):payload={'data':{'profile':{}}}
            elif path.startswith('/api/'):payload={'data':{'items':[],'events':[],'secrets':[]}}
            if payload is not None:
                body=json.dumps(payload).encode();content_type='application/json'
            elif path=='/fixture':
                body=(f'<html><body style="margin:0"><iframe id="fixture" src="/" style="display:block;border:0;width:{width}px;height:{height}px"></iframe><script>onmessage=e=>{{if(e.source!==document.getElementById("fixture").contentWindow)return;const p=document.createElement("pre");p.id="workspaceResult";p.hidden=true;p.textContent=e.data;document.body.append(p);}}</script></body></html>').encode();content_type='text/html'
            elif path=='/':body=(ROOT/'static/index.html').read_text().replace('__APP_VERSION__','test').replace('</body>',scripts+'</body>').encode();content_type='text/html'
            elif path.startswith('/static/'):
                target=ROOT/path.lstrip('/')
                if not target.exists():self.send_error(404);return
                body=target.read_bytes()
                if target.suffix in ('.js','.css'):body=body.replace(b'__APP_VERSION__',b'test')
                content_type={'.js':'text/javascript','.css':'text/css','.woff2':'font/woff2'}.get(target.suffix,'application/octet-stream')
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    screenshot=Path('/private/tmp')/(f'shaoban-workspace-{width}'+('' if capture=='chat' else '-'+capture)+'.png')
    try:
        result=subprocess.run([browser,'--headless','--no-sandbox','--disable-gpu','--disable-background-networking','--no-first-run','--no-proxy-server',f'--user-data-dir={tmp_path / "chrome"}',f'--window-size={width},{height}','--hide-scrollbars','--virtual-time-budget=8000',f'--screenshot={screenshot}','--dump-dom',f'http://127.0.0.1:{server.server_port}/'+('fixture' if width<500 else '')],capture_output=True,text=True,timeout=45)
        assert result.returncode==0,result.stderr[-1500:]
        assert f'PASS workspace native navigation {width}' in result.stdout,re.search(r'<pre id="workspaceResult".*?</pre>',result.stdout,re.S)[0] if 'workspaceResult' in result.stdout else result.stdout[-1600:]
    finally:
        server.shutdown();server.server_close();thread.join(timeout=2)


def test_async_conversation_outcomes_reveal_chat():
    result=subprocess.run(['node','tests/unit/workspace_flows_ui.mjs'],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stdout+result.stderr
