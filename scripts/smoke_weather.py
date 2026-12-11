"""Explicit live regression for city-less weather questions against a local server.

Run: .venv/bin/python scripts/smoke_weather.py --live
Uses only generic weather questions and public Beijing city names, in fresh sessions.
"""
import argparse

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='允许本地服务调用已配置模型和公开天气 API')
    parser.add_argument('--base-url', default='http://127.0.0.1:8787')
    args = parser.parse_args()
    if not args.live:
        parser.error('此验收会调用真实模型和天气接口，请显式传入 --live')
    for question in ('今天天气怎么样？', '今天天气怎么样?', '现在天气如何'):
        with httpx.Client(base_url=args.base_url, trust_env=False, timeout=120) as client:
            health = client.get('/health')
            health.raise_for_status()
            assert health.json().get('llm') == 'live', '需要已配置真实模型的本地服务'
            client.post('/api/session').raise_for_status()
            response = client.post('/api/chat', json={'message': question})
            response.raise_for_status()
            payload = response.json()
            text = '\n'.join(m.get('content', '') for m in payload.get('data', {}).get('messages', []))
            assert payload.get('status') == 'weather' and '城市' in text, text
            assert '查不到实时天气' not in text, text
            print(f'[PASS] {question} → 追问城市', flush=True)
            response = client.post('/api/chat', json={'thread_id': payload['thread_id'], 'message': '北京市'})
            response.raise_for_status()
            payload = response.json()
            text = '\n'.join(m.get('content', '') for m in payload.get('data', {}).get('messages', []))
            assert payload.get('status') == 'weather' and 'Open-Meteo' in text and '天气数据时间' in text, text
            print('[PASS] 补充北京市 → 天气、来源与数据时间', flush=True)
    print('LIVE WEATHER PASS')


if __name__ == '__main__':
    main()
