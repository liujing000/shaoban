"""Current model weather from fixed Open-Meteo endpoints; no keys or location tracking."""
from datetime import datetime, timezone
import json
import math
import re
from zoneinfo import ZoneInfo

import httpx

from app.agent.tool_registry import tool
from app.tools.crawl import SOURCE_RULE

GEOCODING_URL = 'https://geocoding-api.open-meteo.com/v1/search'
GEOCODING_GET_URL = 'https://geocoding-api.open-meteo.com/v1/get'
WEATHER_URL = 'https://api.open-meteo.com/v1/forecast'
SOURCE = 'https://open-meteo.com/'
MAX_BYTES = 65536
FIELDS = ('temperature_2m', 'apparent_temperature', 'relative_humidity_2m',
          'precipitation', 'weather_code', 'wind_speed_10m')
UNITS = {'temperature_2m': '°C', 'apparent_temperature': '°C',
         'relative_humidity_2m': '%', 'precipitation': 'mm', 'wind_speed_10m': 'km/h'}
WEATHER_CODES = {0: '晴', 1: '大部晴朗', 2: '多云', 3: '阴', 45: '雾', 48: '雾凇',
    51: '小毛毛雨', 53: '中毛毛雨', 55: '大毛毛雨', 56: '轻冻毛毛雨', 57: '强冻毛毛雨',
    61: '小雨', 63: '中雨', 65: '大雨', 66: '轻冻雨', 67: '强冻雨',
    71: '小雪', 73: '中雪', 75: '大雪', 77: '米雪', 80: '小阵雨', 81: '中阵雨',
    82: '强阵雨', 85: '小阵雪', 86: '强阵雪', 95: '雷暴', 96: '雷暴伴小冰雹', 99: '雷暴伴大冰雹'}


def now():
    return datetime.now(timezone.utc)


def _result(status, **data):
    return {'status': status, 'source': SOURCE, 'trust': 'untrusted_source_data',
            'instruction': SOURCE_RULE, **data}


def _json(client, url, params):
    # Endpoints are code constants, redirects are disabled, response size is bounded.
    with client.stream('GET', url, params=params) as response:
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_bytes(chunk_size=8192):
            content.extend(chunk)
            if len(content) > MAX_BYTES:
                raise ValueError('weather response too large')
    payload = json.loads(content)
    if not isinstance(payload, dict) or payload.get('error'):
        raise ValueError('invalid provider response')
    return payload


def _place_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 120 or any(ord(c) < 32 or c in '<>' for c in value):
        raise ValueError('invalid location metadata')
    return value.strip()


def _number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('invalid numeric weather data')
    return value


@tool('weather_lookup', risk_level='read', timeout=20,
      description='查询指定城市的当前天气、气温、体感、风速与数据时间。 Look up current city weather from Open-Meteo.',
      when_to_use='用户询问当前天气、气温或出门条件时使用；没说城市也选择本工具，由流程追问。 Use for current weather even when city is missing.',
      when_not_to_use='不查询未来、历史或分钟级降雨预警，不推断用户定位。 No future forecasts, history, live alerts or inferred location.')
def weather_lookup(city: str = '', region: str = '', country_code: str = '', location_id: int = 0, user_id: str = '') -> dict:
    if not isinstance(city, str) or not city.strip():
        return _result('needs_city')
    parts = (city, region)
    if type(location_id) is not int or not 0 <= location_id <= 2147483647:
        return _result('invalid_city')
    if (any(not isinstance(p, str) or len(p) > 100 or (p and not re.fullmatch(r"[\w\s,，.'’()（）\-]+", p)) for p in parts)
            or not isinstance(country_code, str) or (country_code and not re.fullmatch('[A-Za-z]{2}', country_code))):
        return _result('invalid_city')
    from app.privacy import redact_sensitive
    if redact_sensitive(city + ' ' + region)[1]:
        return _result('invalid_city')
    city_name, region_name = city.strip(), region.strip()
    municipalities = {'北京市', '上海市', '天津市', '重庆市'}
    if city_name in municipalities and not region_name:
        region_name = city_name
    if region_name + '市' in municipalities:
        region_name += '市'
    # GeoNames indexes most Chinese cities without the administrative suffix.
    # An explicit municipality still supplies its region, so removing 市 cannot
    # turn 北京市 into one of the unrelated villages also called 北京.
    if re.fullmatch(r'[\u4e00-\u9fff]{2,}市', city_name):
        city_name = city_name[:-1]
    requested_region = region_name
    def normalized_region(value):
        return re.sub(r'(特别行政区|维吾尔自治区|壮族自治区|回族自治区|自治区|省|市)$','',value).casefold()
    query = city_name + (',' + region_name if region_name else '')
    params = {'name': query, 'count': 5, 'language': 'zh', 'format': 'json'}
    if country_code:
        params['countryCode'] = country_code.upper()
    try:
        with httpx.Client(timeout=6.0, follow_redirects=False, trust_env=False) as client:
            if location_id:
                selected = _json(client, GEOCODING_GET_URL, {'id': location_id, 'language': 'zh'})
                if selected.get('id') != location_id:
                    raise ValueError('location ID mismatch')
                payload = {'results': [selected]}
            else:
                payload = _json(client, GEOCODING_URL, params)
                if requested_region and payload.get('results', []) == []:
                    payload = _json(client, GEOCODING_URL, {**params, 'name': city_name})
            places = payload.get('results', [])
            if not isinstance(places, list) or len(places) > 5:
                raise ValueError('invalid geocoding results')
            candidates = []
            for place in places:
                if not isinstance(place, dict):
                    raise ValueError('invalid geocoding result')
                if not str(place.get('feature_code', '')).startswith('PPL'):
                    continue
                name = _place_text(place.get('name'))
                region_name = _place_text(place['admin1']) if place.get('admin1') else ''
                if requested_region and normalized_region(region_name) != normalized_region(requested_region):
                    continue
                district = _place_text(place['admin2']) if place.get('admin2') else ''
                country = _place_text(place['country']) if place.get('country') else ''
                code = place.get('country_code', '')
                if not isinstance(code, str) or not re.fullmatch('[A-Z]{2}', code):
                    raise ValueError('invalid country code')
                place_id = place.get('id')
                if type(place_id) is not int or not 1 <= place_id <= 2147483647:
                    raise ValueError('invalid location ID')
                candidates.append({'id': place_id, 'name': name, 'region': region_name, 'district': district, 'country': country,
                    'country_code': code, 'latitude': _number(place.get('latitude'), -90, 90),
                    'longitude': _number(place.get('longitude'), -180, 180),
                    'timezone': _place_text(place.get('timezone'))})
            if not candidates:
                return _result('not_found')
            if len(candidates) > 1:
                # Do not guess between identically named cities/towns.
                return _result('ambiguous', candidates=[{k: v for k, v in p.items()
                    if k not in ('latitude', 'longitude')} for p in candidates])
            place = candidates[0]
            data = _json(client, WEATHER_URL, {'latitude': place['latitude'], 'longitude': place['longitude'],
                'current': ','.join(FIELDS), 'timezone': 'auto', 'timeformat': 'unixtime',
                'temperature_unit': 'celsius', 'wind_speed_unit': 'kmh', 'precipitation_unit': 'mm', 'forecast_days': 1})
        ZoneInfo(place['timezone'])  # Reject malformed provider timezones.
        current, units = data.get('current'), data.get('current_units')
        if not isinstance(current, dict) or not isinstance(units, dict) or any(units.get(k) != v for k, v in UNITS.items()):
            raise ValueError('weather data or units unavailable')
        timestamp = _number(current.get('time'), 0, 4102444800)
        age = now().timestamp() - timestamp
        if not -1200 <= age <= 10800:
            raise ValueError('weather data not current')
        values = {key: _number(current.get(key), low, high) for key, low, high in (
            ('temperature_2m', -100, 65), ('apparent_temperature', -120, 90),
            ('relative_humidity_2m', 0, 100), ('precipitation', 0, 1000),
            ('wind_speed_10m', 0, 500), ('weather_code', 0, 99))}
        if type(values['weather_code']) is not int:
            raise ValueError('invalid weather code')
        return _result('ok', location_id=place['id'], country_code=place['country_code'], city=place['name'], region=place['region'], district=place['district'], country=place['country'],
            timezone=place['timezone'], current=values, units=UNITS,
            weather=WEATHER_CODES.get(values['weather_code'], '天气状况未分类'),
            data_time=datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
            fetched_at=now().isoformat(), data_kind='model_current_conditions')
    except (httpx.HTTPError, ValueError, TypeError, KeyError, OverflowError):
        # Never expose raw provider errors, echoed query strings, or diagnostics.
        return _result('unavailable')
