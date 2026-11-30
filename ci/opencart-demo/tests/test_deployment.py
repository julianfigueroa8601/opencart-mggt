import importlib.util
from pathlib import Path
from ssl import SSLCertVerificationError
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/deploy-node02.py'
SPEC = importlib.util.spec_from_file_location('deploy_node02', SCRIPT)
DEPLOY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEPLOY)


class DeploymentTests(unittest.TestCase):
    def test_localization_requires_both_switches_and_rendered_spanish(self):
        base = 'https://node02.example-tailnet.ts.net/'
        switches = b'<span data-code="es-cl"></span><span data-code="GTQ"></span>'
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, switches), (200, b'<html dir="ltr" lang="es-cl">'),
        ]):
            self.assertTrue(DEPLOY.storefront_localized(base))
        with patch.object(DEPLOY, 'request', side_effect=[
            (200, switches), (200, b'<html dir="ltr" lang="en-gb">'),
        ]):
            self.assertFalse(DEPLOY.storefront_localized(base))

    def test_localization_invalidation_preserves_unrelated_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory).resolve()
            cache = release / 'storage/cache'
            cache.mkdir(parents=True)
            files = [cache / f'cache.{key}.{32 * "a"}.123' for key in ('language', 'currency', 'product')]
            for path in files:
                path.touch()
            DEPLOY.invalidate_localization_cache(release)
            self.assertEqual(list(cache.iterdir()), [files[-1]])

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
