import argparse
import hashlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from scripts.launch_acceptance import Client, run_checks, secure_session, validate_origin
from email.message import Message

FILE = b'public proof bytes'
IDENTIFIER = '11111111-1111-4111-8111-111111111111'


class Handler(BaseHTTPRequestHandler):
    password = 'Acceptance-Initial-Password'
    active_session = False
    revoke_sessions = True
    writes = []

    def log_message(self, *args):
        pass

    def reply(self, status, body, **headers):
        self.send_response(status)
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in headers.items():
            self.send_header(key.replace('_', '-'), value)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_GET(self):
        if self.path == '/':
            return self.reply(200, b'<h1>OriginWeave</h1>')
        if self.path == '/01/12345678':
            return self.reply(200, {'@id': 'http://127.0.0.1:' + str(self.server.server_port) + self.path})
        if self.path.startswith('/api/qr/'):
            return self.reply(200, b'\x89PNG\r\n\x1a\nSTUB', Content_Type='image/png')
        if self.path == '/api/attachments/' + IDENTIFIER + '/file?download=true':
            return self.reply(200, FILE, Content_Disposition='attachment; filename=test.pdf')
        if self.path == '/api/auth/me':
            return self.reply(200 if self.active_session and 'originweave_session=test' in self.headers.get('Cookie', '') else 401, {'email_verified': True})
        if self.path == '/redirect':
            return self.reply(302, b'', Location='https://untrusted.invalid/')
        return self.reply(404, {'detail': 'Not found'})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).writes.append(self.path)
        if self.headers.get('Origin') != 'http://127.0.0.1:' + str(self.server.server_port):
            return self.reply(403, {})
        if self.path in ('/api/auth/register', '/api/auth/password/forgot'):
            return self.reply(202, {'challenge_id': 'exact-test-challenge'})
        if self.path == '/api/auth/password/reset':
            if data['code'] != '84726190':
                return self.reply(400, {'detail': 'secret response must not enter report'})
            type(self).password = data['password']
            if self.revoke_sessions: type(self).active_session = False
            return self.reply(200, {'ok': True})
        if self.path in ('/api/auth/email/verify', '/api/auth/login'):
            if (self.path.endswith('verify') and data['code'] != '84726190') or data['password'] != self.password:
                return self.reply(401, {})
            type(self).active_session = True
            return self.reply(200, {'email_verified': True}, Set_Cookie='originweave_session=test; HttpOnly; SameSite=Lax; Path=/')
        if self.path == '/api/auth/logout':
            type(self).active_session = False
            return self.reply(200, {'ok': True}, Set_Cookie='originweave_session=; Max-Age=0; Path=/')
        return self.reply(404, {})


class LaunchAcceptanceTest(unittest.TestCase):
    def setUp(self):
        Handler.password = 'Acceptance-Initial-Password'; Handler.active_session = False; Handler.revoke_sessions = True; Handler.writes = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.origin = 'http://127.0.0.1:' + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()

    def args(self, **updates):
        values = dict(base_url=self.origin, local_test=True, skip_port_probe=True, interactive=False, allow_account_writes=False, username=None, email=None, passport_path='/01/12345678', attachment_id=IDENTIFIER, attachment_sha256=hashlib.sha256(FILE).hexdigest())
        values.update(updates)
        return argparse.Namespace(**values)

    def test_read_only_checks_use_real_http_and_leave_mail_pending(self):
        result = run_checks(self.args())
        states = {row['name']: row['status'] for row in result['checks']}
        self.assertEqual(states['published_passport_canonical_url'], 'passed')
        self.assertEqual(states['anonymous_public_file_hash'], 'passed')
        self.assertEqual(states['registration_mail_delivery'], 'pending')
        self.assertEqual(states['secure_session_cookie'], 'pending')
        self.assertFalse(result['complete']); self.assertEqual(Handler.writes, [])

    def test_full_account_lifecycle_uses_explicit_codes_without_recording_secrets(self):
        answers = iter(['Acceptance-Initial-Password', '84726190', '84726190', 'Acceptance-Replacement-Password'])
        result = run_checks(self.args(interactive=True, allow_account_writes=True, username='disposable-test', email='disposable@example.com'), password=lambda prompt: next(answers), ask=lambda prompt: self.origin + '/01/12345678', sleep=lambda seconds: None)
        states = {row['name']: row['status'] for row in result['checks']}
        for name in ('registration_mail_delivery', 'email_verification', 'login', 'password_reset_mail_delivery', 'password_reset', 'old_session_revoked', 'old_password_rejected', 'new_password_login', 'logout_invalidates_session', 'qr_device_scan'):
            self.assertEqual(states[name], 'passed', name)
        raw = json.dumps(result)
        for secret in ('84726190', 'Acceptance-Initial-Password', 'Acceptance-Replacement-Password', 'disposable@example.com'):
            self.assertNotIn(secret, raw)
        self.assertFalse(result['complete']); self.assertFalse(Handler.active_session)

    def test_bad_reset_does_not_mark_delivery_or_following_steps_as_passed(self):
        answers = iter(['Acceptance-Initial-Password', '84726190', '87654321', 'Acceptance-Replacement-Password'])
        result = run_checks(self.args(interactive=True, allow_account_writes=True, username='disposable-test', email='disposable@example.com'), password=lambda prompt: next(answers), ask=lambda prompt: '', sleep=lambda seconds: None)
        states = {row['name']: row['status'] for row in result['checks']}
        self.assertEqual(states['password_reset'], 'failed')
        self.assertEqual(states['password_reset_mail_delivery'], 'pending')
        self.assertEqual(states['new_password_login'], 'pending')
        self.assertNotIn('secret response', json.dumps(result)); self.assertFalse(Handler.active_session)

    def test_reset_must_revoke_the_original_cookie_not_only_clear_the_new_jar(self):
        Handler.revoke_sessions = False
        answers = iter(['Acceptance-Initial-Password', '84726190', '84726190', 'Acceptance-Replacement-Password'])
        result = run_checks(self.args(interactive=True, allow_account_writes=True, username='disposable-test', email='disposable@example.com'), password=lambda prompt: next(answers), ask=lambda prompt: '', sleep=lambda seconds: None)
        states = {row['name']: row['status'] for row in result['checks']}
        self.assertEqual(states['old_session_revoked'], 'failed')
        self.assertEqual(states['old_password_rejected'], 'pending')
        self.assertFalse(Handler.active_session)

    def test_real_mode_cannot_use_http_or_send_redirected_credentials(self):
        with self.assertRaises(ValueError): validate_origin(self.origin)
        with self.assertRaises(ValueError): validate_origin('http://remote.invalid', True)
        self.assertEqual(Client(self.origin).request('/redirect')[0], 302)
        headers = Message(); headers.add_header('Set-Cookie', 'originweave_session=secret; Secure; HttpOnly; SameSite=Lax; Path=/')
        self.assertTrue(secure_session(headers))
        headers = Message(); headers.add_header('Set-Cookie', 'originweave_session=secret; HttpOnly; SameSite=Lax; Path=/')
        self.assertFalse(secure_session(headers))


if __name__ == '__main__': unittest.main()
