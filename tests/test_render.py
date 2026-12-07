import os
import time
import pytest
from app import create_app
from test_ai_auth import token

@pytest.fixture
def public_app(tmp_path):
    return create_app({'TESTING': True, 'PUBLIC_DEMO_ONLY': True, 'SECRET_KEY': 'public-test-only',
      'DATABASE': str(tmp_path / 'must-not-exist.db'), 'DEMO_DATABASE_DIR': str(tmp_path / 'demo'),
      'DEMO_MAX_SESSIONS': 2, 'DEMO_MAX_TICKETS': 16, 'DEMO_TTL_SECONDS': 60,
      'OPENAI_API_KEY': 'test-only', 'RATELIMIT_ENABLED': False})

def start(client):
    return client.post('/demo', data={'csrf_token': token(client.get('/login'))})

def test_public_mode_disables_private_access_and_openai(public_app, tmp_path, monkeypatch):
    client=public_app.test_client()
    assert client.get('/health').json == {'status':'ok'}
    assert not (tmp_path / 'must-not-exist.db').exists()
    login=client.get('/login')
    assert b'Try Demo' in login.data and b'name="password"' not in login.data
    csrf=token(login)
    assert client.post('/login', data={'csrf_token':csrf, 'username':'demo', 'password':'anything'}).status_code == 403
    with client.session_transaction() as session: session['user_id']=1
    assert client.get('/tickets').status_code == 302
    assert start(client).status_code == 302
    assert 'Secure' in client.get('/').headers.get('Set-Cookie','')
    monkeypatch.setattr('app.analyze_ticket', lambda *args: pytest.fail('OpenAI called'))
    csrf=token(client.get('/tickets/1'))
    assert client.post('/tickets/1/ai/analyze', headers={'X-CSRFToken':csrf}).json['simulated']
    assert not (tmp_path / 'must-not-exist.db').exists()
    assert public_app.config['OPENAI_API_KEY'] == '' and not public_app.debug

def test_capacity_expiry_cleanup_and_ticket_limit(public_app):
    a=public_app.test_client(); b=public_app.test_client(); c=public_app.test_client()
    assert start(a).status_code == 302
    assert start(b).status_code == 302
    assert start(c).status_code == 503
    csrf=token(a.get('/tickets/new'))
    ticket={'csrf_token':csrf,'title':'Fictional','requester':'Example','category':'Other','priority':'Low','status':'Open','description':'Example'}
    assert a.post('/tickets/new', data=ticket).status_code == 302
    assert a.post('/tickets/new', data=ticket).status_code == 429
    with a.session_transaction() as session: demo_id=session['demo_id']
    path=__import__('pathlib').Path(public_app.config['DEMO_DATABASE_DIR']) / (demo_id + '.db')
    os.utime(path, (time.time()-61, time.time()-61))
    assert a.get('/tickets').status_code == 410
    assert not path.exists()
    assert start(c).status_code == 302

def test_public_secret_required(monkeypatch, tmp_path):
    monkeypatch.delenv('SECRET_KEY', raising=False)
    with pytest.raises(RuntimeError):
        create_app({'TESTING':True, 'PUBLIC_DEMO_ONLY':True, 'SECRET_KEY':'', 'DATABASE':str(tmp_path/'unused.db')})

def test_demo_creation_rate_limit(tmp_path):
    app=create_app({'TESTING':True, 'PUBLIC_DEMO_ONLY':True, 'SECRET_KEY':'test-only',
        'DATABASE':str(tmp_path/'unused.db'), 'DEMO_DATABASE_DIR':str(tmp_path/'demo'), 'RATELIMIT_ENABLED':True})
    client=app.test_client()
    assert [start(client).status_code for _ in range(4)] == [302,302,302,429]
