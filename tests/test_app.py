import sqlite3
import pytest
from app import create_app

@pytest.fixture
def app(tmp_path):
    return create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'test.db'), 'SECRET_KEY': 'test-only', 'WTF_CSRF_ENABLED': False, 'RATELIMIT_ENABLED': False})

@pytest.fixture
def client(app):
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["username"] = "tester"
    return client

def ticket(**changes):
    data = {'title':'VPN issue', 'requester':'Alex Doe', 'category':'Network', 'priority':'High', 'status':'Open', 'description':'VPN disconnects frequently.'}
    data.update(changes)
    return data

def test_seed_and_dashboard(app, client):
    runner = app.test_cli_runner()
    assert 'Added 15' in runner.invoke(args=['seed']).output
    assert 'already contains' in runner.invoke(args=['seed']).output
    response = client.get('/')
    assert response.status_code == 200
    assert b'15' in response.data
    with sqlite3.connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 15

def test_create_edit_detail_delete(client):
    assert client.post('/tickets/new', data=ticket()).status_code == 302
    assert b'VPN issue' in client.get('/tickets/1').data
    assert b'Check the connection' in client.get('/tickets/1').data
    assert client.post('/tickets/1/edit', data=ticket(title='VPN fixed', status='Resolved')).status_code == 302
    assert b'VPN fixed' in client.get('/tickets?status=Resolved').data
    assert b'VPN fixed' not in client.get('/tickets?status=Open').data
    assert client.post('/tickets/1/delete').status_code == 302
    assert client.get('/tickets/1').status_code == 404

def test_validation_and_search(client):
    response = client.post('/tickets/new', data=ticket(category='Invalid'))
    assert b'Please complete all fields' in response.data
    client.post('/tickets/new', data=ticket())
    client.post('/tickets/new', data=ticket(title='Printer jam', requester='Jamie', category='Hardware', priority='Low'))
    assert b'VPN issue' in client.get('/tickets?q=Alex&category=Network&priority=High').data
    assert b'Printer jam' not in client.get('/tickets?q=Alex&category=Network&priority=High').data
    assert client.post('/tickets/999/delete').status_code == 404

def test_german_interface(client):
    client.post('/tickets/new', data=ticket())
    client.get('/language/de')
    assert 'Übersicht'.encode() in client.get('/').data
    assert b'Netzwerk' in client.get('/tickets').data
    assert 'Verbindung prüfen'.encode() in client.get('/tickets/1').data
    assert client.get('/language/fr').status_code == 404


def test_dashboard_chart_data_reflects_tickets(client):
    client.post('/tickets/new', data=ticket())
    response = client.get('/')
    assert response.status_code == 200
    assert b'"statusValues": [1, 0, 0]' in response.data
    assert b'"categoryValues": [0, 0, 1, 0, 0, 0]' in response.data
    assert b'VPN issue' in response.data
