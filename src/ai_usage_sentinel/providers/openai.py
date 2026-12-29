import asyncio
import json
import logging
import os
import signal
import tempfile
from .base import ProviderError
from ..models import normalize

logger = logging.getLogger(__name__)

class OpenAIProvider:
    def __init__(self, timeout=30, command=('codex', 'app-server', '--stdio')):
        self.timeout = timeout
        self.command = command

    async def read(self):
        with tempfile.TemporaryDirectory(prefix='ai-usage-') as cwd:
            try:
                proc = await asyncio.create_subprocess_exec(*self.command, cwd=cwd,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, start_new_session=True, limit=1024*1024)
            except OSError:
                raise ProviderError('process_start_failed') from None
            async def send(message):
                proc.stdin.write((json.dumps(message)+'\n').encode())
                await proc.stdin.drain()
            async def receive(request_id):
                while True:
                    line = await proc.stdout.readline()
                    if not line:
                        raise ProviderError('connection_closed')
                    msg = json.loads(line)
                    if not isinstance(msg, dict):
                        raise ProviderError('invalid_response')
                    if 'method' in msg and 'id' in msg:
                        raise ProviderError('unexpected_server_request')
                    if msg.get('id') != request_id:
                        continue
                    if 'error' in msg:
                        error = msg['error']
                        code = error.get('code') if isinstance(error, dict) else None
                        raise ProviderError({401: 'authentication_required', 429: 'rate_limited'}.get(code, 'rpc_failed') if type(code) is int else 'rpc_failed')
                    if 'result' not in msg:
                        raise ProviderError('rpc_failed')
                    return msg['result']
            completed = False
            try:
                async with asyncio.timeout(self.timeout):
                    await send({'id':1,'method':'initialize','params':{'clientInfo':{'name':'ai_usage_sentinel','title':'AI Usage Sentinel','version':'0.1.0-alpha.1'}}})
                    await receive(1)
                    await send({'method':'initialized','params':{}})
                    await send({'id':2,'method':'account/rateLimits/read'})
                    result = normalize(await receive(2))
                    completed = True
                    return result
            except TimeoutError:
                raise ProviderError('timeout') from None
            except (ValueError, TypeError, OSError, RecursionError):
                raise ProviderError('invalid_or_unavailable_response') from None
            finally:
                proc.stdin.close()
                async def discard():
                    while await proc.stdout.read(65536):
                        pass
                drain = asyncio.create_task(discard())
                try:
                    try:
                        await asyncio.wait_for(asyncio.shield(drain), 1)
                    except (TimeoutError, OSError):
                        pass
                    # Descendants may outlive the leader and close their pipes.
                    for sig in (signal.SIGTERM, signal.SIGKILL):
                        try:
                            os.killpg(proc.pid, sig)
                        except ProcessLookupError:
                            break
                        except PermissionError:
                            # Some systems can deny signals to an exiting
                            # process group. Still try the direct child and
                            # continue to SIGKILL for any remaining descendants.
                            if sig == signal.SIGKILL:
                                logger.warning('Process group cleanup could not be verified')
                            if proc.returncode is None:
                                try:
                                    proc.send_signal(sig)
                                except ProcessLookupError:
                                    pass
                                except PermissionError:
                                    logger.warning('Direct process signal denied')
                        if sig == signal.SIGTERM:
                            await asyncio.sleep(.25)
                    try:
                        await asyncio.wait_for(proc.wait(), 2)
                    except TimeoutError:
                        if completed:
                            raise ProviderError('timeout') from None
                        logger.warning('Process cleanup timed out')
                finally:
                    drain.cancel()
                    await asyncio.gather(drain, return_exceptions=True)
