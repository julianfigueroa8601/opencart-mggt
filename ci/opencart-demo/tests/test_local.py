import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
PYTHON = sys.executable
spec = importlib.util.spec_from_file_location('inventory', ROOT / 'scripts' / 'validate-inventory.py')
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class InventoryTests(unittest.TestCase):
    def test_closed_target_list(self):
        self.assertEqual(inventory.validate('mggt')['hostname'], 'modaguzzygt.com')
        with self.assertRaisesRegex(ValueError, 'invalid TARGET'):
            inventory.validate('unknown')
    def test_inventory_is_consistent_but_not_ready(self):
        data = inventory.validate('node02')
        self.assertEqual(data['store_url'], 'https://store.example.invalid/')
        with self.assertRaisesRegex(ValueError, 'not ready'):
            inventory.validate('node02', True)

    def test_target_path_traversal_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invalid TARGET'):
            inventory.validate('../node02')

    def test_bad_url_is_rejected(self):
        data = inventory.validate('node02')
        data['store_url'] = 'http://store.example.invalid/'
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'deploy' / 'targets').mkdir(parents=True)
            (root / 'deploy' / 'targets' / 'node02.example.yml').write_text(json.dumps(data))
            with patch.object(inventory, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'HTTPS'):
                    inventory.validate('node02')


class PackageTests(unittest.TestCase):
    def test_wrong_digest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = pathlib.Path(tmp) / 'bad.zip'
            archive.write_bytes(b'not the official package')
            p = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'verify-package.py'), str(archive)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('SHA-256 mismatch', p.stderr + p.stdout)

    @unittest.skipUnless(os.environ.get('OPENCART_ZIP'), 'Set OPENCART_ZIP to test the official distribution')
    def test_official_archive_passes(self):
        p = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'verify-package.py'), os.environ['OPENCART_ZIP']], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

class DemoManifestTests(unittest.TestCase):
    def test_parser_handles_quoted_commas_and_parentheses(self):
        spec = importlib.util.spec_from_file_location('demo_manifest', ROOT / 'scripts' / 'demo-manifest.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(list(module.tuples("(1,'hello, (world)'),(2,'test');", 0)), ["1,'hello, (world)'", "2,'test'"])

    @unittest.skipUnless(os.environ.get('OPENCART_ZIP'), 'Set OPENCART_ZIP to check the pinned data')
    def test_official_product_count(self):
        p = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'demo-manifest.py'), os.environ['OPENCART_ZIP']], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        manifest = json.loads(p.stdout)
        self.assertEqual(manifest['product']['count'], 19)
        self.assertEqual(manifest['product_to_store']['count'], 19)
class CandidateSafetyTests(unittest.TestCase):
    def test_existing_candidate_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = pathlib.Path(tmp) / 'candidate'
            candidate.mkdir()
            marker = candidate / 'keep'
            marker.write_text('untouched')
            p = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'install-candidate.py'), '--zip', 'missing.zip', '--candidate', str(candidate)], input='{}', capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(marker.read_text(), 'untouched')
            self.assertIn('candidate already exists', p.stderr)

    def test_invalid_archive_does_not_create_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / 'bad.zip'
            bad.write_bytes(b'invalid')
            candidate = pathlib.Path(tmp) / 'candidate'
            p = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'install-candidate.py'), '--zip', str(bad), '--candidate', str(candidate)], input='{}', capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(candidate.exists())

class ManufacturerImageTests(unittest.TestCase):
    def test_install_verify_and_detect_tampering(self):
        spec = importlib.util.spec_from_file_location('manufacturer_images', ROOT / 'scripts' / 'manufacturer_images.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            webroot = pathlib.Path(tmp)
            dest = webroot / 'image' / 'catalog' / 'demo'
            dest.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'missing'):
                module.images(webroot)
            module.images(webroot, install=True)
            module.images(webroot)
            (dest / 'hp_logo.jpg').write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                module.images(webroot, install=True)
            self.assertEqual((dest / 'hp_logo.jpg').read_bytes(), b'tampered')

class SessionOverlayTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('OPENCART_ZIP'), 'Set OPENCART_ZIP to verify the official adapter')
    def test_apply_and_detect_tampering(self):
        spec = importlib.util.spec_from_file_location('session_overlay', ROOT / 'scripts' / 'session_overlay.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            webroot = pathlib.Path(tmp)
            target = webroot / 'system/library/session/db.php'
            target.parent.mkdir(parents=True)
            with zipfile.ZipFile(os.environ['OPENCART_ZIP']) as archive:
                original = archive.read('upload/system/library/session/db.php')
            target.write_bytes(b'unexpected')
            with self.assertRaisesRegex(ValueError, 'upstream.*mismatch'):
                module.apply(webroot)
            self.assertEqual(target.read_bytes(), b'unexpected')
            target.write_bytes(original)
            module.apply(webroot)
            module.verify(webroot)
            target.write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'overlay.*mismatch'):
                module.verify(webroot)

    @unittest.skipUnless(os.environ.get('OPENCART_ZIP'), 'Set OPENCART_ZIP to check old marker rejection')
    def test_old_marker_does_not_trigger_in_place_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = pathlib.Path(tmp) / 'candidate'
            candidate.mkdir()
            manifest = json.loads((ROOT / 'opencart-package.json').read_text(encoding='utf-8-sig'))
            marker = candidate / '.opencart-package.json'
            original = json.dumps({'version': manifest['version'], 'sha256': manifest['sha256']})
            marker.write_text(original)
            p = subprocess.run([PYTHON, str(ROOT / 'scripts/install-candidate.py'), '--zip', os.environ['OPENCART_ZIP'], '--candidate', str(candidate)], input='{}', capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('overlay revision mismatch', p.stderr)
            self.assertEqual(marker.read_text(), original)
class PromotionGateTests(unittest.TestCase):
    def test_failure_preserves_old_pointer_and_success_promotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            pointer = pathlib.Path(tmp) / 'current'
            pointer.write_text('old\n')
            gate = [PYTHON, str(ROOT / 'scripts' / 'local-promotion-gate.py'), '--pointer', str(pointer), '--candidate', 'new', '--', PYTHON, '-c']
            failure = subprocess.run(gate + ['import sys; sys.exit(1)'], capture_output=True, text=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertEqual(pointer.read_text(), 'old\n')
            success = subprocess.run(gate + ['pass'], capture_output=True, text=True)
            self.assertEqual(success.returncode, 0, success.stderr)
            self.assertEqual(pointer.read_text(), 'new\n')

if __name__ == '__main__':
    unittest.main()






