"""Read knockouts from the BUPC points website (Firebase) so the kiosk can
uncheck eliminated players automatically.

The points website stores tournaments in Cloud Firestore. Every time someone
clicks "Add Knockout" on an active tournament there, the busted player is
added to that tournament's results. This module only reads that list; it never
writes to the points website.

Turn it on by setting POINTS_FIREBASE_PROJECT_ID (for example in Streamlit
Secrets). POINTS_FIREBASE_API_KEY is optional.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

CACHE_SECONDS = 5
ERROR_BACKOFF_SECONDS = 30
_cache = {'at': 0.0, 'key': None, 'value': None, 'error': None}
_lock = threading.Lock()


def project_id():
    value = (os.environ.get('POINTS_FIREBASE_PROJECT_ID') or '').strip()
    return '' if value.lower() in ('', 'off', 'none', 'false') else value


def enabled():
    return bool(project_id())


def _value(field):
    """Convert one Firestore REST value into plain Python."""
    if not isinstance(field, dict):
        return None
    if 'stringValue' in field: return field['stringValue']
    if 'booleanValue' in field: return field['booleanValue']
    if 'integerValue' in field: return int(field['integerValue'])
    if 'doubleValue' in field: return float(field['doubleValue'])
    if 'arrayValue' in field:
        return [_value(v) for v in field['arrayValue'].get('values', [])]
    if 'mapValue' in field:
        return {k: _value(v) for k, v in field['mapValue'].get('fields', {}).items()}
    return None


def parse_tournaments(response):
    """Turn a Firestore runQuery response into simple tournament dicts."""
    tournaments = []
    for item in response or []:
        document = item.get('document') if isinstance(item, dict) else None
        if not document:
            continue
        fields = {k: _value(v) for k, v in document.get('fields', {}).items()}
        results = fields.get('results') or []
        names = [r.get('name') for r in results
                 if isinstance(r, dict) and isinstance(r.get('name'), str) and r['name'].strip()]
        tournaments.append({'id': document.get('name', '').rsplit('/', 1)[-1],
                            'name': fields.get('name') or 'Untitled tournament',
                            'type': fields.get('type') or '',
                            'eliminated': names})
    return tournaments


def _fetch(project):
    url = ('https://firestore.googleapis.com/v1/projects/' + urllib.parse.quote(project)
           + '/databases/(default)/documents:runQuery')
    key = (os.environ.get('POINTS_FIREBASE_API_KEY') or '').strip()
    if key:
        url += '?key=' + urllib.parse.quote(key)
    body = json.dumps({'structuredQuery': {
        'from': [{'collectionId': 'tournaments'}],
        'where': {'fieldFilter': {'field': {'fieldPath': 'isActive'}, 'op': 'EQUAL',
                                  'value': {'booleanValue': True}}}}}).encode()
    request = urllib.request.Request(url, data=body, method='POST',
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=6) as response:
        return parse_tournaments(json.loads(response.read().decode()))


def active_tournaments():
    """Active tournaments on the points website. Raises ValueError on failure."""
    project = project_id()
    if not project:
        return []
    with _lock:
        age = time.time() - _cache['at']
        if _cache['key'] == project:
            # After an error, wait before asking again instead of hammering Google.
            if _cache['error'] and age < ERROR_BACKOFF_SECONDS:
                raise ValueError(_cache['error'])
            if not _cache['error'] and age < CACHE_SECONDS:
                return _cache['value']
    try:
        value, message = _fetch(project), None
    except urllib.error.HTTPError as error:
        message = f'Points website refused the request (HTTP {error.code}).'
        try:
            detail = json.loads(error.read().decode()).get('error', {}).get('message', '')
        except (ValueError, OSError, AttributeError):
            detail = ''
        if detail:
            message += ' ' + detail[:200]
        if error.code == 429 and not os.environ.get('POINTS_FIREBASE_API_KEY'):
            message += ' Add POINTS_FIREBASE_API_KEY to the app Secrets.'
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        message = 'Could not reach the points website. Will retry automatically.'
    with _lock:
        _cache.update(at=time.time(), key=project, value=None if message else value, error=message)
    if message:
        raise ValueError(message)
    return value
