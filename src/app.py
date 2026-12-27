# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""JAVA1KIND™ Compliance Reminder Platform | J1K-MS-CRP-008 | v1.0.0

Dashboard-based compliance reminders: items with due dates and optional
recurrence, completions with evidence notes/attachments, and an audit
report. Reminders are shown in the dashboard only — no email/SMS is sent.
"""
import calendar
import os
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

DATA_DIR = Path(os.environ.get('DATA_DIR', Path.home() / '.java1kind' / 'J1K-MS-CRP-008'))
DATA_DIR.mkdir(parents=True, exist_ok=True)
ATTACH_DIR = DATA_DIR / 'attachments'
ATTACH_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL', f'sqlite:///{DATA_DIR}/app.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['WTF_CSRF_TIME_LIMIT'] = None
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB attachment cap
app.config['BRAND_NAME'] = os.environ.get('BRAND_NAME', 'Compliance Reminders')
db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

RECURRENCES = ('none', 'weekly', 'monthly', 'quarterly', 'yearly')


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default='user')
    created_at = db.Column(db.DateTime, default=_utcnow)

    def set_password(self, p):
        self.password_hash = generate_password_hash(p)

    def check_password(self, p):
        return check_password_hash(self.password_hash, p)


class ComplianceItem(db.Model):
    __tablename__ = 'compliance_items'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(80), default='general')
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=_utcnow)


class Schedule(db.Model):
    __tablename__ = 'schedules'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('compliance_items.id'))
    due_date = db.Column(db.Date, nullable=False)
    recurrence = db.Column(db.String(20), default='none')


class Completion(db.Model):
    __tablename__ = 'completions'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('compliance_items.id'))
    schedule_id = db.Column(db.Integer, db.ForeignKey('schedules.id'), nullable=True)
    completed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    completed_at = db.Column(db.DateTime, default=_utcnow)
    notes = db.Column(db.Text)
    evidence_note = db.Column(db.Text)


class Attachment(db.Model):
    __tablename__ = 'attachments'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('compliance_items.id'))
    filename = db.Column(db.String(200), nullable=False)       # original name
    stored_name = db.Column(db.String(300), default='')        # on-disk name
    uploaded_at = db.Column(db.DateTime, default=_utcnow)


@login_manager.user_loader
def load_user(uid):
    return db.session.get(User, int(uid))


def first_run():
    return User.query.count() == 0


def _open_schedules():
    """Schedules not yet satisfied by a completion.

    A completion linked to a schedule satisfies that schedule. Legacy
    completions (no schedule_id) satisfy the earliest schedules of their
    item, in due-date order.
    """
    schedules = Schedule.query.order_by(Schedule.due_date).all()
    done_ids = {c.schedule_id for c in Completion.query.all() if c.schedule_id}
    legacy = {}
    for c in Completion.query.filter(Completion.schedule_id.is_(None)).all():
        legacy[c.item_id] = legacy.get(c.item_id, 0) + 1
    open_list = []
    for s in schedules:
        if s.id in done_ids:
            continue
        if legacy.get(s.item_id, 0) > 0:
            legacy[s.item_id] -= 1
            continue
        open_list.append(s)
    return open_list


def _advance(due, recurrence):
    if recurrence == 'weekly':
        return due + timedelta(days=7)
    months = {'monthly': 1, 'quarterly': 3, 'yearly': 12}.get(recurrence)
    if not months:
        return None
    month = due.month - 1 + months
    year = due.year + month // 12
    month = month % 12 + 1
    day = min(due.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _parse_due(raw):
    if not raw:
        return None, True
    try:
        return datetime.strptime(raw, '%Y-%m-%d').date(), True
    except ValueError:
        return None, False


@app.before_request
def check_setup():
    if request.endpoint in ('setup', 'static'):
        return
    if first_run():
        return redirect(url_for('setup'))


@app.route('/setup', methods=['GET', 'POST'])
def setup():
    if not first_run():
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        u = request.form.get('username', '').strip()
        e = request.form.get('email', '').strip().lower()
        p = request.form.get('password', '')
        if not u or '@' not in e or len(p) < 8:
            flash('Username, a valid email, and a password of at least 8 characters are required.', 'error')
            return render_template('setup.html', brand=app.config['BRAND_NAME'])
        if request.form.get('confirm_password', p) != p:
            flash('Passwords do not match.', 'error')
            return render_template('setup.html', brand=app.config['BRAND_NAME'])
        user = User(username=u, email=e, role='admin')
        user.set_password(p)
        db.session.add(user)
        db.session.commit()
        flash('Admin created.', 'success')
        return redirect(url_for('login'))
    return render_template('setup.html', brand=app.config['BRAND_NAME'])


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        user = User.query.filter_by(
            username=request.form.get('username', '').strip()).first()
        if user and user.check_password(request.form.get('password', '')):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials.', 'error')
    return render_template('login.html', brand=app.config['BRAND_NAME'])


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/')
@login_required
def dashboard():
    today = date.today()
    due_soon_end = today + timedelta(days=7)
    open_schedules = _open_schedules()
    titles = {i.id: i.title for i in ComplianceItem.query.all()}
    upcoming = open_schedules[:5]  # earliest due first, overdue included
    for s in upcoming:
        s.item_title = titles.get(s.item_id, f'Item {s.item_id}')
    stats = dict(
        total=ComplianceItem.query.count(),
        completions=Completion.query.count(),
        overdue=sum(1 for s in open_schedules if s.due_date < today),
        due_soon=sum(1 for s in open_schedules if today <= s.due_date <= due_soon_end),
    )
    return render_template('dashboard.html', brand=app.config['BRAND_NAME'],
                           stats=stats, upcoming=upcoming)


@app.route('/items', methods=['GET', 'POST'])
@login_required
def items():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        due, ok = _parse_due(request.form.get('due_date', ''))
        recurrence = request.form.get('recurrence', 'none')
        if not title:
            flash('Title is required.', 'error')
        elif not ok:
            flash('Due date must be a valid date (YYYY-MM-DD).', 'error')
        elif recurrence not in RECURRENCES:
            flash('Invalid recurrence.', 'error')
        else:
            item = ComplianceItem(
                title=title, description=request.form.get('description', ''),
                category=request.form.get('category', 'general') or 'general',
                owner_id=current_user.id)
            db.session.add(item)
            db.session.flush()
            if due:
                db.session.add(Schedule(item_id=item.id, due_date=due,
                                        recurrence=recurrence))
            db.session.commit()
            flash('Item added.', 'success')
            return redirect(url_for('items'))
    all_items = ComplianceItem.query.order_by(ComplianceItem.created_at.desc()).all()
    open_by_item = {}
    for s in _open_schedules():
        open_by_item.setdefault(s.item_id, s)  # earliest open (sorted by due)
    attachments = {}
    for a in Attachment.query.order_by(Attachment.uploaded_at.desc()).all():
        attachments.setdefault(a.item_id, []).append(a)
    return render_template('items.html', brand=app.config['BRAND_NAME'],
                           items=all_items, open_by_item=open_by_item,
                           attachments=attachments, recurrences=RECURRENCES)


@app.route('/items/<int:iid>/edit', methods=['POST'])
@login_required
def edit_item(iid):
    item = ComplianceItem.query.get_or_404(iid)
    title = request.form.get('title', '').strip()
    due, ok = _parse_due(request.form.get('due_date', ''))
    recurrence = request.form.get('recurrence', 'none')
    if not title or not ok or recurrence not in RECURRENCES:
        flash('Title required; due date/recurrence must be valid.', 'error')
        return redirect(url_for('items'))
    item.title = title
    item.category = request.form.get('category', item.category) or 'general'
    item.description = request.form.get('description', item.description)
    if due:
        open_schedules = [s for s in _open_schedules() if s.item_id == iid]
        if open_schedules:
            open_schedules[0].due_date = due
            open_schedules[0].recurrence = recurrence
        else:
            db.session.add(Schedule(item_id=iid, due_date=due, recurrence=recurrence))
    db.session.commit()
    flash('Item updated.', 'success')
    return redirect(url_for('items'))


@app.route('/items/<int:iid>/delete', methods=['POST'])
@login_required
def delete_item(iid):
    item = ComplianceItem.query.get_or_404(iid)
    for a in Attachment.query.filter_by(item_id=iid).all():
        if a.stored_name:
            try:
                (ATTACH_DIR / a.stored_name).unlink(missing_ok=True)
            except OSError:
                pass
        db.session.delete(a)
    Completion.query.filter_by(item_id=iid).delete()
    Schedule.query.filter_by(item_id=iid).delete()
    db.session.delete(item)
    db.session.commit()
    flash('Item deleted.', 'success')
    return redirect(url_for('items'))


@app.route('/items/<int:iid>/complete', methods=['POST'])
@login_required
def complete_item(iid):
    item = ComplianceItem.query.get_or_404(iid)
    open_schedules = [s for s in _open_schedules() if s.item_id == iid]
    current = open_schedules[0] if open_schedules else None
    db.session.add(Completion(
        item_id=iid, schedule_id=current.id if current else None,
        completed_by=current_user.id,
        notes=request.form.get('notes', ''),
        evidence_note=request.form.get('evidence_note', '')))
    # Recurring item: schedule the next occurrence after completion.
    if current and current.recurrence not in (None, 'none'):
        nxt = _advance(current.due_date, current.recurrence)
        while nxt and nxt <= date.today():
            nxt = _advance(nxt, current.recurrence)
        if nxt:
            db.session.add(Schedule(item_id=iid, due_date=nxt,
                                    recurrence=current.recurrence))
            flash(f'Marked complete. Next due {nxt.isoformat()}.', 'success')
        else:
            flash('Marked complete.', 'success')
    else:
        flash('Marked complete.', 'success')
    db.session.commit()
    return redirect(url_for('items'))


@app.route('/items/<int:iid>/attach', methods=['POST'])
@login_required
def attach_item(iid):
    ComplianceItem.query.get_or_404(iid)
    upload = request.files.get('attachment')
    if not upload or not upload.filename:
        flash('Choose a file to attach.', 'error')
        return redirect(url_for('items'))
    safe = secure_filename(upload.filename) or 'attachment'
    stored = f'{iid}-{uuid.uuid4().hex[:8]}-{safe}'
    upload.save(ATTACH_DIR / stored)
    db.session.add(Attachment(item_id=iid, filename=safe, stored_name=stored))
    db.session.commit()
    flash('Attachment saved.', 'success')
    return redirect(url_for('items'))


@app.route('/attachments/<int:aid>')
@login_required
def download_attachment(aid):
    att = Attachment.query.get_or_404(aid)
    if not att.stored_name or not (ATTACH_DIR / att.stored_name).exists():
        abort(404)
    return send_from_directory(ATTACH_DIR, att.stored_name,
                               as_attachment=True, download_name=att.filename)


@app.route('/report')
@login_required
def report():
    all_items = ComplianceItem.query.all()
    counts = {i.id: Completion.query.filter_by(item_id=i.id).count()
              for i in all_items}
    last_done = {}
    for i in all_items:
        latest = (Completion.query.filter_by(item_id=i.id)
                  .order_by(Completion.completed_at.desc()).first())
        last_done[i.id] = latest.completed_at if latest else None
    next_due = {}
    for s in _open_schedules():
        next_due.setdefault(s.item_id, s.due_date)
    return render_template('report.html', brand=app.config['BRAND_NAME'],
                           items=all_items, completions=counts,
                           last_done=last_done, next_due=next_due,
                           today=date.today())


def _migrate():
    """Add columns introduced after first release to existing databases."""
    from sqlalchemy import inspect as _inspect, text as _text
    additions = (('completions', 'schedule_id', 'INTEGER'),
                 ('attachments', 'stored_name', "VARCHAR(300) DEFAULT ''"))
    for table, col, ddl in additions:
        cols = {c['name'] for c in _inspect(db.engine).get_columns(table)}
        if col not in cols:
            with db.engine.begin() as conn:
                conn.execute(_text(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}'))


def create_app(testing=False):
    if testing:
        app.config.update(TESTING=True,
                          SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
                          WTF_CSRF_ENABLED=False)
    with app.app_context():
        db.create_all()
        _migrate()
    return app


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        _migrate()
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5108))
    print(f'Compliance Reminder Platform — http://{host}:{port}')
    print('Copyright © 2026 Devin B. Royal. All Rights Reserved.')
    app.run(host=host, port=port, debug=False)

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
