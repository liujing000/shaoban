"""Conservative Chinese time resolution. Ambiguity never becomes a deadline."""
import re
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo


def number(text):
    if text.isdigit():
        return int(text)
    digits = dict(zip('零一二三四五六七八九', range(10))) | {'两': 2}
    if '十' in text:
        a, b = text.split('十', 1)
        return digits.get(a, 1) * 10 + digits.get(b, 0)
    return digits.get(text, -1)



def _normalize(text):
    text=text.strip().replace('：', ':').replace('明早', '明天早上').replace('明晚', '明天晚上')
    return re.sub(r'早晨|清晨|早间', '早上', text)


def _date_value(token, local):
    absolute=re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})',token)
    chinese=re.fullmatch(r'(?:(\d{4}|明|去)年)?(\d{1,2})月(\d{1,2})[日号]',token)
    week=re.fullmatch(r'(下下|下|本|这)?(?:周|星期)([一二三四五六日天])',token)
    if absolute:return date(*map(int,absolute.groups()))
    if chinese:
        year=local.year+{'明':1,'去':-1}.get(chinese[1],0) if chinese[1] in (None,'明','去') else int(chinese[1])
        return date(year,int(chinese[2]),int(chinese[3]))
    if week:
        return local.date()-timedelta(days=local.weekday())+timedelta(days='一二三四五六日'.index(week[2].replace('天','日'))+{'下':7,'下下':14}.get(week[1],0))
    return local.date()+timedelta(days={'今天':0,'明天':1,'后天':2,'大后天':3}[token])


def _unique_dates(text, local=None):
    values={}
    for token in re.findall(_DATE,text):
        try:key=_date_value(token,local) if local else token
        except (ValueError,KeyError):key=('invalid',token)
        values.setdefault(key,token)
    return list(values.values())


_PERIOD=r'上午|下午|晚上|早上|中午|傍晚|凌晨'

def _unique_clocks(text):
    """Deduplicate equivalent clocks, retaining an explicitly stated period."""
    category=lambda p:'am' if p in ('上午','早上','凌晨') else 'pm' if p in ('下午','晚上','傍晚') else 'noon'
    periods={category(p) for p in re.findall(_PERIOD,text)}
    inherited=next(iter(periods)) if len(periods)==1 else None
    values={}
    for token in re.findall(_CLOCK,text):
        token=token.strip()
        explicit=re.match(_PERIOD,token)
        colon=re.search(r'(\d{1,2}):(\d{2})',token)
        period=category(explicit[0]) if explicit else None if colon else inherited
        spoken=re.search(r'([零一二两三四五六七八九十\d]+)点(?:(半|一刻|三刻)|([零一二两三四五六七八九十\d]+)分?)?',token)
        hour=int(colon[1]) if colon else number(spoken[1])
        minute=int(colon[2]) if colon else {'半':30,'一刻':15,'三刻':45}.get(spoken[2],number(spoken[3]) if spoken[3] else 0)
        if period=='am' and hour>12 or period=='pm' and hour==0 or period=='noon' and hour not in (11,12,13,1):
            key=('invalid',token)
        else:
            resolved_hour=hour+12 if period=='pm' and hour<12 or period=='noon' and hour<11 else 0 if period=='am' and hour==12 else hour
            key=(resolved_hour,minute)
        if not explicit and period:
            token={'am':'早上','pm':'下午','noon':'中午'}[period]+token
        if colon:values[key]=token  # Explicit 24-hour notation is stronger than an unqualified spoken clock.
        else:values.setdefault(key,token)
    return list(values.values())

_AWARE=re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})')

def _aware_values(text):
    return list(dict.fromkeys(datetime.fromisoformat(token.replace('Z','+00:00')) for token in _AWARE.findall(text)))


def resolve_time(text, *, at=None, tz='Asia/Shanghai', require_clock=True):
    zone = ZoneInfo(tz)
    now = (at or datetime.now(timezone.utc)).astimezone(zone)
    question = lambda s: {'status': 'needs_clarification', 'question': s}
    text = _normalize(text)
    try:
        aware=_aware_values(text)
        target=aware[0].astimezone(zone) if aware else None
        remaining=_AWARE.sub('',text) if aware else text
        if len(aware)>1:
            return question('请选定一个具体日期和时间。')
        if target:
            if _unique_clocks(remaining) or any(_date_value(token,now)!=target.date() for token in _unique_dates(remaining,now)):
                return question('请选定一个具体日期和时间。')
        elif len(_unique_dates(text,now))>1 or len(_unique_clocks(text))>1:
            return question('请选定一个具体日期和时间。')
    except ValueError:
        return {'status':'invalid','question':'日期或时区偏移无效，请核对。'}
    relative = re.search(r'(半|[零一二两三四五六七八九十\d]+)(分钟|小时)后', text)
    if target and relative:
        return question('请选定一个具体日期和时间。')
    if relative:
        amount = .5 if relative[1] == '半' else number(relative[1])
        target = (now.astimezone(timezone.utc) + timedelta(minutes=amount * (60 if relative[2] == '小时' else 1))).astimezone(zone)
    day = now.date()
    dated = False
    try:
        absolute = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', text)
        chinese = re.search(r'(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]', text)
        week = re.search(r'(下下|下|本|这)?(?:周|星期)([一二三四五六日天])', text)
        if absolute:
            day = date(*map(int, absolute.groups())); dated = True
        elif chinese:
            day = date(int(chinese[1] or (now.year + (1 if '明年' in text else -1 if '去年' in text else 0))), int(chinese[2]), int(chinese[3])); dated = True
        elif week:
            offset = {'下': 7, '下下': 14}.get(week[1], 0)
            day = day - timedelta(days=day.weekday()) + timedelta(days='一二三四五六日'.index(week[2].replace('天', '日')) + offset); dated = True
        else:
            for token, offset in [('大后天', 3), ('后天', 2), ('明天', 1), ('今天', 0)]:
                if token in text:
                    day += timedelta(days=offset); dated = True; break
    except ValueError:
        return {'status': 'invalid', 'question': '这个日期不存在，请核对年月日。'}
    if target is None:
        clocks = _unique_clocks(text)
        primary_clock=clocks[0] if clocks else ''
        clock = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?!\d)', primary_clock)
        spoken = re.search(r'([零一二两三四五六七八九十\d]+)点(?:(半|一刻|三刻)|([零一二两三四五六七八九十\d]+)分?)?', primary_clock)
        if not clock and not spoken:
            if dated and not require_clock and not re.search(r'上午|下午|晚上|早上|中午|傍晚|凌晨|点|:',text):
                if day < now.date():
                    return question('这个日期已过，请确认新的截止日期。')
                return {'status': 'date_only', 'date': day.isoformat(), 'display': f'{day.isoformat()}（仅日期）'}
            return question('请补充具体日期和钟点，例如明天下午三点。')
        hour = int(clock[1]) if clock else number(spoken[1])
        minute = int(clock[2]) if clock else {'半': 30, '一刻': 15, '三刻': 45}.get(spoken[2], number(spoken[3]) if spoken[3] else 0)
        afternoon = any(s in primary_clock for s in ('下午', '晚上', '傍晚'))
        morning = any(s in primary_clock for s in ('上午', '早上', '凌晨'))
        noon = '中午' in primary_clock
        if not clock and 1 <= hour <= 12 and not (afternoon or morning or noon):
            return question('你说的是上午还是下午？请补充时段。')
        if ((morning and hour > 12) or (afternoon and hour == 0) or (noon and hour not in (11,12,13,1))):
            return question('时段和钟点不一致，请确认上午或下午的具体时间。')
        if afternoon and hour < 12:
            hour += 12
        if noon and hour < 11:
            hour += 12
        if morning and hour == 12:
            hour = 0
        try:
            naive = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute)
        except ValueError:
            return {'status': 'invalid', 'question': '钟点无效，请核对小时和分钟。'}
        target = naive.replace(tzinfo=zone)
        if target.utcoffset() != target.replace(fold=1).utcoffset() or target.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != naive:
            return question('这个本地时间处于夏令时切换，请指定没有歧义的时间。')
    if target <= now:
        return question('这个时间已过，请确认新的日期和钟点，我不会自动改成明天。')
    label = '北京时间（UTC+8）' if tz == 'Asia/Shanghai' else tz
    return {'status': 'ok', 'value': target.isoformat(), 'date': target.date().isoformat(),
            'display': f'{target:%Y年%m月%d日 %H:%M} · {label}'}


_DATE = r'\d{4}-\d{1,2}-\d{1,2}|(?:(?:\d{4}|明|去)年)?\d{1,2}月\d{1,2}[日号]|大后天|后天|明天|今天|(?:下下|下|本|这)?(?:周|星期)[一二三四五六日天]'
_CLOCK = r'(?:上午|下午|晚上|早上|中午|傍晚|凌晨)?\s*(?:\d{1,2}:\d{2}|[零一二两三四五六七八九十\d]+点(?:(?:半|一刻|三刻)|[零一二两三四五六七八九十\d]+分?)?)'


def merge_time_evidence(turns, tz='Asia/Shanghai'):
    """Newest explicit date/clock wins; original relative dates keep their anchor."""
    day = clock = ''
    precise = None
    for turn in turns:
        original = turn.get('content','') if isinstance(turn,dict) else turn
        anchor = turn.get('at') if isinstance(turn,dict) else None
        text = _normalize(original)
        try:aware=_aware_values(text)
        except ValueError:
            day,clock,precise='或','',None
            continue
        if aware:
            local=aware[0].astimezone(ZoneInfo(tz))
            remaining=_AWARE.sub('',text)
            reference=datetime.fromisoformat(anchor).astimezone(ZoneInfo(tz)) if anchor else datetime.now(ZoneInfo(tz))
            try:conflicting_date=any(_date_value(token,reference)!=local.date() for token in _unique_dates(remaining,reference))
            except ValueError:conflicting_date=True
            if len(aware)>1 or _unique_clocks(remaining) or conflicting_date:
                day,clock,precise='或','',None
            else:
                day,clock=local.date().isoformat(),local.strftime('%H:%M')
                precise=local.isoformat()
            continue
        dates = _unique_dates(text,datetime.fromisoformat(anchor).astimezone(ZoneInfo(tz)) if anchor else None)
        clocks = _unique_clocks(text)
        relative = re.search(r'(?:半|[零一二两三四五六七八九十\d]+)(?:分钟|小时)后', text)
        if dates or clocks or relative:precise=None
        if relative:
            day, clock = '', relative[0]
            if anchor:
                resolved = resolve_time(clock, at=datetime.fromisoformat(anchor),tz=tz)
                if resolved['status'] == 'ok':
                    day, clock = resolved['value'][:10], resolved['value'][11:16]
        if dates:
            day = dates[0] if len(dates)==1 else '或'
            if anchor and len(dates)==1:
                resolved = resolve_time(day,at=datetime.fromisoformat(anchor),require_clock=False,tz=tz)
                if resolved['status']=='date_only': day=resolved['date']
        if clocks:
            clock = clocks[0] if len(clocks)==1 else '或'
        elif re.search(r'上午|下午|晚上|早上|中午|傍晚|凌晨', text) and clock:
            precise=None
            period = re.search(r'上午|下午|晚上|早上|中午|傍晚|凌晨', text)[0]
            clock = re.sub(r'^(?:上午|下午|晚上|早上|中午|傍晚|凌晨)?\s*', period, clock)
    if day=='或' or clock=='或':return '或'
    return precise or day + ' ' + clock
