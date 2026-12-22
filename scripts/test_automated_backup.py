import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest

import boto3
from botocore.config import Config
from scripts.automated_backup import (atomic_json, digest_file, exclusive_lock, prune_local,
                                      run_backup, upload_and_verify, validate_config)


class BackupAutomationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = {name: str(self.root / name) for name in ('project_root','backup_dir','status_file','key_file','compose','env_file','secret_dir')}
        self.config.update(project='originweave-test', retain_local=2,
                           remote={'endpoint_url':'https://storage.example.com','region':'test-region','bucket':'qa-backups','prefix':'qa/encrypted','credentials_file':str(self.root/'credentials.json')})
        self.calls = []

    def command(self, args, cwd):
        self.calls.append(args[2])
        if args[2] == 'backup':
            Path(args[args.index('--archive')+1]).write_bytes(b'encrypted fixture')

    def client(self, remote):
        outer = self
        class FakeS3:
            def upload_file(self, filename, bucket, key, **kwargs):
                outer.remote = Path(filename).read_bytes()
                outer.digest = kwargs['ExtraArgs']['Metadata']['sha256']
            def head_object(self, **kwargs):
                return {'ContentLength':len(outer.remote),'Metadata':{'sha256':outer.digest}}
            def get_object(self, **kwargs):
                import io
                return {'Body':io.BytesIO(outer.remote)}
        return FakeS3()

    def test_success_runs_restore_check_before_upload_and_keeps_receipt(self):
        status = run_backup(self.config, self.command, self.client)
        self.assertEqual(self.calls, ['backup','verify'])
        self.assertFalse(status['failed'])
        self.assertTrue(status['remote_verified'])
        self.assertGreater(status['last_success_at'], 0)
        name = status['local_archive']
        receipt = json.loads((Path(self.config['backup_dir'])/(name+'.verified.json')).read_text())
        self.assertEqual(receipt['sha256'], hashlib.sha256(b'encrypted fixture').hexdigest())
        self.assertNotIn('endpoint_url', json.dumps(status))

    def test_verify_failure_keeps_previous_success_and_never_uploads(self):
        atomic_json(Path(self.config['status_file']), {'last_success_at':123,'last_remote_success_at':122})
        def command(args, cwd):
            self.command(args,cwd)
            if args[2]=='verify': raise RuntimeError('private-credential-in-tool-error')
        with self.assertRaisesRegex(RuntimeError, 'stage: verify') as failure:
            run_backup(self.config, command, lambda _: self.fail('must not upload'))
        self.assertNotIn('private-credential', str(failure.exception))
        state=json.loads(Path(self.config['status_file']).read_text())
        self.assertEqual(state['last_success_at'],123)
        self.assertTrue(state['failed'])
        self.assertFalse(state['in_progress'])

    def test_remote_corruption_never_advances_success_or_runs_retention(self):
        client=self.client({})
        import io
        client.get_object=lambda **kwargs: {'Body':io.BytesIO(b'corrupted data')}
        with self.assertRaises(RuntimeError): run_backup(self.config,self.command,lambda _:client)
        state=json.loads(Path(self.config['status_file']).read_text())
        self.assertIsNone(state['last_success_at'])
        self.assertFalse(state['remote_verified'])
        self.assertEqual(len(list(Path(self.config['backup_dir']).glob('*.owbackup'))),1)
        self.assertEqual(list(Path(self.config['backup_dir']).glob('*.verified.json')),[])

    def test_lock_contention_does_not_replace_status_and_stale_file_is_reusable(self):
        status_path=Path(self.config['status_file'])
        lock=status_path.with_name('backup.lock')
        with exclusive_lock(lock):
            with self.assertRaisesRegex(RuntimeError,'already running'):
                run_backup(self.config,self.command,self.client)
            self.assertFalse(status_path.exists())
        status=run_backup(self.config,self.command,self.client)
        self.assertTrue(status['remote_verified'])

    def test_retention_only_removes_verified_unchanged_own_archives(self):
        directory=self.root/'archives';directory.mkdir()
        files=[]
        for index in range(5):
            path=directory/f'originweave-auto-2026010{index+1}T000000Z-0123456789ab.owbackup'
            path.write_bytes(str(index).encode());files.append(path)
            atomic_json(path.with_name(path.name+'.verified.json'),{'archive':path.name,'sha256':digest_file(path),'byte_size':path.stat().st_size,'remote_verified':True})
        files[1].write_bytes(b'tampered')
        unrelated=directory/'launch.owbackup';unrelated.write_bytes(b'keep')
        unverified=directory/'originweave-auto-20250101T000000Z-0123456789ab.owbackup';unverified.write_bytes(b'keep')
        prune_local(directory,2,files[-1])
        self.assertFalse(files[0].exists());self.assertFalse(files[2].exists())
        for path in [files[1],files[3],files[4],unrelated,unverified]: self.assertTrue(path.exists())

    def test_cli_failure_is_nonzero_and_does_not_print_configuration_secrets(self):
        import subprocess
        import sys
        config=dict(self.config)
        config['remote']={**config['remote'],'endpoint_url':'https://private-secret@example.com'}
        target=self.root/'config.json';target.write_text(json.dumps(config))
        response=subprocess.run([sys.executable,str(Path(__file__).with_name('automated_backup.py')),'--config',str(target)],capture_output=True)
        self.assertEqual(response.returncode,1)
        self.assertNotIn(b'private-secret',response.stdout+response.stderr)
        status=json.loads(Path(config['status_file']).read_text())
        self.assertTrue(status['failed'])
        self.assertEqual(status['failure_stage'],'configuration')

    def test_configuration_rejects_http_credentials_query_and_unsafe_prefix(self):
        import copy
        for value in ['http://storage.example.com','https://user:password@storage.example.com','https://storage.example.com?token=secret']:
            config=copy.deepcopy(self.config);config['remote']['endpoint_url']=value
            with self.assertRaises(ValueError): validate_config(config)
        for value in ['', '../backups','qa//files','/qa']:
            config=copy.deepcopy(self.config);config['remote']['prefix']=value
            with self.assertRaises(ValueError): validate_config(config)
        validate_config(self.config)

    def test_actual_s3_sdk_upload_head_and_download_against_local_http_stub(self):
        store={}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_PUT(self):
                store['body']=self.rfile.read(int(self.headers['Content-Length']))
                store['digest']=self.headers['x-amz-meta-sha256']
                self.send_response(200);self.send_header('ETag','"test-etag"');self.send_header('Content-Length','0');self.end_headers()
            def do_HEAD(self):
                self.send_response(200);self.send_header('Content-Length',str(len(store['body'])));self.send_header('x-amz-meta-sha256',store['digest']);self.end_headers()
            def do_GET(self):
                self.send_response(200);self.send_header('Content-Length',str(len(store['body'])));self.end_headers();self.wfile.write(store['body'])
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            client=boto3.client('s3',endpoint_url=f'http://127.0.0.1:{server.server_port}',region_name='test-region',aws_access_key_id='qa-key',aws_secret_access_key='qa-secret',config=Config(request_checksum_calculation='when_required',s3={'addressing_style':'path'}))
            path=self.root/'fixture.owbackup';path.write_bytes(b'opaque encrypted fixture')
            upload_and_verify(client,'qa-backups','qa/fixture.owbackup',path,digest_file(path))
            self.assertEqual(store['body'],path.read_bytes())
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__': unittest.main()
