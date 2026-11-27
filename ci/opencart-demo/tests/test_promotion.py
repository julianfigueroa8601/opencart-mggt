import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'promote-first-linux.py'


def load_module():
    spec = importlib.util.spec_from_file_location('promote_first_linux', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # On Windows, fake only flock for guard tests; no symlink behavior is claimed.
    fake = types.SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *_: None)
    with patch.dict(sys.modules, {'fcntl': fake} if os.name == 'nt' else {}):
        spec.loader.exec_module(module)
    return module


class PromotionGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.candidate = self.root / 'releases' / 'one'
        self.candidate.mkdir(parents=True)
        (self.candidate / '.opencart-package.json').write_text('{}')
        self.check = self.root / 'check'
        self.check.write_text('placeholder')
        self.module = load_module()
        self.argv = ['promote', '--root', str(self.root), '--candidate', str(self.candidate),
                     '--precheck', str(self.check), '--postcheck', str(self.check)]

    def test_existing_pointer_rejected(self):
        (self.root / 'current').write_text('preserve')
        with patch.object(sys, 'argv', self.argv), self.assertRaisesRegex(ValueError, 'existing publication'):
            self.module.main()
        self.assertEqual((self.root / 'current').read_text(), 'preserve')

    def test_precheck_failure_does_not_publish(self):
        with patch.object(sys, 'argv', self.argv), patch.object(self.module.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'check')):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.main()
        self.assertFalse(os.path.lexists(self.root / 'current'))
        self.assertFalse((self.root / '.first-publication-pending').exists())

    def test_outside_candidate_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        args = self.argv.copy()
        args[args.index('--candidate') + 1] = str(outside)
        with patch.object(sys, 'argv', args), self.assertRaisesRegex(ValueError, 'direct release'):
            self.module.main()

    def test_interrupted_publication_requires_inspection(self):
        (self.root / '.first-publication-pending').write_text('one\n')
        with patch.object(sys, 'argv', self.argv), patch.object(self.module.subprocess, 'run') as check:
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                self.module.main()
            check.assert_not_called()
        self.assertTrue((self.root / '.first-publication-pending').exists())

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX symlinks and flock')
    def test_posix_publish_and_failed_postcheck_rollback(self):
        with patch.object(sys, 'argv', self.argv), patch.object(self.module.subprocess, 'run', side_effect=[None, subprocess.CalledProcessError(1, 'postcheck')]):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.main()
        self.assertFalse(os.path.lexists(self.root / 'current'))
        with patch.object(sys, 'argv', self.argv), patch.object(self.module.subprocess, 'run'):
            self.module.main()
        self.assertTrue((self.root / 'current').is_symlink())
        self.assertEqual((self.root / 'current').resolve(), self.candidate.resolve())


if __name__ == '__main__':
    unittest.main()
