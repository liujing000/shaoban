import json
import httpx
import pytest
from app.crawl import http as crawl_http
from app.crawl.errors import CrawlError

@pytest.fixture
def public_dns(monkeypatch):
    monkeypatch.setenv('CRAWL_DNS_MODE','public_https')
    calls=[]
    def install(answer):
        client=httpx.Client
        def handler(request):
            calls.append(request)
            assert request.url.host=='1.1.1.1' and request.url.path=='/dns-query'
            assert request.url.params['name']=='public.example'
            assert 'authorization' not in request.headers and 'cookie' not in request.headers
            return httpx.Response(200,json=answer)
        monkeypatch.setattr(crawl_http,'DNS_CLIENT_FACTORY',lambda **kw:client(transport=httpx.MockTransport(handler),**kw))
        return calls
    return install


def test_public_https_dns_pins_verified_public_answer_and_only_sends_hostname(public_dns):
    calls=public_dns({'Status':0,'Answer':[{'type':1,'data':'93.184.216.34'}]})
    assert crawl_http.resolve_public('https://public.example/private-path?token=not-sent')=='93.184.216.34'
    assert len(calls)==2
    assert all('private-path' not in str(request.url) and 'not-sent' not in str(request.url) for request in calls)

@pytest.mark.parametrize('answer',[
    {'Status':0,'Answer':[{'type':1,'data':'198.18.0.1'}]},
    {'Status':0,'Answer':[{'type':1,'data':'93.184.216.34'},{'type':1,'data':'127.0.0.1'}]},
    {'Status':0,'Answer':[{'type':28,'data':'::1'}]},
    {'Status':0,'Answer':[]},{'Status':3},
    {'Status':0,'Answer':[{'type':1,'data':'not-an-ip'}]},
])
def test_public_resolver_never_permits_nonpublic_or_missing_answers(public_dns,answer):
    public_dns(answer)
    with pytest.raises(CrawlError):crawl_http.resolve_public('https://public.example')


def test_private_literals_blocked_before_public_resolver(monkeypatch):
    monkeypatch.setenv('CRAWL_DNS_MODE','public_https')
    for url in ('http://localhost','http://127.0.0.1','http://10.0.0.1','http://[::1]'):
        with pytest.raises(CrawlError):crawl_http.resolve_public(url)


@pytest.mark.parametrize('response', [
    httpx.Response(302, headers={'location':'http://127.0.0.1'}),
    httpx.Response(200, content=b'not json'),
    httpx.Response(200, json=[]),
    httpx.Response(200, json={'Status':0, 'Answer':[{}]*65}),
    httpx.Response(200, json={'Status':0, 'Answer':[{'type':1,'data':'2606:4700:4700::1111'}]}),
    httpx.Response(200, content=b' '*70000),
    httpx.Response(200, json={'Status':0,'Answer':[{'type':1,'data':'93.184.216.34'},{'type':28,'data':'fc00::1'}]}),
])
def test_public_resolver_fails_closed_on_invalid_responses(monkeypatch,response):
    monkeypatch.setenv('CRAWL_DNS_MODE','public_https')
    client=httpx.Client
    monkeypatch.setattr(crawl_http,'DNS_CLIENT_FACTORY',lambda **kw:client(transport=httpx.MockTransport(lambda r:response),**kw))
    with pytest.raises(CrawlError):crawl_http.resolve_public('https://public.example')


def test_public_resolver_timeout_does_not_fall_back_to_system(monkeypatch):
    monkeypatch.setenv('CRAWL_DNS_MODE','public_https')
    client=httpx.Client
    def fail(request):raise httpx.ConnectTimeout('timeout')
    monkeypatch.setattr(crawl_http,'DNS_CLIENT_FACTORY',lambda **kw:client(transport=httpx.MockTransport(fail),**kw))
    monkeypatch.setattr(crawl_http.socket,'getaddrinfo',lambda *a,**kw:pytest.fail('No system fallback'))
    with pytest.raises(CrawlError):crawl_http.resolve_public('https://public.example')
