"""Explicit, bounded launch acceptance; reads mail codes only from the operator."""
import argparse
import copy
import getpass
import hashlib
import http.cookiejar
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from pathlib import Path


def require(condition):
    if not condition:
        raise ValueError("Acceptance check failed")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(self.jar))

    def snapshot_session(self):
        previous = Client(self.base)
        for cookie in self.jar:
            previous.jar.set_cookie(copy.copy(cookie))
        return previous

    def request(self, path, payload=None):
        request = urllib.request.Request(self.base + path, data=None if payload is None else json.dumps(payload).encode(), headers={"Origin": self.base, "Content-Type": "application/json", "Accept": "application/ld+json" if path.startswith('/01/') else '*/*'})
        try:
            response = self.opener.open(request, timeout=15)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read(6 * 1024 * 1024 + 1)
            if len(raw) > 6 * 1024 * 1024:
                raise ValueError("Response exceeds acceptance size limit")
            return response.status, response.headers, raw


def json_response(result, expected):
    status, _, raw = result
    if status != expected:
        raise ValueError(f"Unexpected HTTP status {status}; expected {expected}")
    return json.loads(raw)


def secure_session(headers):
    cookie = SimpleCookie()
    for value in headers.get_all('Set-Cookie', []):
        cookie.load(value)
    session = cookie.get('originweave_session')
    return bool(session and session['secure'] and session['httponly'] and session['samesite'].lower() == 'lax' and session['path'] == '/')


def validate_origin(value, local_test=False):
    parsed = urllib.parse.urlsplit(value)
    if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/') or not parsed.hostname:
        raise ValueError('Use an origin without credentials, path, query or fragment')
    if parsed.scheme != 'https' and not (local_test and parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1')):
        raise ValueError('Production acceptance requires HTTPS; local test permits loopback HTTP only')
    return value.rstrip('/')


def run_checks(args, client=None, ask=input, password=getpass.getpass, sleep=time.sleep):
    origin = validate_origin(args.base_url, args.local_test)
    client = client or Client(origin)
    checks = []

    def check(name, action):
        try:
            action()
            checks.append({'name': name, 'status': 'passed'})
        except Exception as error:
            # Never persist bodies, credentials, mailbox addresses, codes or arbitrary remote errors.
            checks.append({'name': name, 'status': 'failed', 'reason': type(error).__name__})

    def pending(name, reason):
        checks.append({'name': name, 'status': 'pending', 'reason': reason})

    def homepage():
        status, headers, raw = client.request('/')
        require(status == 200 and b'OriginWeave' in raw)
        if not args.local_test:
            require('max-age=' in headers.get('Strict-Transport-Security', ''))
        require(headers.get('X-Content-Type-Options') == 'nosniff')
    check('https_homepage_and_headers' if not args.local_test else 'local_http_homepage_test', homepage)

    def redirect():
        http = Client('http://' + urllib.parse.urlsplit(origin).netloc)
        status, headers, _ = http.request('/')
        target = urllib.parse.urlsplit(headers.get('Location', ''))
        require(status in (301, 302, 307, 308) and target.scheme == 'https' and target.netloc == urllib.parse.urlsplit(origin).netloc)
    if args.local_test:
        pending('http_to_https_redirect', 'Not tested in local HTTP mode')
    else:
        check('http_to_https_redirect', redirect)
    for path in ('/internal/metrics', '/readyz', '/healthz', '/docs', '/redoc', '/openapi.json'):
        check('private_path:' + path, lambda path=path: (_ for _ in ()).throw(ValueError()) if client.request(path)[0] != 404 else None)

    def ports():
        host = urllib.parse.urlsplit(origin).hostname
        for port in (5432, 5433, 8000, 8080, 8001, 3000, 3130, 9090, 9093, 9100, 8025, 1025, 8545):
            try:
                with socket.create_connection((host, port), timeout=1):
                    raise ValueError('An internal service port is reachable')
            except (ConnectionRefusedError, TimeoutError, socket.timeout):
                pass
    if args.skip_port_probe or args.local_test:
        pending('internal_ports_unreachable', 'Port probe not executed')
    else:
        check('internal_ports_unreachable', ports)

    if args.passport_path:
        if not re.fullmatch(r'/01/(?:[0-9]{8}|[0-9]{12}|[0-9]{13}|[0-9]{14})(?:/10/[A-Za-z0-9._-]{1,20}(?:/21/[A-Za-z0-9._-]{1,20})?)?', args.passport_path):
            raise ValueError('Use the exact published Digital Link path from the project')
        def passport():
            record = json_response(client.request(args.passport_path), 200)
            require(record['@id'] == origin + args.passport_path)
        check('published_passport_canonical_url', passport)
        def qr():
            status, headers, raw = client.request('/api/qr' + args.passport_path + '?format=png')
            require(status == 200 and headers.get('Content-Type', '').startswith('image/png') and raw.startswith(b'\x89PNG\r\n\x1a\n'))
        check('qr_download', qr)
        if args.interactive:
            def scanned():
                value = ask('Scan the downloaded QR on another device; paste the exact opened URL (blank skips): ').strip()
                if not value:
                    pending('qr_device_scan', 'Operator did not confirm a device scan')
                    return
                require(value == origin + args.passport_path)
                checks.append({'name': 'qr_device_scan', 'status': 'passed', 'evidence': 'operator_device_scan'})
            try:
                scanned()
            except Exception:
                checks.append({'name': 'qr_device_scan', 'status': 'failed'})
        else:
            pending('qr_device_scan', 'Requires a real device scan')
    else:
        for name in ('published_passport_canonical_url', 'qr_download', 'qr_device_scan'):
            pending(name, 'Supply an existing published --passport-path')

    if args.attachment_id and args.attachment_sha256:
        import uuid
        uuid.UUID(args.attachment_id)
        if not re.fullmatch('[0-9a-f]{64}', args.attachment_sha256):
            raise ValueError('Supply the exact lowercase SHA-256 shown in version history')
        def file_download():
            status, headers, raw = client.request('/api/attachments/' + args.attachment_id + '/file?download=true')
            require(status == 200 and hashlib.sha256(raw).hexdigest() == args.attachment_sha256)
            require(headers.get('Content-Disposition', '').startswith('attachment;') and headers.get('X-Content-Type-Options') == 'nosniff')
        check('anonymous_public_file_hash', file_download)
    else:
        pending('anonymous_public_file_hash', 'Supply an explicitly public attachment ID and expected SHA-256')

    auth_names = ('registration_mail_delivery', 'email_verification', 'secure_session_cookie', 'login', 'password_reset_mail_delivery', 'password_reset', 'old_session_revoked', 'old_password_rejected', 'new_password_login', 'logout_invalidates_session')
    if not args.allow_account_writes:
        for name in auth_names:
            pending(name, 'Account writes require --allow-account-writes --interactive and explicit disposable account details')
    else:
        if not args.interactive or not args.username or not args.email:
            raise ValueError('Account acceptance requires interactive mode, explicit username and email')
        failed_at = 'registration_mail_delivery'
        try:
            initial = password('Disposable account initial password (12+ characters): ')
            if len(initial) < 12:
                raise ValueError('Password too short')
            start = time.monotonic()
            registration = json_response(client.request('/api/auth/register', {'username': args.username, 'email': args.email, 'password': initial}), 202)
            code = password('Enter the eight-digit registration code from the real mailbox: ')
            if not re.fullmatch('[0-9]{8}', code):
                raise ValueError('Invalid code format')
            failed_at = 'email_verification'
            verified = client.request('/api/auth/email/verify', {'challenge_id': registration['challenge_id'], 'code': code, 'password': initial})
            identity = json_response(verified, 200)
            require(identity['email_verified'] is True)
            checks.extend([{'name': name, 'status': 'passed', 'evidence': 'mailbox_code_verified'} for name in ('registration_mail_delivery', 'email_verification')])
            failed_at = 'secure_session_cookie'
            if args.local_test:
                pending('secure_session_cookie', 'Secure attribute requires production HTTPS')
            else:
                require(secure_session(verified[1]))
                checks.append({'name': failed_at, 'status': 'passed'})
            json_response(client.request('/api/auth/logout', {}), 200)
            failed_at = 'login'
            json_response(client.request('/api/auth/login', {'username': args.email, 'password': initial}), 200)
            require(json_response(client.request('/api/auth/me'), 200)['email_verified'] is True)
            checks.append({'name': failed_at, 'status': 'passed'})
            # Backend uses a shared 60-second address cooldown across registration and recovery.
            remaining = max(0, 61 - (time.monotonic() - start))
            while remaining > 0:
                step = min(1, remaining); sleep(step); remaining -= step
            failed_at = 'password_reset_mail_delivery'
            challenge = json_response(client.request('/api/auth/password/forgot', {'email': args.email}), 202)
            code = password('Enter the eight-digit password-reset code from the real mailbox: ')
            replacement = password('Disposable account replacement password (12+ characters): ')
            require(re.fullmatch('[0-9]{8}', code) and len(replacement) >= 12 and replacement != initial)
            previous_session = client.snapshot_session()
            failed_at = 'password_reset'
            json_response(client.request('/api/auth/password/reset', {'challenge_id': challenge['challenge_id'], 'code': code, 'password': replacement}), 200)
            checks.extend([{'name': name, 'status': 'passed', 'evidence': 'mailbox_code_verified'} for name in ('password_reset_mail_delivery', 'password_reset')])
            failed_at = 'old_session_revoked'
            require(previous_session.request('/api/auth/me')[0] == 401)
            checks.append({'name': failed_at, 'status': 'passed'})
            failed_at = 'old_password_rejected'
            require(client.request('/api/auth/login', {'username': args.email, 'password': initial})[0] == 401)
            checks.append({'name': failed_at, 'status': 'passed'})
            failed_at = 'new_password_login'
            json_response(client.request('/api/auth/login', {'username': args.email, 'password': replacement}), 200)
            checks.append({'name': failed_at, 'status': 'passed'})
            failed_at = 'logout_invalidates_session'
            json_response(client.request('/api/auth/logout', {}), 200)
            require(client.request('/api/auth/me')[0] == 401)
            checks.append({'name': failed_at, 'status': 'passed'})
        except Exception as error:
            checks.append({'name': failed_at, 'status': 'failed', 'reason': type(error).__name__})
        finally:
            # Drop any still-live acceptance session, including after an intermediate failure.
            try:
                client.request('/api/auth/logout', {})
            except Exception:
                pass
            completed = {item['name'] for item in checks}
            for name in auth_names:
                if name not in completed:
                    pending(name, 'Not completed after an earlier account step')
    return {'checked_at': datetime.now(timezone.utc).isoformat(), 'origin': origin, 'mode': 'local_test' if args.local_test else 'production', 'complete': all(item['status'] == 'passed' for item in checks), 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--local-test', action='store_true')
    parser.add_argument('--skip-port-probe', action='store_true')
    parser.add_argument('--interactive', action='store_true')
    parser.add_argument('--allow-account-writes', action='store_true')
    parser.add_argument('--username')
    parser.add_argument('--email')
    parser.add_argument('--passport-path')
    parser.add_argument('--attachment-id')
    parser.add_argument('--attachment-sha256')
    args = parser.parse_args()
    report = run_checks(args)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding='utf8')
    print('Acceptance report written; passwords, codes and response bodies are excluded.')
    raise SystemExit(0 if report['complete'] else 2)


if __name__ == '__main__':
    main()
