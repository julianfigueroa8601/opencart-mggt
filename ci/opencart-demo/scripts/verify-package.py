#!/usr/bin/env python3
"""Verify the pinned distribution before extracting it."""
import hashlib
import json
import pathlib
import sys
import zipfile


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: verify-package.py PACKAGE.zip')
    manifest = json.loads((pathlib.Path(__file__).resolve().parent.parent / 'opencart-package.json').read_text(encoding='utf-8-sig'))
    archive = pathlib.Path(sys.argv[1])
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != manifest['sha256']:
        raise SystemExit('ERROR: SHA-256 mismatch')
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        if len(names) != len(set(names)):
            raise SystemExit('ERROR: duplicate archive members')
        for name in names:
            path = pathlib.PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name:
                raise SystemExit('ERROR: unsafe archive member')
        missing = set(manifest['required_files']) - set(names)
        if missing:
            raise SystemExit('ERROR: missing required files: ' + ', '.join(sorted(missing)))
        invalid = package.testzip()
        if invalid:
            raise SystemExit('ERROR: corrupt archive member: ' + invalid)
    print('Verified OpenCart ' + manifest['version'] + ': SHA-256 and archive structure')


if __name__ == '__main__':
    main()

