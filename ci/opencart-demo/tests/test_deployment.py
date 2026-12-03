import importlib.util
import os
from pathlib import Path
from ssl import SSLCertVerificationError
import tempfile
import unittest
import types
from urllib.parse import urlsplit
from unittest.mock import patch
from urllib.error import URLError
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/deploy-target.py'
SPEC = importlib.util.spec_from_file_location('deploy_node02', SCRIPT)
DEPLOY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEPLOY)


class DeploymentTests(unittest.TestCase):
    def test_origin_and_cross_profile_are_rejected(self):
        self.assertTrue(DEPLOY.valid_origin('mggt', urlsplit('https://modaguzzygt.com/')))
        for value in ('http://modaguzzygt.com/', 'https://wrong.example/', 'https://modaguzzygt.com:443/'):
            self.assertFalse(DEPLOY.valid_origin('mggt', urlsplit(value)))

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX identity APIs')
    def test_cross_profile_is_rejected_before_writes(self):
        with patch.object(DEPLOY, 'TARGET', 'mggt'), patch.object(DEPLOY.os, 'geteuid', return_value=1000), \
             patch('pwd.getpwuid', return_value=types.SimpleNamespace(pw_name='jenkins-oc')), \
             patch.object(DEPLOY.socket, 'gethostname', return_value='vmi3807014'), \
             patch.dict(os.environ, {'TARGET': 'node02', 'NODE_LABELS': 'opencart-linux opencart-mggt'}):
            with self.assertRaises(DEPLOY.DeployError):
                DEPLOY.preflight()

    def test_mggt_rejects_wrong_original_and_wrong_health(self):
        with patch.object(DEPLOY, 'TARGET', 'mggt'):
            with patch.object(DEPLOY, 'request', side_effect=[
                (200, b'opencart-demo:mggt:final\n'),
                (200, b'opencart-demo:node02:final\n'),
            ]), self.assertRaises(DEPLOY.DeployError):
                DEPLOY.expect_absent_publication('https://modaguzzygt.com/')
            with patch.object(DEPLOY, 'request', side_effect=[
                (200, b'opencart-demo:mggt:final\n'),
                (200, b'opencart-demo:mggt:final\n'), (404, b''),
                (200, b'wrong page'),
            ]), self.assertRaises(DEPLOY.DeployError):
                DEPLOY.expect_absent_publication('https://modaguzzygt.com/')

    def test_localization_requires_anonymous_spanish_and_selected_quetzales(self):
        base = 'https://node02.example-tailnet.ts.net/'
        storefront = (b'<html dir="ltr" lang="es"><span data-code="es-cl"></span>'
                      b'<span data-code="en-gb"></span><form id="form-currency">'
                      b'<strong>Q</strong><span data-code="GTQ"></span><span data-code="USD"></span></form></html>')
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, storefront), (200, b'<html dir="ltr" lang="es">'),
        ]) as request:
            self.assertTrue(DEPLOY.storefront_localized(base))
            self.assertEqual(request.call_args_list[0].args, (base,))
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, storefront), (200, b'<html dir="ltr" lang="en">'),
        ]):
            self.assertFalse(DEPLOY.storefront_localized(base))
        with patch.object(DEPLOY, 'request', return_value=(200, storefront.replace(b'<strong>Q', b'<strong>$'))):
            self.assertFalse(DEPLOY.storefront_localized(base))

    def test_localization_invalidation_preserves_unrelated_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory).resolve()
            cache = release / 'storage/cache'
            cache.mkdir(parents=True)
            files = [cache / f'cache.{key}.{32 * "a"}.123' for key in ('language', 'currency', 'product')]
            files.extend((cache / 'cache.setting.0.123', cache / 'cache.setting.123'))
            for path in files:
                path.touch()
            DEPLOY.invalidate_localization_cache(release)
            self.assertEqual(list(cache.iterdir()), [files[2]])

    @unittest.skipUnless(os.environ.get('OPENCART_ZIP'), 'Set OPENCART_ZIP to exercise the pinned overlay')
    def test_currency_overlay_replaces_only_the_pinned_controller(self):
        overlay = DEPLOY.currency_overlay
        archive = Path(os.environ['OPENCART_ZIP'])
        overlay.verify_archive(archive)
        with tempfile.TemporaryDirectory() as directory, zipfile.ZipFile(archive) as package:
            root = Path(directory).resolve()
            path = root / overlay.CONTROLLER
            path.parent.mkdir(parents=True)
            original = package.read('upload/' + overlay.CONTROLLER.as_posix())
            path.write_bytes(original)
            path.chmod(0o640)
            original_mode = path.stat().st_mode
            self.assertFalse(overlay.is_current(root))
            overlay.apply(root)
            self.assertTrue(overlay.is_current(root))
            expected = original.replace(overlay.UPSTREAM_FALLBACK, overlay.DISPLAY_FALLBACK)
            self.assertEqual(path.read_bytes(), expected)
            self.assertEqual(path.stat().st_mode, original_mode)
            modified_at = path.stat().st_mtime_ns
            overlay.apply(root)
            self.assertEqual(path.stat().st_mtime_ns, modified_at)
            path.write_bytes(b'<?php // unknown local changes\n')
            with self.assertRaises(ValueError):
                overlay.apply(root)
            self.assertEqual(path.read_bytes(), b'<?php // unknown local changes\n')

    def test_https_health_retries_timeout_without_accepting_bad_certificate(self):
        final = 'https://node02.example-tailnet.ts.net/'
        with patch.object(DEPLOY, 'request', side_effect=[
            URLError(TimeoutError('temporary timeout')),
            (200, b'opencart-demo:node02:final\n'),
        ]) as request:
            DEPLOY.health(final, 'final')
            self.assertEqual(request.call_count, 2)
        with patch.object(DEPLOY, 'request', side_effect=URLError(SSLCertVerificationError())) as request:
            with self.assertRaises(URLError):
                DEPLOY.health(final, 'final')
            self.assertEqual(request.call_count, 1)

    def test_unpublished_target_must_be_distinct_and_empty(self):
        final = 'https://node02.example-tailnet.ts.net/'
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, b'opencart-demo:node02:final\n'),
            (200, b'opencart-demo:node02:candidate\n'),
        ]):
            with self.assertRaises(DEPLOY.DeployError):
                DEPLOY.expect_absent_publication(final)
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, b'opencart-demo:node02:final\n'),
            (200, b'opencart-demo:node02:final\n'),
            (404, b''), (200, b'another storefront'),
        ]):
            with self.assertRaises(DEPLOY.DeployError):
                DEPLOY.expect_absent_publication(final)

    def test_junit_preserves_outcomes_without_session_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / 'raw.xml'
            report = Path(directory) / 'report.xml'
            raw.write_text('''<testsuites><testsuite name="desktop" tests="3">
                <testcase name="Home"/>
                <testcase name="Admin"><failure message="private-token">private-password</failure></testcase>
                <testcase name="Checkout"><skipped/><system-out>private-cookie</system-out></testcase>
            </testsuite></testsuites>''', encoding='utf-8')
            self.assertEqual(DEPLOY.sanitize_junit(raw, report), (3, 2))
            clean = report.read_text(encoding='utf-8')
            self.assertNotIn('private-', clean)
            for required in ('Home', 'Admin', 'Checkout', 'failure', 'skipped'):
                self.assertIn(required, clean)
