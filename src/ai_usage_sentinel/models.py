"""Allowlisted, JSON-compatible usage snapshots."""
from decimal import Decimal, InvalidOperation
import re


def obj(value):
    return value if isinstance(value, dict) else {}


def boolean(value):
    return value if type(value) is bool else None


def integer(value):
    return value if type(value) is int and 0 <= value <= 253402300799 else None


def identifier(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', value) else None


def balance(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,40}(\.[0-9]{1,40})?', value):
        return None
    try:
        return value if Decimal(value).is_finite() else None
    except InvalidOperation:
        return None


def window(value):
    if not isinstance(value, dict):
        return None
    used = value.get('usedPercent')
    if type(used) not in (int, float) or not 0 <= used <= 100:
        used = None
    return {'used_percent': used, 'remaining_percent': None if used is None else 100-used,
            'duration_minutes': integer(value.get('windowDurationMins')), 'resets_at': integer(value.get('resetsAt'))}


def group(value):
    c = obj(value.get('credits'))
    return {'limit_id': identifier(value.get('limitId')), 'plan': identifier(value.get('planType')),
            'primary': window(value.get('primary')), 'secondary': window(value.get('secondary')),
            'credits': {'has_credits': boolean(c.get('hasCredits')), 'unlimited': boolean(c.get('unlimited')), 'balance': balance(c.get('balance'))},
            'spend_control_reached': boolean(value.get('spendControlReached')),
            'rate_limit_reached_type': identifier(value.get('rateLimitReachedType')),
            'normal_model_slug': identifier(value.get('normalModelSlug'))}


def normalize(result):
    if not isinstance(result, dict) or not isinstance(result.get('rateLimits'), dict) or not result['rateLimits']:
        raise ValueError('missing_rate_limits')
    main = group(result['rateLimits'])
    if not any(w and w['used_percent'] is not None for w in (main['primary'], main['secondary'])):
        raise ValueError('missing_valid_usage')
    reset = obj(result.get('rateLimitResetCredits'))
    entries = reset.get('credits')
    return {'provider': 'openai', 'ordinary_usage_allowed': boolean(result.get('ordinaryUsageAllowed')),
            'limits': main, 'limit_groups': {k: group(v) for k,v in obj(result.get('rateLimitsByLimitId')).items() if identifier(k) and isinstance(v, dict)},
            'reset_credits': {'available_count': integer(reset.get('availableCount')), 'entries': [
                {'type': identifier(e.get('resetType')), 'status': identifier(e.get('status')), 'granted_at': integer(e.get('grantedAt')), 'expires_at': integer(e.get('expiresAt'))}
                for e in entries if isinstance(e, dict)] if isinstance(entries, list) else None}}
