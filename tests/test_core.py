import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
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
                s.save(value)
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
                s.save(dict(schema_version=1, failures=0, **extra))
                with self.assertRaises(ValueError): s.load()

    def test_null_last_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d)/'state.json')
            s.save({'schema_version':1,'failures':0,'last_attempt':None})
            self.assertEqual(Collector(None,s).wait_seconds(),0)
