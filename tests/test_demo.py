import sqlite3
import pytest
from app import create_app
from test_ai_auth import token

@pytest.fixture
def app(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'private.db'),
        'DEMO_DATABASE_DIR': str(tmp_path / 'demos'), 'SECRET_KEY': 'test-only',
        'OPENAI_API_KEY': 'unused-test-value', 'RATELIMIT_ENABLED': False})
    with sqlite3.connect(app.config['DATABASE']) as db:
        db.execute("INSERT INTO tickets (title,requester,category,priority,status,description,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                   ('PRIVATE RECORD','Private','Other','Low','Open','Private description','2026','2026'))
    return app

def start(client):
    csrf=token(client.get('/login'))
    assert client.post('/demo', data={'csrf_token': csrf}).status_code == 302

def test_demo_isolation_and_simulated_ai(app, monkeypatch):
    def forbidden(*args, **kwargs): raise AssertionError('Demo called OpenAI')
    monkeypatch.setattr('app.analyze_ticket', forbidden)
    a=app.test_client(); b=app.test_client()
    assert a.post('/demo').status_code == 400
    start(a); start(b)
    assert b'Demo Mode' in a.get('/').data
    assert b'PRIVATE RECORD' not in a.get('/tickets').data
    assert b'Laptop will not power on' in a.get('/tickets').data
    csrf=token(a.get('/tickets/1'))
    response=a.post('/tickets/1/ai/analyze', headers={'X-CSRFToken':csrf})
    assert response.status_code == 200 and response.json['simulated'] is True
    assert response.json['suggestion']['steps']
    payload={'csrf_token':csrf, 'title':'DEMO CHANGE', 'requester':'Fictional', 'category':'Hardware', 'priority':'Low', 'status':'Resolved', 'description':'Only in this session'}
    assert a.post('/tickets/1/edit', data=payload).status_code == 302
    assert b'DEMO CHANGE' in a.get('/tickets/1').data
    assert b'DEMO CHANGE' not in b.get('/tickets/1').data
    assert a.post('/tickets/2/delete', data={'csrf_token':csrf}).status_code == 302
    assert b'VPN disconnects' in b.get('/tickets/2').data
    with sqlite3.connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT title FROM tickets').fetchall() == [('PRIVATE RECORD',)]
    a.post('/logout', data={'csrf_token':csrf})
    assert a.get('/tickets').status_code == 302
    assert len(list(__import__('pathlib').Path(app.config['DEMO_DATABASE_DIR']).glob('*.db'))) == 1

def test_demo_never_falls_back_to_private_database(app):
    client=app.test_client(); start(client)
    with client.session_transaction() as session: session['demo_id']='0'*48
    assert client.get('/tickets').status_code == 410
    with client.session_transaction() as session: session['demo_id']='../../private'
    assert client.get('/tickets').status_code == 403

def test_demo_german_and_fresh_session(app):
    client=app.test_client(); client.get('/language/de'); start(client)
    assert 'Demo-Modus'.encode() in client.get('/').data
    csrf=token(client.get('/tickets/1'))
    result=client.post('/tickets/1/ai/analyze', headers={'X-CSRFToken':csrf}).json
    assert result['simulated'] and result['suggestion']['summary'].startswith('Simulierte')
    assert client.get('/tickets/1').status_code == 200

def test_rotated_demo_password_invalidates_existing_login(app):
    import hashlib
    import secrets
    from werkzeug.security import generate_password_hash
    with sqlite3.connect(app.config['DATABASE']) as db:
        old_hash=generate_password_hash(secrets.token_urlsafe(24))
        db.execute('INSERT INTO users (username,password_hash) VALUES (?,?)', ('demo',old_hash))
        user_id=db.execute('SELECT id FROM users WHERE username=?',('demo',)).fetchone()[0]
    client=app.test_client()
    with client.session_transaction() as session:
        session['user_id']=user_id
        session['auth_stamp']=hashlib.sha256(old_hash.encode()).hexdigest()
    assert client.get('/tickets').status_code == 200
    with sqlite3.connect(app.config['DATABASE']) as db:
        db.execute('UPDATE users SET password_hash=? WHERE id=?',(generate_password_hash(secrets.token_urlsafe(24)),user_id))
    assert client.get('/tickets').status_code == 302
