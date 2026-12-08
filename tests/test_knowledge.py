"""Exercise the extracted KMS against a temporary Flask gateway and SQLite database."""

from contextlib import contextmanager
from datetime import datetime, timezone
import secrets
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flask import Flask, abort, g, render_template, request, session
from jinja2 import ChoiceLoader, DictLoader

KMS = Path(__file__).resolve().parents[1] / 'kms'
sys.path.insert(0, str(KMS))
import knowledge_management


BASE = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>body{font:16px system-ui,sans-serif;color:#173148;background:#f3f7f8;margin:0}header{background:#12364b;color:white;padding:22px 6vw;font-weight:650}main{max-width:1120px;margin:30px auto;padding:0 26px}a{color:#006d64}h1{font-size:2.1rem}h2{font-size:1.3rem}.card,.guide-card{background:white;border:1px solid #d4e4e6;border-radius:12px;padding:16px;margin-bottom:12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:12px}button{background:#006d64;color:white;border:0;border-radius:6px;padding:9px 12px}select,input,textarea{border:1px solid #b0c6cc;border-radius:5px;padding:7px;margin:5px;color:inherit}label{display:inline-block;margin-right:8px}article{margin-bottom:12px}table{border-collapse:collapse;width:100%}td,th{text-align:left;border-bottom:1px solid #d4e4e6;padding:7px}small{color:#46606d}</style>
</head><body><header>OpenG2P sandbox &nbsp; / &nbsp; Knowledge management</header><main>{% block content %}{% endblock %}</main></body></html>'''


class Gateway:
    PREFIX = '/registration'

    def __init__(self, database, seed_mode=None):
        self.database = database
        self.app = Flask(__name__, template_folder=str(KMS / 'registration-ui'))
        self.app.config.update(TESTING=True, SECRET_KEY=secrets.token_hex(32))
        if seed_mode is not None:
            self.app.config['KMS_REFERENCE_SEED'] = seed_mode
        self.app.jinja_loader = ChoiceLoader([self.app.jinja_loader, DictLoader({'base.html': BASE})])
        self.app.before_request(self.identity)
        knowledge_management.install(self)

    def identity(self):
        g.session = session
        g.user = session.get('user', {})
        g.staff = 'iqs-intake-reviewer' in g.user.get('roles', [])
        if request.method == 'POST' and request.form.get('csrf') != session.get('csrf', 'unset'):
            abort(403)

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def rows(self, query, args=()):
        with self.db() as connection:
            return [dict(row) for row in connection.execute(query, args)]

    def one(self, query, args=()):
        return next(iter(self.rows(query, args)), None)

    @staticmethod
    def stamp():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def require_user():
        if not g.user:
            abort(401)

    def page(self, name, **context):
        return render_template(name, prefix=self.PREFIX, user=g.user, staff=g.staff,
                               csrf=session.get('csrf'), **context)


class KnowledgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.database = Path(self.tmp.name) / 'kms.sqlite'
        self.gateway = Gateway(self.database)
        self.client = self.gateway.app.test_client()

    def login(self, who, *roles):
        with self.client.session_transaction() as user_session:
            user_session.update(mode='staff', user={'sub': who, 'roles': roles}, csrf='test-csrf')

    def api(self):
        return self.client.get('/registration/api/knowledge?include_roles=1').json['articles']

    def action(self, link, action, version, **fields):
        return self.client.post(f'{link}/{action}', data={'csrf': 'test-csrf', 'version': version, **fields})

    def test_first_start_creates_drafts_and_duplicate_start_preserves_them(self):
        entries = knowledge_management.SEED['articles']
        self.assertEqual(self.api(), [])
        self.assertEqual(self.gateway.one('SELECT COUNT(*) n FROM km_articles WHERE reviewer IS NULL')['n'], len(entries))
        second_start = Gateway(self.database, 'reference')
        self.assertEqual(second_start.one('SELECT COUNT(*) n FROM km_history')['n'], len(entries))
        self.assertEqual(second_start.app.test_client().get('/registration/api/knowledge').json['articles'], [])
        self.login('author', 'iqs-registration-officer')
        seeded = self.gateway.one("SELECT id FROM km_articles WHERE status='draft' LIMIT 1")
        link = f"/registration/knowledge/admin/{seeded['id']}"
        self.assertEqual(self.action(link, 'submit', 1).status_code, 409)

    def test_sandbox_reference_is_open_without_attributing_approval(self):
        reference = Gateway(Path(self.tmp.name) / 'reference.sqlite', 'reference')
        reader = reference.app.test_client()
        articles = reader.get('/registration/api/knowledge?include_roles=1').json['articles']
        self.assertEqual(len(articles), len(knowledge_management.SEED['articles']))
        self.assertEqual(reference.one('SELECT COUNT(*) n FROM km_articles WHERE reviewer IS NOT NULL')['n'], 0)
        self.assertEqual(reader.get('/registration/knowledge').status_code, 200)
        self.assertEqual(reader.get('/registration/knowledge/admin/register').status_code, 401)

    def test_versioned_human_review_publish_and_staff_visibility(self):
        author = 'iqs-registration-officer'
        verifier = 'iqs-verification-officer'
        publisher = 'iqs-programme-supervisor'
        self.login('author', author, verifier, publisher)
        fields = dict(module='register', audience='officer', stage='Sample test field',
                      title='Enter the demonstration value', purpose='Enter the value shown on the form.',
                      help_level='field', visibility='staff', csrf='test-csrf')
        saved = self.client.post('/registration/knowledge/admin/save', data=fields)
        self.assertEqual(saved.status_code, 302)
        link = saved.location
        self.assertEqual(self.client.get(link).status_code, 200)
        self.assertEqual(self.action(link, 'submit', 1).status_code, 302)
        self.assertEqual(self.action(link, 'review', 1).status_code, 403)
        self.login('reviewer', verifier, publisher)
        self.assertEqual(self.action(link, 'return', 1, reason='Clarify the sample value.').status_code, 302)
        self.login('author', author, verifier, publisher)
        edited = self.client.post('/registration/knowledge/admin/save', data={**fields, 'id': link.rsplit('/', 1)[1], 'version': 1})
        self.assertEqual(edited.status_code, 302)
        self.assertEqual(self.action(link, 'submit', 1).status_code, 409)
        self.assertEqual(self.action(link, 'submit', 2).status_code, 302)
        self.login('reviewer', verifier, publisher)
        self.assertEqual(self.action(link, 'review', 2).status_code, 302)
        self.assertEqual(self.action(link, 'publish', 2).status_code, 403)
        self.login('author', author, publisher)
        self.assertEqual(self.action(link, 'publish', 2).status_code, 403)
        self.login('publisher', publisher)
        self.assertEqual(self.action(link, 'publish', 2).status_code, 302)
        self.assertEqual(self.api(), [])
        with self.client.session_transaction() as user_session:
            user_session.clear()
        self.assertEqual(self.api(), [])
        self.login('reader', author)
        self.assertEqual([entry['version'] for entry in self.api()], [2])
        self.assertEqual(self.client.get('/registration/knowledge/admin/register').status_code, 200)

    def test_off_mode_and_legacy_scope(self):
        gateway = Gateway(Path(self.tmp.name) / 'empty.sqlite', 'off')
        self.assertEqual(gateway.one('SELECT COUNT(*) n FROM km_articles')['n'], 0)
        self.login('legacy', 'iqs-intake-reviewer')
        self.assertEqual(self.client.get('/registration/knowledge/admin/register').status_code, 403)


if __name__ == '__main__':
    unittest.main()
