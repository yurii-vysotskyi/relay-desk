import re
from pathlib import Path
import pytest
from app import create_app

@pytest.fixture
def app(tmp_path):
    return create_app({'TESTING': True, 'PUBLIC_DEMO_ONLY': True, 'SECRET_KEY': 'stable-test-secret',
        'DATABASE': str(tmp_path / 'unused.db'), 'DEMO_DATABASE_DIR': str(tmp_path / 'demo'),
        'RATELIMIT_ENABLED': False, 'TRUST_RENDER_PROXY': True})

def csrf(response):
    return re.search(rb'name="csrf_token"[^>]*value="([^"]+)', response.data).group(1).decode()

def get(client, path):
    return client.get(path, base_url='https://demo.example')

def post(client, path, **kwargs):
    return client.post(path, base_url='https://demo.example', headers={'Referer':'https://demo.example/login'}, **kwargs)

def test_two_tabs_repeated_demo_logout_and_refresh(app):
    client=app.test_client()
    page1=get(client,'/login'); page2=get(client,'/login')
    token1, token2=csrf(page1), csrf(page2)
    assert post(client, '/demo', data={'csrf_token': token1}).status_code == 302
    with client.session_transaction(base_url="https://demo.example") as session: first=session['demo_id']
    assert post(client, '/demo', data={'csrf_token': token2}).status_code == 302
    with client.session_transaction(base_url="https://demo.example") as session: assert session['demo_id'] == first
    assert len(list(Path(app.config['DEMO_DATABASE_DIR']).glob('*.db'))) == 1
    dashboard=get(client, '/')
    assert dashboard.status_code == 200 and b'Demo Mode' in dashboard.data
    logout_token=csrf(dashboard)
    assert post(client, '/logout', data={'csrf_token':logout_token}).status_code == 302
    assert not list(Path(app.config['DEMO_DATABASE_DIR']).glob('*.db'))
    assert post(client, '/demo', data={'csrf_token':token2}).status_code == 302
    assert get(client,'/').status_code == 200
    assert get(client,'/').status_code == 200

def test_mismatched_and_missing_csrf_recover_without_mutation(app):
    client=app.test_client()
    valid=csrf(get(client,'/login'))
    bad=post(client,'/demo',data={'csrf_token':valid+'invalid'})
    assert bad.status_code == 400 and b'Return to sign in' in bad.data
    assert 'no-store' in bad.headers['Cache-Control'] and 'Cookie' in bad.headers['Vary']
    assert not list(Path(app.config['DEMO_DATABASE_DIR']).glob('*.db'))
    assert post(client,'/demo',data={'csrf_token':csrf(get(client,'/login'))}).status_code == 302
    missing=client.post('/tickets/1/ai/analyze',base_url='https://demo.example',headers={'Accept':'application/json','Referer':'https://demo.example/tickets/1'})
    assert missing.status_code == 400 and missing.json['code'] == 'csrf_error'
    assert 'try again' in missing.json['error']
    assert 'no-store' in missing.headers['Cache-Control']

def test_uncached_dynamic_and_https_proxy_cookie(app):
    client=app.test_client()
    headers={'X-Forwarded-Proto':'https'}
    login=client.get('/login',base_url='http://demo.example',headers=headers)
    assert 'no-store' in login.headers['Cache-Control'] and 'private' in login.headers['Cache-Control']
    assert login.headers['Pragma'] == 'no-cache' and 'Cookie' in login.headers['Vary']
    cookie=login.headers['Set-Cookie']
    assert all(flag in cookie for flag in ('Secure','HttpOnly','SameSite=Lax'))
    form_token=csrf(login)
    no_referer=client.post('/demo',base_url='http://demo.example',headers=headers,data={'csrf_token':form_token})
    assert no_referer.status_code == 400
    good=client.post('/demo',base_url='http://demo.example',headers={**headers,'Referer':'https://demo.example/login'},data={'csrf_token':form_token})
    assert good.status_code == 302
    assert 'no-store' in good.headers['Cache-Control']

def test_stable_key_survives_app_restart(app, tmp_path):
    one=app.test_client(); old=csrf(get(one,'/login'))
    cookie=one.get_cookie('session',domain='demo.example')
    restarted=create_app({'TESTING':True,'PUBLIC_DEMO_ONLY':True,'SECRET_KEY':'stable-test-secret',
        'DATABASE':str(tmp_path/'unused.db'),'DEMO_DATABASE_DIR':app.config['DEMO_DATABASE_DIR'], 'RATELIMIT_ENABLED':False})
    two=restarted.test_client(); two.set_cookie('session',cookie.value,domain='demo.example')
    assert post(two,'/demo',data={'csrf_token':old}).status_code == 302

def test_expired_csrf_token_recovery(app):
    client=app.test_client()
    stale=csrf(get(client,'/login'))
    app.config['WTF_CSRF_TIME_LIMIT']=-1
    expired=post(client,'/demo',data={'csrf_token':stale})
    assert expired.status_code == 400 and b'Return to sign in' in expired.data
    app.config['WTF_CSRF_TIME_LIMIT']=3600
    assert post(client,'/demo',data={'csrf_token':csrf(get(client,'/login'))}).status_code == 302

def test_json_mismatched_csrf_is_rejected_without_mutation(app):
    client=app.test_client()
    assert post(client,'/demo',data={'csrf_token':csrf(get(client,'/login'))}).status_code == 302
    response=client.post('/tickets/1/ai/analyze',base_url='https://demo.example',headers={'Accept':'application/json','X-CSRFToken':'invalid','Referer':'https://demo.example/tickets/1'})
    assert response.status_code == 400 and response.json['code'] == 'csrf_error'
    assert get(client,'/tickets/1').status_code == 200
