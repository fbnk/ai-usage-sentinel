import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ai_usage_sentinel.models import normalize
from ai_usage_sentinel.providers.openai import OpenAIProvider
from ai_usage_sentinel.providers.base import ProviderError
from ai_usage_sentinel.storage import Storage
from ai_usage_sentinel.collector import Collector

PAYLOAD = {'accountId':'synthetic-secret','rateLimits':{'planType':'plus','primary':{'usedPercent':0,'windowDurationMins':300},'credits':{'balance':'12.345','unlimited':False}},'rateLimitResetCredits':{'availableCount':0,'credits':[]}}

class Models(unittest.TestCase):
    def test_zero_and_missing(self):
        s=normalize(PAYLOAD)
        self.assertEqual(s['limits']['primary']['remaining_percent'],100)
        self.assertIsNone(s['limits']['secondary'])
        self.assertEqual(s['reset_credits']['available_count'],0)
        self.assertNotIn('synthetic-secret',json.dumps(s))
    def test_invalid(self):
        for v in (True, -1, 101, float('nan'), '2'):
            with self.assertRaises(ValueError):
                normalize({'rateLimits':{'primary':{'usedPercent':v}}})
    def test_decimal(self):
        self.assertEqual(normalize(PAYLOAD)['limits']['credits']['balance'],'12.345')

class RPC(unittest.IsolatedAsyncioTestCase):
    async def test_success(self):
        script='import sys,json\nfor line in sys.stdin:\n m=json.loads(line)\n if m.get("id")==1: print(json.dumps({"id":1,"result":{}}),flush=True)\n if m.get("id")==2: print(json.dumps({"id":2,"result":'+repr(PAYLOAD)+'}),flush=True)\n'
        self.assertEqual((await OpenAIProvider(command=(sys.executable,'-u','-c',script)).read())['provider'],'openai')
    async def test_timeout(self):
        with self.assertRaisesRegex(ProviderError,'timeout'):
            await OpenAIProvider(timeout=.05,command=(sys.executable,'-c','import time;time.sleep(30)')).read()
    async def test_closed(self):
        with self.assertRaises(ProviderError):
            await OpenAIProvider(command=(sys.executable,'-c','pass')).read()
    async def test_missing_binary(self):
        with self.assertRaisesRegex(ProviderError,'process_start_failed'):
            await OpenAIProvider(command=('/nonexistent/aus-test',)).read()

class State(unittest.IsolatedAsyncioTestCase):
    async def test_preserve_and_backoff(self):
        class Fake:
            fail=False
            async def read(self):
                if self.fail: raise ProviderError('timeout')
                return normalize(PAYLOAD)
        with tempfile.TemporaryDirectory() as d:
            storage=Storage(Path(d)/'state.json'); fake=Fake(); c=Collector(fake,storage)
            await c.once(); old=storage.load(); fake.fail=True; await c.once(); new=storage.load()
            self.assertEqual(old['snapshot'],new['snapshot']); self.assertEqual(old['last_success'],new['last_success'])
            self.assertEqual(c.delay(),120); self.assertEqual(os.stat(storage.path).st_mode & 0o777,0o600)
            fake.fail=False; await c.once(); self.assertEqual(c.delay(),60)

class Hardening(unittest.TestCase):
    def test_lock(self):
        with tempfile.TemporaryDirectory() as d:
            s=Storage(Path(d)/'state.json')
            with s.lock():
                with self.assertRaises(BlockingIOError):
                    with s.lock(): pass
            with s.lock(): pass

    def test_restart_backoff(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            s=Storage(Path(d)/'state.json')
            s.save({'schema_version':1,'failures':2,'last_attempt':time.time()})
            self.assertGreater(Collector(None,s).wait_seconds(),239)

class CLI(unittest.TestCase):
    def test_countdown(self):
        from ai_usage_sentinel.cli import countdown
        self.assertEqual(countdown(None, 0), 'N/A')
        self.assertEqual(countdown(90061, 0), '1d 01h 01m')
        self.assertEqual(countdown(0, 1), '00h 00m')

    def test_invalid_config(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'config.toml'
            p.write_text('collector = 1')
            r = subprocess.run([sys.executable, '-m', 'ai_usage_sentinel.cli', '--config', str(p), 'status'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn('Traceback', r.stderr)

class StateValidation(unittest.TestCase):
    def test_invalid_state(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            for value in ({'schema_version':1,'failures':-1}, {'schema_version':1,'failures':0,'snapshot':{}}, {'schema_version':1,'failures':0,'last_attempt':'bad'}):
                s.path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    s.load()

    def test_symlink_state(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)/'target'
            target.write_text('{}')
            s = Storage(Path(d)/'state.json')
            s.path.symlink_to(target)
            with self.assertRaises(OSError):
                s.load()

    def test_nested_state_consistency(self):
        from ai_usage_sentinel.storage import validate_snapshot
        for key, value in [('remaining_percent', 99), ('used_percent', True), ('duration_minutes', -1)]:
            snap = normalize(PAYLOAD)
            snap['limits']['primary'][key] = value
            with self.assertRaises(ValueError): validate_snapshot(snap)
        snap = normalize(PAYLOAD)
        snap['limit_groups']['bad'] = {}
        with self.assertRaises(ValueError): validate_snapshot(snap)
        validate_snapshot(normalize(PAYLOAD))

    def test_unknown_state_fields(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            for extra in ({'accountId':'synthetic'}, {'error':'raw secret'}):
                s.path.write_text(json.dumps(dict(schema_version=1, failures=0, **extra)))
                with self.assertRaises(ValueError): s.load()

    def test_null_last_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            s.save({'schema_version':1,'failures':0,'last_attempt':None})
            self.assertEqual(Collector(None,s).wait_seconds(),0)

    def test_invalid_write_preserves_state(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            valid = {'schema_version':1,'failures':0}
            s.save(valid)
            for bad in (dict(valid,status='ok'),dict(valid,last_success=253402300799)):
                with self.assertRaises(ValueError):
                    s.save(bad)
                self.assertEqual(s.load(),valid)

class GateTests(unittest.IsolatedAsyncioTestCase):
    async def test_rpc_errors(self):
        for code, expected in [(401,'authentication_required'),(429,'rate_limited'),(-32603,'rpc_failed')]:
            script = 'import json,sys\nfor line in sys.stdin:\n m=json.loads(line)\n if m.get("id")==1: print(json.dumps({"id":1,"result":{}}),flush=True)\n if m.get("id")==2: print(json.dumps({"id":2,"error":{"code":'+str(code)+',"message":"synthetic secret"}}),flush=True)'
            with self.assertRaisesRegex(ProviderError,expected):
                await OpenAIProvider(command=(sys.executable,'-u','-c',script)).read()

    async def test_group_permission_error_preserves_rpc_error(self):
        script = ('import json,sys\n'
                  'for line in sys.stdin:\n'
                  ' m=json.loads(line)\n'
                  ' if m.get("id")==1: print(json.dumps({"id":1,"result":{}}),flush=True)\n'
                  ' if m.get("id")==2: print(json.dumps({"id":2,"error":{"code":429}}),flush=True)\n')
        with patch('ai_usage_sentinel.providers.openai.os.killpg',
                   side_effect=PermissionError), self.assertLogs(
                       'ai_usage_sentinel.providers.openai', level='WARNING'):
            with self.assertRaisesRegex(ProviderError, '^rate_limited$'):
                await OpenAIProvider(command=(sys.executable,'-u','-c',script)).read()

    async def test_group_permission_error_preserves_success(self):
        script = ('import json,sys\n'
                  'for line in sys.stdin:\n'
                  ' m=json.loads(line)\n'
                  ' if m.get("id")==1: print(json.dumps({"id":1,"result":{}}),flush=True)\n'
                  ' if m.get("id")==2: print(json.dumps({"id":2,"result":'+repr(PAYLOAD)+'}),flush=True)\n')
        with patch('ai_usage_sentinel.providers.openai.os.killpg',
                   side_effect=PermissionError), self.assertLogs(
                       'ai_usage_sentinel.providers.openai', level='WARNING'):
            result = await OpenAIProvider(command=(sys.executable,'-u','-c',script)).read()
        self.assertEqual(result['provider'], 'openai')

    async def test_group_permission_error_direct_child_fallback(self):
        import signal
        script = 'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(30)'
        processes = []
        create = asyncio.create_subprocess_exec

        async def capture(*args, **kwargs):
            proc = await create(*args, **kwargs)
            processes.append(proc)
            return proc

        try:
            with patch('ai_usage_sentinel.providers.openai.os.killpg',
                       side_effect=PermissionError), patch(
                           'ai_usage_sentinel.providers.openai.asyncio.create_subprocess_exec',
                           side_effect=capture), self.assertLogs(
                               'ai_usage_sentinel.providers.openai', level='WARNING'):
                with self.assertRaisesRegex(ProviderError, '^timeout$'):
                    await asyncio.wait_for(OpenAIProvider(timeout=.3,
                        command=(sys.executable,'-c',script)).read(), 5)
            self.assertEqual(len(processes), 1)
            self.assertEqual(processes[0].returncode, -signal.SIGKILL)
        finally:
            for proc in processes:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()

    async def test_noisy_child_cleanup(self):
        script = 'import os,signal,time\nif os.fork()==0:\n signal.signal(signal.SIGTERM,signal.SIG_IGN)\n while True: os.write(1,b"x"*4096)\nelse: time.sleep(30)'
        with self.assertRaises(ProviderError):
            await asyncio.wait_for(OpenAIProvider(timeout=.1,command=(sys.executable,'-c',script)).read(),5)

    async def test_oversized_snapshot(self):
        class Fake:
            async def read(self):
                return normalize(PAYLOAD)
        with tempfile.TemporaryDirectory() as d:
            s=Storage(Path(d)/'state.json')
            collector=Collector(Fake(),s)
            await collector.once()
            old=s.load()['snapshot']
            class Large:
                async def read(self):
                    snap=normalize(PAYLOAD)
                    snap['limit_groups']={str(i):snap['limits'] for i in range(5000)}
                    return snap
            collector.provider=Large()
            await collector.once()
            self.assertEqual(s.load()['snapshot'],old)
            self.assertEqual(s.load()['error'],'invalid_snapshot')


class ReleaseGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_deep_rpc(self):
        script = 'import sys; sys.stdin.readline(); print("["*2000+"0"+"]"*2000, flush=True)'
        # Decoders may reject excessive nesting or return a non-object.
        with self.assertRaises(ProviderError) as caught:
            await OpenAIProvider(command=(sys.executable,'-u','-c',script)).read()
        self.assertIn(str(caught.exception), ('invalid_response', 'invalid_or_unavailable_response'))

    async def test_detached_pipes_child_cleanup(self):
        import signal
        import time
        with tempfile.TemporaryDirectory() as d:
            pidfile = Path(d)/'pid'
            script = (
                'import os,signal,time\n'
                'pid=os.fork()\n'
                'if pid==0:\n'
                ' signal.signal(signal.SIGTERM,signal.SIG_IGN)\n'
                ' for fd in (0,1,2): os.close(fd)\n'
                ' open('+repr(str(pidfile))+',"w").write(str(os.getpid()))\n'
                ' time.sleep(30)\n'
                'else:\n'
                ' while not os.path.exists('+repr(str(pidfile))+'): time.sleep(.01)\n'
                ' time.sleep(.1)\n'
            )
            pid = None
            try:
                with self.assertRaises(ProviderError):
                    await asyncio.wait_for(OpenAIProvider(command=(sys.executable,'-c',script)).read(),5)
                pid = int(pidfile.read_text())
                # A zombie has terminated; its reaping belongs to its new parent.
                import subprocess
                for _ in range(40):
                    result = subprocess.run(['ps','-o','stat=','-p',str(pid)],capture_output=True,text=True)
                    if result.returncode != 0 or result.stdout.strip().startswith('Z'):
                        break
                    await asyncio.sleep(.05)
                else:
                    self.fail('child still running after provider returned')
            finally:
                if pid is None and pidfile.exists():
                    pid = int(pidfile.read_text())
                if pid is not None:
                    try: os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError: pass

    async def test_deep_state(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            s.path.write_text('['*2000+'0'+']'*2000)
            with self.assertRaisesRegex(ValueError,'invalid_state'):
                s.load()

    async def test_inconsistent_state(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            base = {'schema_version':1,'failures':0}
            s.save(base)
            for bad in (
                dict(base,status='error',last_attempt=time.time()),
                dict(base,status='ok',snapshot=normalize(PAYLOAD),last_success=time.time()),
                dict(base,last_success=time.time()),
            ):
                with self.assertRaises(ValueError):
                    s.save(bad)
                self.assertEqual(s.load(),base)
