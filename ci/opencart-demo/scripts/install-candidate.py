#!/usr/bin/env python3
"""Install into a new candidate, never promote it. JSON credentials arrive on stdin."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile
import manufacturer_images
import session_overlay

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--zip', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--php', default='php')
    args = parser.parse_args()
    secrets = json.load(sys.stdin)
    candidate = args.candidate.resolve()
    if candidate.exists() and not (candidate / '.opencart-package.json').is_file():
        raise ValueError('candidate already exists and has no installation marker')
    # The complete archive is verified before extraction or a repeated-run check.
    subprocess.run([sys.executable, str(ROOT / 'scripts' / 'verify-package.py'), str(args.zip)], check=True)
    manifest = json.loads((ROOT / 'opencart-package.json').read_text(encoding='utf-8-sig'))
    marker = candidate / '.opencart-package.json'
    expected_marker = {'version': manifest['version'], 'sha256': manifest['sha256'],
                       'session_overlay_sha256': session_overlay.OVERLAY_SHA256}
    if candidate.exists():
        if not marker.is_file() or json.loads(marker.read_text(encoding='utf-8')) != expected_marker:
            raise ValueError('candidate marker or session overlay revision mismatch; no update attempted')
        manufacturer_images.images(candidate / 'upload')
        session_overlay.verify(candidate / 'upload')
        derived = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'demo-manifest.py'), str(args.zip)], check=True, text=True, stdout=subprocess.PIPE)
        expected = json.loads(derived.stdout)['product_to_store']['pairs']
        verification = dict(secrets, expected_product_store_pairs=expected)
        result = subprocess.run([args.php, str(ROOT / 'scripts' / 'verify-existing.php'), str(candidate)], input=json.dumps(verification), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0: raise RuntimeError('existing candidate verification failed; no files or data were changed')
        print('Existing candidate verified without reinstalling')
        return
    candidate.mkdir(mode=0o700, parents=False)
    with zipfile.ZipFile(args.zip) as archive:
        for info in archive.infolist():
            if info.filename.startswith('upload/'):
                archive.extract(info, candidate)
    webroot = candidate / 'upload'
    manufacturer_images.images(webroot, install=True)
    session_overlay.apply(webroot)
    for destination in ('config.php', 'admin/config.php'):
        dest = webroot / destination
        shutil.copyfile(dest.with_name('config-dist.php'), dest)
        os.chmod(dest, 0o600)
    installer = webroot / 'install' / 'cli_install.php'
    result = subprocess.run([args.php, str(ROOT / 'scripts' / 'install-wrapper.php'), str(installer)], input=json.dumps(secrets), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0 or 'SUCCESS!' not in result.stdout:
        raise RuntimeError('installer failed; candidate not published; inspect isolated environment')
    for name in ('config.php', 'admin/config.php'):
        if (webroot / name).stat().st_size == 0: raise RuntimeError('installer produced an empty config file')
    # Keep runtime data and the vendor subtree outside the served upload directory.
    storage = candidate / 'storage'
    shutil.move(str(webroot / 'system' / 'storage'), str(storage))
    storage_php = str(storage.resolve()).replace('\\', '/').replace("'", "\\'") + '/'
    for name in ('config.php', 'admin/config.php'):
        config = webroot / name
        text = config.read_text(encoding='utf-8')
        original = "define('DIR_STORAGE', DIR_SYSTEM . 'storage/');"
        if text.count(original) != 1: raise RuntimeError('unexpected storage definition; candidate not published')
        config.write_text(text.replace(original, "define('DIR_STORAGE', '" + storage_php + "');"), encoding='utf-8')
        os.chmod(config, 0o600)
    marker.write_text(json.dumps(expected_marker), encoding='utf-8')
    os.chmod(marker, 0o600)
    print('Candidate installed; further checks and private web-server protection are required')


if __name__ == '__main__':
    try: main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        print('ERROR:', exc, file=sys.stderr)
        sys.exit(1)



