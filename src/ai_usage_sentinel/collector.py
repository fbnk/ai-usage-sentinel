import asyncio
import time
import json
from .storage import encode_state
from .providers.base import ProviderError

class Collector:
    def __init__(self, provider, storage, interval=60, max_backoff=900):
        if interval < 60 or max_backoff < interval:
            raise ValueError('invalid polling interval')
        self.provider, self.storage = provider, storage
        self.interval, self.max_backoff = interval, max_backoff
        self.state = storage.load() or {'schema_version':1,'snapshot':None,'last_success':None,'failures':0}

    async def once(self):
        started = time.monotonic()
        self.state['last_attempt'] = time.time()
        self.storage.save(self.state)
        try:
            snapshot = await self.provider.read()
            candidate = dict(self.state, status='ok', error=None, failures=0, snapshot=snapshot, last_success=time.time(), response_seconds=round(time.monotonic()-started, 3))
            try:
                encode_state(candidate)
            except (ValueError, TypeError, RecursionError):
                raise ProviderError('invalid_snapshot') from None
        except ProviderError as exc:
            self.state.update(status='error', error=str(exc), failures=min(30,self.state['failures']+1))
        else:
            self.state.update(candidate)
        self.state['response_seconds'] = round(time.monotonic()-started, 3)
        self.storage.save(self.state)
        print(json.dumps({'event':'poll', 'timestamp':time.time(), 'status':self.state['status'], 'response_seconds':self.state['response_seconds'], 'error':self.state.get('error')}), flush=True)
        return self.state

    def delay(self):
        return min(self.max_backoff, self.interval * 2**self.state['failures'])

    def wait_seconds(self):
        elapsed = time.time() - (self.state.get("last_attempt") or 0)
        return max(0, min(self.delay(), self.delay()-elapsed))

    async def run(self):
        # Respect previous attempt across restarts, including backoff.
        while True:
            await asyncio.sleep(self.wait_seconds())
            await self.once()
