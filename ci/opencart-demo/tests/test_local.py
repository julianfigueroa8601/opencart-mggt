import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
PYTHON = sys.executable
spec = importlib.util.spec_from_file_location('inventory', ROOT / 'scripts' / 'validate-inventory.py')
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class InventoryTests(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()


