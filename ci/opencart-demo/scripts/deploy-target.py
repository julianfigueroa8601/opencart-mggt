#!/usr/bin/env python3
"""Verify or publish the fixed OpenCart demo on the dedicated node02 agent."""
import argparse
from contextlib import contextmanager
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import uuid
import xml.etree.ElementTree as ET

CI = Path(__file__).resolve().parent.parent
ROOT = Path('/srv/opencart-demo')
RUNTIME = Path('/etc/opencart-demo/deploy.json')
CANDIDATE_URL = 'http://127.0.0.1:18083/'
BACKEND_URL = 'http://127.0.0.1:18082/'
HEALTH_PATH = '__opencart_demo_health'
VERSION = '4.1.0.4'
LIVE_DB = 'opencart_demo'
REHEARSAL_PREFIX = 'opencart_rehearsal_'
PROFILES = {
    'node02': dict(host='node02', live='opencart_demo', prefix='opencart_rehearsal_', label='opencart-node02'),
    'mggt': dict(host='vmi3807014', live='opencart_demo_mggt', prefix='opencart_mggt_rehearsal_', label='opencart-mggt'),
}
TARGET = 'node02'
EXPECTED_BROWSER_CASES = 22
EXPECTED_SESSION_CASES = 3


class DeployError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), CI / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


spanish_assets = load_script('spanish_assets')
currency_overlay = load_script('storefront_currency_overlay')


def run(command, **options):
    return subprocess.run(command, cwd=CI, check=True, text=True, **options)


def valid_origin(target, url):
    return (url.scheme == 'https' and url.path == '/' and not url.query and not url.fragment
            and url.netloc == url.hostname and
            (bool(re.fullmatch(r'node02\.[a-z0-9-]+\.ts\.net', url.hostname or ''))
             if target == 'node02' else target == 'mggt' and url.hostname == 'modaguzzygt.com'))


def read_settings():
    import grp

    # Reject alternate paths, symlinks and unexpectedly broad access. Keep
    # secrets in this process and the children that receive them on stdin.
    parent = RUNTIME.parent.stat()
    if RUNTIME.parent.is_symlink() or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise DeployError('Runtime configuration directory must be root-owned')
    descriptor = os.open(RUNTIME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, encoding='utf-8') as handle:
        permissions = os.fstat(handle.fileno())
        if (not stat.S_ISREG(permissions.st_mode) or permissions.st_uid != 0
                or permissions.st_gid != grp.getgrnam('jenkins-oc').gr_gid
                or stat.S_IMODE(permissions.st_mode) != 0o640):
            raise DeployError('Runtime configuration must be root:jenkins-oc 0640')
        settings = json.load(handle)
    url = urlsplit(settings['store_url'])
    if (settings['target'] != TARGET or settings['web_group'] != 'opencart-web'
            or not valid_origin(TARGET, url)):
        raise DeployError('Unexpected target, web group or canonical HTTPS origin')
    live = settings['database']['live']
    rehearsal = settings['database']['rehearsal']
    if (live['name'] != PROFILES[TARGET]['live'] or rehearsal['name_prefix'] != PROFILES[TARGET]['prefix']
            or live['username'] == rehearsal['username']):
        raise DeployError('Live and rehearsal databases must use independent scopes')
    for values, fields in ((live, ('username', 'password')), (rehearsal, ('username', 'password')),
                           (settings['admin'], ('username', 'email', 'password'))):
        if any(not isinstance(values[key], str) or not values[key] or values[key].startswith('--')
               for key in fields):
            raise DeployError('Required runtime credential field is missing or invalid')
    if not 12 <= len(settings['admin']['password']) <= 20:
        raise DeployError('The existing OpenCart installer requires an admin password of 12–20 characters for this demo')
    browser = Path(settings['browser_path'])
    if not browser.is_absolute() or not browser.is_file() or not os.access(browser, os.X_OK):
        raise DeployError('The pinned system browser is not available')
    return settings


def preflight():
    import grp
    import pwd

    uid = os.geteuid()
    if (uid == 0 or pwd.getpwuid(uid).pw_name != 'jenkins-oc'
            or socket.gethostname().split('.')[0] != PROFILES[TARGET]['host']
            or os.environ.get('TARGET') != TARGET
            or PROFILES[TARGET]['label'] not in os.environ.get('NODE_LABELS', '').split()):
        raise DeployError('Target, agent label and local identity must match')
    if grp.getgrnam('opencart-web').gr_gid not in ({os.getegid()} | set(os.getgroups())):
        raise DeployError('Dedicated agent cannot share candidate files with the web worker')
    for directory in (ROOT, ROOT / 'releases'):
        if (directory.resolve(strict=True) != directory or not directory.is_dir()
                or directory.stat().st_uid != uid or directory.stat().st_mode & 0o022):
            raise DeployError('Release root and directly owned releases directory are required')
    for executable in ('php', 'node', 'npm'):
        if shutil.which(executable) is None:
            raise DeployError(f'Required tool is missing: {executable}')


@contextmanager
def exclusive_deployment():
    import fcntl

    lock_file = os.open(ROOT / '.deployment.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_file, 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(ROOT / '.first-publication-pending'):
            raise DeployError('A publication was interrupted. Inspect its journal before retrying')
        if os.path.lexists(ROOT / 'candidate'):
            raise DeployError('A candidate pointer already exists. Inspect it before retrying')
        yield


def request(base, path=''):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(base + path), timeout=15) as response:
            return response.status, response.read(1024 * 1024)
    except HTTPError as exc:
        exc.close()
        return exc.code, b''


def health(base, role):
    expected = f'opencart-demo:{TARGET}:{role}\n'.encode()
    try:
        response = request(base, HEALTH_PATH)
    except (TimeoutError, URLError) as error:
        reason = error.reason if isinstance(error, URLError) else error
        if not base.startswith('https://') or not isinstance(reason, TimeoutError):
            raise
        response = request(base, HEALTH_PATH)
    if response != (200, expected):
        raise DeployError(f'Expected dedicated {role} endpoint did not respond')


def expect_absent_publication(store_url):
    # Verify the actual HTTPS origin and its dedicated loopback backend before
    # the live database can be initialized or the first pointer activated.
    health(BACKEND_URL, 'final')
    health(store_url, 'final')
    if request(BACKEND_URL)[0] != 404:
        raise DeployError('Unpublished backend must return HTTP 404')
    if TARGET == 'node02':
        if request(store_url)[0] != 404:
            raise DeployError('Unpublished final vhost must return HTTP 404')
    else:
        check_original(store_url, include_root=True)


def check_original(store_url, include_root=False):
    expected = {'hola.php': 'ca8f60b2cc7f05837d98b208b57fb6481553fc5f1219d59618fd025002a66f5c'}
    if include_root:
        expected[''] = '6faef4d5d777fdcaa653766b0ac8b9ed32d0fd87f7dcd79f02ff524dd1b0eb69'
    for path, digest in expected.items():
        code, body = request(store_url, path)
        if code != 200 or hashlib.sha256(body).hexdigest() != digest:
            raise DeployError('Original public response changed: ' + (path or '/'))


def smoke(base):
    code, storefront = request(base)
    if code != 200 or b'id="logo"' not in storefront or b'name="search"' not in storefront:
        raise DeployError('Storefront smoke check failed')
    if base.encode() not in storefront:
        raise DeployError('Storefront does not use its expected origin')
    code, admin = request(base, 'admin/')
    if code != 200 or b'id="input-username"' not in admin or b'id="input-password"' not in admin:
        raise DeployError('Administrative login smoke check failed')
    code, image = request(base, 'image/catalog/demo/htc_logo.jpg')
    if code != 200 or not image.startswith(b'\xff\xd8\xff'):
        raise DeployError('Known catalog image could not be served')
    for path in ('install/', 'config.php', 'admin/config.php', 'system/storage/', 'storage/'):
        if request(base, path)[0] not in (403, 404):
            raise DeployError(f'Internal path is not protected: {path}')


def database_action(operation, values):
    return run(['php', str(CI / 'scripts/database-lifecycle.php'), operation],
               input=json.dumps(values), stdout=subprocess.PIPE).stdout


def installer_input(account, db_name, base, admin):
    return dict(admin, target=TARGET, http_server=base, language='en-gb', db_hostname='127.0.0.1',
                db_port='33306', db_prefix='oc_', db_database=db_name,
                db_username=account['username'], db_password=account['password'])


def install(package, destination, values):
    run([sys.executable, str(CI / 'scripts/install-candidate.py'), '--zip', str(package),
         '--candidate', str(destination)], input=json.dumps(values))


def verify_catalog(destination, values, manifest):
    try:
        run(['php', str(CI / 'scripts/verify-demo.php'), str(destination / 'upload')],
            input=json.dumps(dict(values, manifest=manifest)), capture_output=True)
    except subprocess.CalledProcessError as exc:
        raise DeployError('Fresh database or image files differ from the pinned demo manifest') from exc
    print('Full demo catalog and linked image files verified', flush=True)


def localization_ready(release, values, spanish_zip):
    result = subprocess.run(['php', str(CI / 'scripts/configure-localization.php'), 'check'],
                            cwd=CI, text=True, input=json.dumps(values))
    if result.returncode == 3:
        return False
    if result.returncode != 0:
        raise DeployError('Cannot verify language and currency configuration')
    webroot = release / 'upload'
    language_current = spanish_assets.verify(spanish_zip, webroot, allow_previous=True)
    currency_current = currency_overlay.is_current(webroot)
    return language_current and currency_current


def apply_localization(release, values, spanish_zip):
    # Stage pinned language files and the storefront-only currency fallback
    # before enabling their defaults in the database.
    webroot = release / 'upload'
    currency_overlay.is_current(webroot)
    spanish_assets.apply(spanish_zip, webroot)
    currency_overlay.apply(webroot)
    run(['php', str(CI / 'scripts/configure-localization.php'), 'apply'], input=json.dumps(values))
    if not localization_ready(release, values, spanish_zip):
        raise DeployError('Language or currency is incomplete after configuration')


def invalidate_localization_cache(release):
    directory = release / 'storage/cache'
    if directory.resolve(strict=True) != directory or not directory.is_dir():
        raise DeployError('Unexpected path for the OpenCart localization cache')
    names = re.compile(r'cache\.(?:(?:language|currency)\.[0-9a-f]{32}|setting(?:\.(?:[0-9]+|[0-9a-f]{32}))?)\.[0-9]+')
    for path in directory.iterdir():
        if not names.fullmatch(path.name):
            continue
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            raise DeployError('Unexpected OpenCart localization cache entry')
        path.unlink(missing_ok=True)


def storefront_localized(base):
    code, index = request(base)
    if code != 200:
        raise DeployError('Storefront did not load while checking language and currency')
    options = (b'data-code="es-cl"', b'data-code="en-gb"', b'data-code="GTQ"', b'data-code="USD"')
    if any(option not in index for option in options):
        return False
    # Requests send no cookies. The anonymous storefront must display GTQ,
    # and the storefront and admin must use the pack's two-letter HTML language.
    currency_form = re.search(br'<form\s+id="form-currency"[^>]*>(.*?)</form>', index, re.DOTALL)
    if (not currency_form or b'<strong>Q</strong>' not in currency_form.group(1)
            or not re.search(br'<html\b[^>]*\s+lang="es"', index)):
        return False
    code, admin = request(base, 'admin/')
    return code == 200 and re.search(br'<html\b[^>]*\s+lang="es"', admin) is not None


def verify_storefront_localization(base, release):
    if storefront_localized(base):
        return
    # Recover if a previous run committed the additive database change but
    # stopped before invalidating the derived cache. Existing data is untouched.
    invalidate_localization_cache(release)
    # Allow PHP's short opcode revalidation interval after atomic replacement.
    for wait in (0, 2, 3):
        if wait:
            time.sleep(wait)
        if storefront_localized(base):
            return
    raise DeployError('Expected Spanish and GTQ defaults are not visible')


def share_release(release):
    """Make code readable and give the web worker only the runtime write paths."""
    import grp

    writable = {release / 'storage' / name for name in
                ('backup', 'cache', 'download', 'logs', 'marketplace', 'session', 'upload')}
    writable.update(release / 'upload' / 'image' / name for name in ('cache', 'catalog'))
    (release / 'upload/image/cache').mkdir(exist_ok=True)
    group = grp.getgrnam('opencart-web').gr_gid
    for directory, subdirectories, files in os.walk(release):
        directory = Path(directory)
        shared = any(directory == item or item in directory.parents for item in writable)
        if any((directory / name).is_symlink() for name in subdirectories):
            raise DeployError('Unexpected symlink in new release')
        os.chown(directory, -1, group)
        directory.chmod(0o2770 if shared else 0o2750)
        for filename in files:
            path = directory / filename
            if path.is_symlink() or not path.is_file():
                raise DeployError('Unexpected regular file in new release')
            os.chown(path, -1, group)
            path.chmod(0o660 if shared else 0o640)


def prepare_persistent_permissions(release):
    marker = release / '.web-permissions-ready'
    if os.path.lexists(marker):
        if marker.is_symlink() or not marker.is_file():
            raise DeployError('Invalid persistent web-permissions marker')
        return
    share_release(release)
    # A retry after a failed HTTPS postcheck must not chmod runtime files
    # already created and owned by the PHP-FPM worker in this release.
    with marker.open('x', encoding='utf-8') as handle:
        handle.write('ready\n')


def run_acceptance(release, report, settings, test_admin):
    test_env = dict(os.environ, OPENCART_DISPOSABLE_WEBROOT=str(release / 'upload'))
    result = run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                  '-p', 'test_session_integration.py'], env=test_env, capture_output=True)
    if f'Ran {EXPECTED_SESSION_CASES} tests' not in result.stderr or not result.stderr.endswith('\nOK\n'):
        raise DeployError('Expected session integration tests did not all run and pass')
    print(f'{EXPECTED_SESSION_CASES} real MariaDB session integration tests passed', flush=True)
    run(['npm', 'ci', '--include=dev', '--ignore-scripts', '--no-audit', '--no-fund'])
    credentials = report / '.test-credentials.json'
    descriptor = os.open(credentials, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(dict(username=test_admin['username'], password=test_admin['password']), handle)
        raw_junit = report / '.raw-e2e.xml'
        browser_env = dict(os.environ, CANDIDATE_URL=CANDIDATE_URL, DISPOSABLE_ALLOW_HTTP='1',
                           PLAYWRIGHT_BROWSER_PATH=settings['browser_path'], TEST_CREDENTIALS_FILE=str(credentials),
                           OPENCART_JUNIT_FILE=str(raw_junit))
        try:
            browser = subprocess.run(['npm', 'run', 'test:e2e', '--', '--workers=1',
                                      '--output', str(report / 'browser')], cwd=CI, env=browser_env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if not raw_junit.is_file():
                raise DeployError('Playwright did not generate a test report')
            cases, failed = sanitize_junit(raw_junit, report / 'e2e.xml')
        finally:
            raw_junit.unlink(missing_ok=True)
        if browser.returncode or cases < EXPECTED_BROWSER_CASES or failed:
            raise DeployError(f'Playwright gate failed: {cases} reported, {failed} failed or skipped')
        print(f'{cases} Playwright tests passed', flush=True)
    finally:
        credentials.unlink()


def sanitize_junit(raw, output):
    # Preserve test names and outcomes. Assertion logs may include session
    # tokens, cookies or form contents and are never published.
    root = ET.parse(raw).getroot()
    clean = ET.Element('testsuites')
    count = failures = 0
    for suite in root.iter('testsuite'):
        copy = ET.SubElement(clean, 'testsuite', {key: value for key, value in suite.attrib.items()
                            if key in ('name', 'tests', 'failures', 'errors', 'skipped', 'time')})
        for case in suite.findall('testcase'):
            count += 1
            item = ET.SubElement(copy, 'testcase', {key: value for key, value in case.attrib.items()
                                 if key in ('name', 'classname', 'time')})
            for category in ('failure', 'error', 'skipped'):
                if case.find(category) is not None:
                    failures += 1
                    ET.SubElement(item, category, {'message': 'See the isolated Playwright test source for this case'})
    ET.ElementTree(clean).write(output, encoding='utf-8', xml_declaration=True)
    return count, failures


def rehearse(settings, package, spanish_zip, report, manifest):
    nonce = uuid.uuid4().hex
    release = ROOT / 'releases' / f'rehearsal-{nonce}'
    link = ROOT / 'candidate'
    account = settings['database']['rehearsal']
    admin = {'username': 'demo_test_admin', 'email': 'test-admin@example.invalid',
             'password': 'Test9-' + secrets.token_hex(7)}
    values = installer_input(account, PROFILES[TARGET]['prefix'] + nonce, CANDIDATE_URL, admin)
    if os.path.lexists(release):
        raise DeployError('Random rehearsal release path already exists')
    database_action('create-rehearsal', values)
    try:
        install(package, release, values)
        verify_catalog(release, values, manifest)
        apply_localization(release, values, spanish_zip)
        share_release(release)
        link.symlink_to(release.relative_to(ROOT), target_is_directory=True)
        try:
            smoke(CANDIDATE_URL)
            verify_storefront_localization(CANDIDATE_URL, release)
            run_acceptance(release, report, settings, admin)
            orders_before = int(database_action('count-rehearsal-orders', values))
            if orders_before < 2:
                raise DeployError('Desktop and mobile rehearsal orders were not persisted')
            install(package, release, values)
            apply_localization(release, values, spanish_zip)
            if int(database_action('count-rehearsal-orders', values)) != orders_before:
                raise DeployError('Repeat installation changed the rehearsal order count')
            print('Existing installation and rehearsal orders survived a rerun', flush=True)
        finally:
            if not link.is_symlink() or link.resolve(strict=True) != release:
                raise DeployError('Candidate pointer changed during rehearsal')
            link.unlink()
    finally:
        try:
            database_action('drop-rehearsal', values)
        finally:
            # rmtree receives only our newly allocated direct child of releases.
            if release.exists() and release.resolve(strict=True) == release:
                shutil.rmtree(release)


def publish(settings, package, spanish_zip, release, manifest):
    values = installer_input(settings['database']['live'], PROFILES[TARGET]['live'], settings['store_url'], settings['admin'])
    existing_candidate = os.path.lexists(release)
    if not existing_candidate:
        database_action('check-live-empty', values)
    elif release.resolve(strict=True) != release:
        raise DeployError('Persistent release directory must be canonical')
    install(package, release, values)
    verify_catalog(release, values, manifest)
    if not localization_ready(release, values, spanish_zip):
        apply_localization(release, values, spanish_zip)
    prepare_persistent_permissions(release)
    invalidate_localization_cache(release)

    def postcheck():
        smoke(settings['store_url'])
        verify_storefront_localization(settings['store_url'], release)
        if TARGET == 'mggt':
            check_original(settings['store_url'])

    promotion = load_script('promote-first-linux')
    promotion.publish(ROOT, release, lambda: expect_absent_publication(settings['store_url']), postcheck)
    print('OpenCart demo verified at its canonical HTTPS origin', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('verify', 'deploy'))
    parser.add_argument('target', choices=tuple(PROFILES))
    parser.add_argument('version', choices=(VERSION,))
    parser.add_argument('--zip', required=True, type=Path)
    parser.add_argument('--spanish-zip', required=True, type=Path)
    parser.add_argument('--build-number', required=True)
    args = parser.parse_args()
    global TARGET
    TARGET = args.target
    if not re.fullmatch(r'[1-9][0-9]*', args.build_number):
        raise DeployError('Expected numeric Jenkins build number')
    preflight()
    settings = read_settings()
    package = args.zip.resolve(strict=True)
    spanish_zip = args.spanish_zip.resolve(strict=True)
    spanish_assets.verify_archive(spanish_zip)
    run([sys.executable, str(CI / 'scripts/verify-package.py'), str(package)])
    currency_overlay.verify_archive(package)
    manifest = json.loads(run([sys.executable, str(CI / 'scripts/demo-manifest.py'), str(package)],
                              capture_output=True).stdout)
    report = CI / 'test-results' / args.build_number
    report.mkdir(mode=0o700, parents=True)
    with exclusive_deployment():
        health(CANDIDATE_URL, 'candidate')
        release = ROOT / 'releases' / f'live-{VERSION}'
        current = ROOT / 'current'
        if args.mode == 'deploy':
            if os.path.lexists(current):
                if not current.is_symlink() or current.resolve(strict=True) != release:
                    raise DeployError('Existing publication requires explicit migration')
                health(BACKEND_URL, 'final')
                health(settings['store_url'], 'final')
                values = installer_input(settings['database']['live'], PROFILES[TARGET]['live'], settings['store_url'], settings['admin'])
                install(package, release, values)
                smoke(settings['store_url'])
                if TARGET == 'mggt':
                    check_original(settings['store_url'])
                if not localization_ready(release, values, spanish_zip):
                    rehearse(settings, package, spanish_zip, report, manifest)
                    apply_localization(release, values, spanish_zip)
                    invalidate_localization_cache(release)
                verify_storefront_localization(settings['store_url'], release)
                print('Existing release and localization verified without reinstalling', flush=True)
                return
            expect_absent_publication(settings['store_url'])
        rehearse(settings, package, spanish_zip, report, manifest)
        if args.mode == 'deploy':
            publish(settings, package, spanish_zip, release, manifest)
        else:
            print('Rehearsal completed with a separate disposable database', flush=True)


def terminate(_signum, _frame):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise DeployError('Interrupted by Jenkins')


if __name__ == '__main__':
    os.umask(0o027)
    signal.signal(signal.SIGTERM, terminate)
    try:
        main()
    except DeployError as error:
        print(f'Deployment blocked: {error}', file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, ET.ParseError) as error:
        # Do not echo raw process errors or the protected runtime JSON.
        print(f'Deployment blocked: {type(error).__name__}', file=sys.stderr)
        sys.exit(1)
