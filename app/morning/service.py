"""Facts-only morning brief. No IP lookup and no invented plans or forecasts."""
import uuid
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from app.data_access import NotFound
from app.data_access import morning as store
from app.agent.tool_registry import invoke_tool
from app.agent.harness.guardrails import guard_text
from app.worklog.service import clean
ZONE=ZoneInfo('Asia/Shanghai')
DEFAULTS={'city':'太原市','region':'山西省','country_code':'CN','location_id':0,'version':0}

def now():return datetime.now(timezone.utc)
def lookup_weather(**args):return invoke_tool('weather_lookup',args)
def settings(uid):return store.settings(uid) or dict(DEFAULTS)

def save_settings(uid,version,city,region='',country_code='',location_id=0):
    if type(version) is not int or version<0:raise ValueError('无效设置版本')
    city=clean(uid,city,'城市',100)
    region=clean(uid,region,'省份或地区',100) if region else ''
    out=lookup_weather(city=city,region=region,country_code=country_code,location_id=location_id)
    if out.get('status')=='ambiguous':return {'needs_selection':True,'candidates':out['candidates'],'version':version}
    if out.get('status')!='ok':raise ValueError('城市尚未核实，请补充省份，或稍后重试；原城市设置已保留')
    return store.save_settings(uid,version,{'city':out['city'],'region':out.get('region',''),'country_code':out.get('country_code',''),'location_id':out['location_id']})

class DayChanged(ValueError):
    pass


def public_brief(uid,row):
    row=dict(row)
    row['body']=guard_text(row['body'],user_id=uid,where='morning_read')
    sources={}
    for group,records in row['sources'].items():
        sources[group]=[{k:guard_text(v,user_id=uid,where='morning_source') if isinstance(v,str) else v for k,v in record.items()} for record in records]
    row['sources']=sources
    return row


def generate(uid,period_key='',_at=None):
    from app.todos import service as todos
    from app.worklog import service as worklog
    instant=_at or now();day=instant.astimezone(ZONE).date();day_text=day.isoformat()
    key=period_key or 'manual:'+uuid.uuid4().hex
    previous=store.get(uid,period_key=key)
    if previous:return public_brief(uid,previous)
    config=settings(uid)
    # Freeze only safe, owned source records, including IDs and versions.
    rows=todos.listing(uid,'open')
    today=[r for r in rows if r['due_date']==day_text]
    overdue=[r for r in rows if r['due_date'] and r['due_date']<day_text]
    plans=[r for r in worklog.entries(uid,(day-timedelta(days=1)).isoformat()) if r['category']=='plan']
    try:
        weather=lookup_weather(**{k:config[k] for k in ('city','region','country_code','location_id')})
    except Exception:
        weather={'status':'unavailable'}
    valid=weather.get('status')=='ok'
    lines=[f'每日晨间简报 · {day_text}',f'固定城市：{config["city"]} · {config["region"]}',f'生成时间：{instant.astimezone(ZONE):%Y年%m月%d日 %H:%M} · 北京时间','', '【当前天气】']
    if valid:
        values=weather['current'];stamp=datetime.fromisoformat(weather['data_time']).astimezone(ZONE)
        lines.extend([f"{weather['city']} · {weather['weather']} · 气温 {values['temperature_2m']:g}°C，体感 {values['apparent_temperature']:g}°C",f'数据时间：{stamp:%Y年%m月%d日 %H:%M} · 北京时间','来源：Open-Meteo（https://open-meteo.com/），当前天气模型数据，并非全天预报。'])
    else:
        lines.append('天气暂时不可用；请到晨报设置核对城市，其他内容已正常整理。')
        if weather.get('status')=='ambiguous':lines.append('存在同名地点，请在晨报设置补选城市。')
    lines.extend(['','【今天截止 · 待完成】'])
    lines.extend([f"- #{r['id']} {r['title']} · {r['deadline_display']}（v{r['version']}）" for r in today] or ['没有今天截止的未完成待办。'])
    lines.extend(['','【此前逾期 · 待完成】'])
    lines.extend([f"- #{r['id']} {r['title']} · {r['deadline_display']}（v{r['version']}）" for r in overdue] or ['没有此前逾期的未完成待办。'])
    lines.extend(['','【今日计划 · 来自昨日工作记录】'])
    lines.extend([f"- {r['project']}：{r['content']}（工作记录 #{r['id']}，v{r['version']}）" for r in plans] or ['昨日没有记录今日计划，待补充。'])
    lines.extend(['','以上是生成时的快照；最新待办状态请查看「待办」。无截止日期的事项不计入今日截止列表。'])
    if now().astimezone(ZONE).date()!=day:
        raise DayChanged('生成过程中已跨日，请重新生成今天的晨报')
    text=guard_text('\n'.join(lines),user_id=uid,where='morning_brief')
    today=[{k:r[k] for k in ('id','version','title','project','due_at','due_date','status')} for r in today]
    overdue=[{k:r[k] for k in ('id','version','title','project','due_at','due_date','status')} for r in overdue]
    plans=[{k:r[k] for k in ('id','version','project','content','work_date','category')} for r in plans]
    snapshot={'title':f'{day_text} 晨间简报','body':text,'partial':not valid,'city':config,'weather':weather,'sources':{'today':today,'overdue':overdue,'plans':plans}}
    snapshot=public_brief(uid,{'id':'','day':day_text,'created_at':instant.isoformat(),**snapshot})
    for key_name in ('id','day','created_at'):snapshot.pop(key_name)
    return public_brief(uid,store.save(uid,day_text,key,snapshot,instant.isoformat()))

def get_brief(uid,brief_id):
    row=store.get(uid,brief_id=brief_id)
    if row is None:raise NotFound()
    return public_brief(uid,row)

def history(uid):return store.history(uid)

def propose_schedule(uid):
    from app.agent.schedules import service
    existing=[s for s in service.list_schedules(uid,'morning_brief') if s['status']!='completed']
    if existing:return {'existing':existing[0]}
    return service.propose(uid,'create',{'name':'每日晨间简报','job_kind':'morning_brief','tz':'Asia/Shanghai','trigger':{'type':'cron','expr':'0 8 * * *'},'prompt_text':'按本人固定城市设置汇总当前天气、今日截止待办、此前逾期和昨日记录的今日计划','delivery':'in_app'})

def produce(schedule):
    instant=now()
    if not schedule.get('_manual') and schedule.get('next_run_at'):
        occurrence=datetime.fromisoformat(schedule['next_run_at'])
        if occurrence.tzinfo is None:occurrence=occurrence.replace(tzinfo=timezone.utc)
        if occurrence.astimezone(ZONE).date()!=instant.astimezone(ZONE).date():return {'skipped':'stale_morning'}
    day=instant.astimezone(ZONE).date().isoformat()
    try:
        row=generate(schedule['user_id'],period_key='automatic:'+day if not schedule.get('_manual') else '',_at=instant)
    except DayChanged:
        return {'skipped':'stale_morning'}
    return {'title':'晨间简报已生成','body':'固定城市天气、今日待办、逾期与计划已整理。请点「查看晨间简报」。'+(' 天气暂时不可用。' if row['partial'] else ''),'payload':{'morning_brief_id':row['id']},'detail':{'morning_brief_id':row['id'],'partial':row['partial']}}


def current_weather(uid):
    config=settings(uid)
    try: weather=lookup_weather(**{k:config[k] for k in ('city','region','country_code','location_id')})
    except Exception: weather={'status':'unavailable'}
    return {'city':config,'weather':weather}
