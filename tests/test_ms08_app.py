# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""Tests for Compliance Reminder Platform (J1K-MS-CRP-008)"""
import sys, os, pytest
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

@pytest.fixture
def app():
    import sys as _sys
    _sys.modules.pop('app', None)
    os.environ['DATABASE_URL'] = 'sqlite://'
    from app import create_app, db
    application = create_app(testing=True)
    with application.app_context(): db.create_all(); yield application; db.drop_all()

@pytest.fixture
def client(app): return app.test_client()

@pytest.fixture
def auth_client(app, client):
    from app import db, User
    with app.app_context(): u=User(username='admin',email='admin@test.com'); u.set_password('pass123'); db.session.add(u); db.session.commit()
    client.post('/login', data={'username':'admin','password':'pass123'}); return client

def test_app_creates(app): assert app is not None
def test_db_init(app):
    from app import User
    with app.app_context(): assert User.query.count() == 0
def test_login_200(client, app):
    from app import db, User
    with app.app_context(): u=User(username='a',email='a@a.com'); u.set_password('p'); db.session.add(u); db.session.commit()
    assert client.get('/login').status_code == 200
def test_setup_200(client): assert client.get('/setup').status_code == 200
def test_first_run_redirect(client):
    r=client.get('/', follow_redirects=False); assert r.status_code in (301,302) and b'setup' in r.headers.get('Location','').encode()
def test_create_admin(client, app):
    client.post('/setup', data={'username':'admin','email':'a@a.com','password':'password123','confirm_password':'password123'}, follow_redirects=True)
    from app import User
    with app.app_context(): assert User.query.count() == 1
def test_authenticate(client, app):
    from app import db, User
    with app.app_context(): u=User(username='admin',email='admin@test.com'); u.set_password('pass'); db.session.add(u); db.session.commit()
    assert client.post('/login', data={'username':'admin','password':'pass'}, follow_redirects=True).status_code == 200
def test_dashboard_requires_auth(client): assert client.get('/', follow_redirects=False).status_code in (301,302)
def test_add_item(auth_client, app):
    tomorrow=(date.today()+timedelta(days=1)).isoformat()
    auth_client.post('/items', data={'title':'GDPR Review','description':'','category':'privacy','due_date':tomorrow}, follow_redirects=True)
    from app import ComplianceItem
    with app.app_context(): assert ComplianceItem.query.filter_by(title='GDPR Review').count() == 1
def test_schedule_created(auth_client, app):
    tomorrow=(date.today()+timedelta(days=1)).isoformat()
    auth_client.post('/items', data={'title':'SOC2','due_date':tomorrow}, follow_redirects=True)
    from app import Schedule
    with app.app_context(): assert Schedule.query.count() == 1
def test_complete_item(auth_client, app):
    from app import db, ComplianceItem
    with app.app_context(): item=ComplianceItem(title='Fire Drill',owner_id=1); db.session.add(item); db.session.commit(); iid=item.id
    auth_client.post(f'/items/{iid}/complete', data={'notes':'Done','evidence_note':'Photo'}, follow_redirects=True)
    from app import Completion
    with app.app_context(): assert Completion.query.filter_by(item_id=iid).count() == 1
def test_overdue_detection(app):
    from app import db, ComplianceItem, Schedule
    with app.app_context():
        item=ComplianceItem(title='Overdue'); db.session.add(item); db.session.commit()
        past=date.today()-timedelta(days=5); db.session.add(Schedule(item_id=item.id,due_date=past)); db.session.commit()
        assert Schedule.query.filter(Schedule.due_date < date.today()).count() >= 1
def test_report_route(auth_client): assert auth_client.get('/report').status_code == 200
def test_data_persists(app):
    from app import db, ComplianceItem
    with app.app_context(): i=ComplianceItem(title='P'); db.session.add(i); db.session.commit(); iid=i.id
    with app.app_context(): assert db.session.get(ComplianceItem, iid).title == 'P'
# Copyright © 2026 Devin B. Royal. All Rights Reserved.
