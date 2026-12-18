import fcntl
from contextlib import contextmanager
import json
import stat
import os
import tempfile
from pathlib import Path

class Storage:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def lock(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(str(self.path)+".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def load(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd) as f:
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > 2 * 1024 * 1024:
                    raise ValueError('invalid_state')
                try:
                    value = json.load(f)
                except RecursionError:
                    raise ValueError('invalid_state') from None
            validate_state(value)
            return value
        except FileNotFoundError:
            return None

    def save(self, value):
        payload = encode_state(value)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.snapshot-')
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

def validate_snapshot(snap):
    from .models import balance, integer, identifier

    def check(value, validator):
        if value is not None and not validator(value):
            raise ValueError('invalid_state')

    def fields(value, names):
        if not isinstance(value, dict) or set(value) != set(names.split()):
            raise ValueError('invalid_state')

    def ident(v): return identifier(v) is not None
    def uint(v): return integer(v) is not None
    def flag(v): return type(v) is bool
    def percent(v): return type(v) in (int, float) and 0 <= v <= 100

    def group(g):
        fields(g, 'limit_id plan primary secondary credits spend_control_reached rate_limit_reached_type normal_model_slug')
        for k in ('limit_id', 'plan', 'rate_limit_reached_type', 'normal_model_slug'):
            check(g[k], ident)
        check(g['spend_control_reached'], flag)
        for k in ('primary', 'secondary'):
            w = g[k]
            if w is None: continue
            fields(w, 'used_percent remaining_percent duration_minutes resets_at')
            u, r = w['used_percent'], w['remaining_percent']
            check(u, percent); check(r, percent)
            if r != (None if u is None else 100-u):
                raise ValueError('invalid_state')
            check(w['duration_minutes'], uint); check(w['resets_at'], uint)
        c = g['credits']
        fields(c, 'has_credits unlimited balance')
        check(c['has_credits'], flag); check(c['unlimited'], flag)
        check(c['balance'], lambda v: balance(v) is not None)

    fields(snap, 'provider ordinary_usage_allowed limits limit_groups reset_credits')
    if snap['provider'] != 'openai': raise ValueError('invalid_state')
    check(snap['ordinary_usage_allowed'], flag)
    group(snap['limits'])
    groups = snap['limit_groups']
    if not isinstance(groups, dict): raise ValueError('invalid_state')
    for k, g in groups.items():
        if not ident(k): raise ValueError('invalid_state')
        group(g)
    reset = snap['reset_credits']
    fields(reset, 'available_count entries')
    check(reset['available_count'], uint)
    check(reset['entries'], lambda v: isinstance(v, list))
    for e in reset['entries'] or []:
        fields(e, 'type status granted_at expires_at')
        check(e['type'], ident); check(e['status'], ident)
        check(e['granted_at'], uint); check(e['expires_at'], uint)


def validate_state(value):
    if not isinstance(value, dict) or type(value.get('schema_version')) is not int or value.get('schema_version') != 1:
        raise ValueError('invalid_state')
    failures = value.get('failures')
    if type(failures) is not int or not 0 <= failures <= 30:
        raise ValueError('invalid_state')
    for key in ('last_attempt', 'last_success', 'response_seconds'):
        number = value.get(key)
        if number is not None and (type(number) not in (int, float) or not 0 <= number <= 253402300799):
            raise ValueError('invalid_state')
    if set(value) - {'schema_version', 'snapshot', 'last_success', 'last_attempt', 'failures', 'status', 'error', 'response_seconds'}:
        raise ValueError('invalid_state')
    if value.get('error') not in (None, 'timeout', 'process_start_failed', 'connection_closed', 'invalid_response', 'unexpected_server_request', 'rpc_failed', 'invalid_or_unavailable_response', 'authentication_required', 'rate_limited', 'invalid_snapshot'):
        raise ValueError('invalid_state')
    if value.get('status') not in (None, 'ok', 'error'):
        raise ValueError('invalid_state')
    if value.get('snapshot') is not None:
        validate_snapshot(value['snapshot'])
    import time
    for key in ('last_attempt', 'last_success'):
        if value.get(key) is not None and value[key] > time.time() + 5:
            raise ValueError('invalid_state')
    if value.get('status') == 'ok' and (value.get('snapshot') is None or value.get('last_success') is None or value.get('error') is not None or failures != 0):
        raise ValueError('invalid_state')
    snapshot = value.get('snapshot')
    success = value.get('last_success')
    attempt = value.get('last_attempt')
    status = value.get('status')
    if (snapshot is None) != (success is None):
        raise ValueError('invalid_state')
    if status in ('ok', 'error') and attempt is None:
        raise ValueError('invalid_state')
    if status == 'error' and (not value.get('error') or failures == 0):
        raise ValueError('invalid_state')
    if status != 'error' and value.get('error') is not None:
        raise ValueError('invalid_state')
    if snapshot is not None and status not in ('ok', 'error'):
        raise ValueError('invalid_state')


def encode_state(value):
    validate_state(value)
    payload = json.dumps(value, allow_nan=False, indent=2) + '\n'
    if len(payload.encode('utf-8')) > 2 * 1024 * 1024:
        raise ValueError('invalid_state')
    return payload
