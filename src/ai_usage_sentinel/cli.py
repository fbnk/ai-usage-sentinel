import argparse
import asyncio
import json
import time
import tomllib
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone
from .collector import Collector
from .storage import Storage
from .providers.openai import OpenAIProvider


def countdown(reset, now):
    if reset is None:
        return "N/A"
    seconds = max(0, int(reset-now))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes = seconds // 60
    return f"{days}d {hours:02d}h {minutes:02d}m" if days else f"{hours:02d}h {minutes:02d}m"

def main():
    p = argparse.ArgumentParser(description='Local AI usage monitoring')
    p.add_argument('--state', type=Path, default=Path.home()/'.local/state/ai-usage-sentinel/snapshot.json')
    p.add_argument('--config', type=Path)
    p.add_argument('command', choices=['run','status','refresh'])
    p.add_argument('--json', action='store_true')
    args = p.parse_args()
    config = {}
    if args.config:
        try:
            with args.config.open('rb') as f:
                config = tomllib.load(f)
        except (OSError, ValueError):
            p.error('cannot read configuration')
    if any(not isinstance(config.get(k, {}), dict) for k in ('collector', 'display')):
        p.error('invalid configuration section')
    c = config.get('collector', {})
    if c.get('provider','openai') != 'openai':
        p.error('unsupported provider')
    storage = Storage(args.state)
    for key, default, low, high in [('interval_seconds',60,60,86400), ('max_backoff_seconds',900,60,86400), ('request_timeout_seconds',30,1,300), ('stale_after_seconds',180,1,86400)]:
        value = c.get(key,default)
        if type(value) is not int or not low <= value <= high:
            p.error('invalid '+key)
    if c.get('max_backoff_seconds',900) < c.get('interval_seconds',60):
        p.error('backoff must be at least interval')
    precision = config.get('display',{}).get('credit_decimal_places',0)
    if type(precision) is not int or not 0 <= precision <= 10:
        p.error('invalid credit precision')
    if args.command in ('run','refresh'):
        try:
            with storage.lock():
                collector = Collector(OpenAIProvider(c.get('request_timeout_seconds',30)), storage,
                    c.get('interval_seconds',60), c.get('max_backoff_seconds',900))
                if args.command == 'refresh':
                    wait = collector.wait_seconds()
                    if wait > 0:
                        print(f'Refresh deferred: {wait:.0f}s remaining')
                        return 2
                    state = asyncio.run(collector.once())
                    print(state.get('status','pending'))
                    return 0 if state.get('status','pending') == 'ok' else 1
                asyncio.run(collector.run())
        except BlockingIOError:
            print('Collector already running; refresh unavailable')
            return 2
        except (ValueError, OSError):
            print('Invalid or unavailable state')
            return 1
        except KeyboardInterrupt:
            return 0
        return 0
    try:
        state = storage.load()
    except (ValueError, OSError):
        print('Invalid or unavailable state')
        return 1
    if not state:
        print('NO DATA')
        return 1
    last = state.get('last_success')
    stale = last is None or time.time()-last >= c.get('stale_after_seconds',180)
    state['stale'] = stale
    if args.json:
        print(json.dumps(state, indent=2))
        return 1 if stale or state.get('status','pending') != 'ok' else 0
    print('AI USAGE SENTINEL | '+('STALE' if stale else state.get('status','pending').upper()))
    snap = state.get('snapshot')
    if snap:
        limits = snap['limits']
        print('Plan:', limits['plan'] or 'N/A')
        for name in ('primary','secondary'):
            w = limits[name] or {}
            remaining = w.get('remaining_percent')
            reset = w.get('resets_at')
            duration = w.get('duration_minutes')
            label = {300: '5-hour', 10080: 'Weekly'}.get(duration, name)
            print(label, 'N/A' if remaining is None else f'{remaining:g}%', 'reset in', countdown(reset, time.time()))
        credits = limits['credits']
        bal = credits['balance']
        precision = config.get('display',{}).get('credit_decimal_places',0)
        if type(precision) is not int or not 0 <= precision <= 10:
            p.error('invalid credit precision')
        print('Credits:', 'Unlimited' if credits['unlimited'] is True else 'N/A' if bal is None else f'{Decimal(bal):.{precision}f}')
        count = snap['reset_credits']['available_count']
        print('Reset credits:', 'N/A' if count is None else count)
        for entry in snap['reset_credits']['entries'] or []:
            expiry = entry['expires_at']
            if expiry is not None:
                print('  Expiry:', datetime.fromtimestamp(expiry, timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))
    print('Last successful update:', 'N/A' if last is None else countdown(time.time(), last)+' ago')
    if state.get('error'):
        print('Collector error:', state['error'])
    return 1 if stale or state.get('status','pending') != 'ok' else 0

if __name__ == '__main__':
    raise SystemExit(main())
