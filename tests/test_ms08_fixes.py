# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""Regression tests: CSRF, completed-not-overdue, recurrence, validation, attachments."""
import io
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture
def app():
    sys.modules.pop('app', None)
    os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
    from app import create_app, db
    application = create_app(testing=True)
    with application.app_context():
        db.create_all()
        yield application
        db.drop_all()


@pytest.fixture
def auth_client(app):
    from app import User, db
    with app.app_context():
        u = User(username='admin', email='admin@test.com')
        u.set_password('password123')
        db.session.add(u)
        db.session.commit()
    client = app.test_client()
    client.post('/login', data={'username': 'admin', 'password': 'password123'})
    return client


def test_completed_item_not_counted_overdue_and_titles_shown(auth_client, app):
    past = (date.today() - timedelta(days=3)).isoformat()
    auth_client.post('/items', data={'title': 'Late Filing', 'due_date': past})
    html = auth_client.get('/').get_data(as_text=True)
    assert 'Late Filing' in html  # upcoming/overdue shows titles, not raw ids
    from app import ComplianceItem
    with app.app_context():
        iid = ComplianceItem.query.filter_by(title='Late Filing').first().id
    auth_client.post(f'/items/{iid}/complete', data={'notes': 'done'})
    from app import _open_schedules
    with app.app_context():
        assert _open_schedules() == []


def test_recurrence_schedules_next_occurrence(auth_client, app):
    due = (date.today() - timedelta(days=1)).isoformat()
    auth_client.post('/items', data={'title': 'Weekly Check', 'due_date': due,
                                     'recurrence': 'weekly'})
    from app import ComplianceItem, Schedule, _open_schedules
    with app.app_context():
        iid = ComplianceItem.query.filter_by(title='Weekly Check').first().id
    auth_client.post(f'/items/{iid}/complete', data={})
    with app.app_context():
        open_s = _open_schedules()
        assert len(open_s) == 1
        assert open_s[0].due_date > date.today()
        assert open_s[0].recurrence == 'weekly'
        assert Schedule.query.count() == 2


def test_invalid_date_and_missing_item_and_weak_setup(app):
    client = app.test_client()
    # Weak password rejected at setup.
    client.post('/setup', data={'username': 'a', 'email': 'a@a.com',
                                'password': 'short', 'confirm_password': 'short'})
    from app import User
    with app.app_context():
        assert User.query.count() == 0
    client.post('/setup', data={'username': 'a', 'email': 'a@a.com',
                                'password': 'password123',
                                'confirm_password': 'password123'})
    client.post('/login', data={'username': 'a', 'password': 'password123'})
    # Invalid due_date is a form error, not a 500, and creates nothing.
    r = client.post('/items', data={'title': 'Bad Date', 'due_date': '2026-13-99'})
    assert r.status_code == 200
    from app import ComplianceItem, Completion
    with app.app_context():
        assert ComplianceItem.query.count() == 0
    # Completing a nonexistent item 404s instead of orphaning a Completion.
    assert client.post('/items/9999/complete', data={}).status_code == 404
    with app.app_context():
        assert Completion.query.count() == 0


def test_csrf_enforced_when_enabled(auth_client, app):
    app.config['WTF_CSRF_ENABLED'] = True
    try:
        r = auth_client.post('/items', data={'title': 'No Token'})
        assert r.status_code == 400
    finally:
        app.config['WTF_CSRF_ENABLED'] = False


def test_attachment_upload_download_and_edit_delete(auth_client, app):
    auth_client.post('/items', data={'title': 'Evidence Item'})
    from app import Attachment, ComplianceItem
    with app.app_context():
        iid = ComplianceItem.query.filter_by(title='Evidence Item').first().id
    r = auth_client.post(f'/items/{iid}/attach',
                         data={'attachment': (io.BytesIO(b'evidence-bytes'), 'proof.txt')},
                         content_type='multipart/form-data')
    assert r.status_code in (302, 303)
    with app.app_context():
        att = Attachment.query.first()
        assert att is not None and att.filename == 'proof.txt'
        aid = att.id
    r = auth_client.get(f'/attachments/{aid}')
    assert r.status_code == 200 and b'evidence-bytes' in r.data
    auth_client.post(f'/items/{iid}/edit', data={'title': 'Renamed', 'category': 'tax'})
    with app.app_context():
        assert ComplianceItem.query.get(iid).title == 'Renamed'
    auth_client.post(f'/items/{iid}/delete', data={})
    with app.app_context():
        assert ComplianceItem.query.count() == 0
        assert Attachment.query.count() == 0

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
