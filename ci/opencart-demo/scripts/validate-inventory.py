#!/usr/bin/env python3
"""Validate an allowlisted target; JSON is a valid subset of YAML."""
import json
import os
import pathlib
import re
import sys
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent


def validate(target, ready=False):
    if target not in ('node02', 'mggt'):
        raise ValueError('invalid TARGET')
    path = pathlib.Path(os.environ['INVENTORY_FILE']) if os.environ.get('INVENTORY_FILE') else ROOT / 'deploy' / 'targets' / (target + '.example.yml')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('target') != target:
        raise ValueError('inventory target does not match TARGET')
    url = urlsplit(data.get('store_url', ''))
    if url.scheme != 'https' or not url.hostname or url.path != '/' or url.query or url.fragment or url.username or url.password:
        raise ValueError('store_url must be an HTTPS origin ending in /')
    if url.hostname != data.get('hostname'):
        raise ValueError('store_url host must match hostname')
    creds = data.get('credentials', {})
    if any(not re.fullmatch(r'[a-zA-Z0-9_.-]+', creds.get(k, '')) for k in ('ssh', 'database', 'admin')):
        raise ValueError('invalid credential references')
    if ready:
        db = data.get('database', {})
        missing = [k for k, v in {'release_dir': data.get('release_dir'), 'database.host': db.get('host'), 'database.name': db.get('name'), 'private_candidate_url': data.get('private_candidate_url')}.items() if not v]
        if not data.get('credential_ids_confirmed') or not data.get('agent_access_confirmed'):
            missing.append('confirmed credential IDs and agent access')
        if missing:
            raise ValueError('not ready: ' + ', '.join(missing))
        if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', data['release_dir']) or '..' in pathlib.PurePosixPath(data['release_dir']).parts:
            raise ValueError('invalid release directory')
        if not re.fullmatch(r'[A-Za-z0-9_]+', db['name']) or not re.fullmatch(r'[A-Za-z0-9_]+', db['prefix']):
            raise ValueError('invalid database name or prefix')
        candidate = urlsplit(data['private_candidate_url'])
        if (target == 'mggt' and data['private_candidate_url'] != 'http://127.0.0.1:18083/') or (target == 'node02' and (candidate.scheme != 'https' or candidate.hostname != url.hostname or candidate.path != '/' or candidate.query or candidate.fragment)):
            raise ValueError('candidate must use the same HTTPS host and root path')
    return data


if __name__ == '__main__':
    try:
        if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != '--ready'):
            raise ValueError('usage: validate-inventory.py TARGET [--ready]')
        validate(sys.argv[1], len(sys.argv) == 3)
        print('Inventory valid for ' + sys.argv[1])
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print('ERROR:', exc, file=sys.stderr)
        sys.exit(1)

