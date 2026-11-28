"""Run only against a disposable installed candidate with its own database."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEBROOT = os.environ.get('OPENCART_DISPOSABLE_WEBROOT')


@unittest.skipUnless(WEBROOT, 'Requires a disposable installed OpenCart candidate')
class SessionLockIntegration(unittest.TestCase):
    def setUp(self):
        self.children = []
        self.addCleanup(self.stop_children)
        self.first, self.second = secrets.token_hex(13), secrets.token_hex(13)

    def stop_children(self):
        for child in self.children:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)
            for pipe in (child.stdin, child.stdout, child.stderr):
                if pipe and not pipe.closed:
                    pipe.close()

    def spawn(self, sid, mode, key='', delay=0):
        proc = subprocess.Popen(['php', str(ROOT / 'tests/fixtures/session-lock.php')],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        self.children.append(proc)
        proc.stdin.write(json.dumps({'webroot': WEBROOT, 'id': sid, 'mode': mode,
                                     'key': key, 'delay': delay, 'next_id': secrets.token_hex(13)}))
        proc.stdin.close()
        proc.stdin = None
        return proc

    def done(self, proc):
        out, _ = proc.communicate(timeout=20)  # Never emit database errors or credentials.
        self.assertEqual(proc.returncode, 0, 'session fixture failed')
        proc.stdout.close()
        proc.stderr.close()
        return out

    def test_same_session_serialized_independent_session_unblocked(self):
        holder = self.spawn(self.first, 'write', 'one', 4000)
        self.assertEqual(holder.stdout.readline().strip(), 'ACQUIRED')
        start = time.monotonic()
        same = self.spawn(self.first, 'write', 'two')
        other = self.spawn(self.second, 'write', 'other')
        self.assertIn('WRITTEN', self.done(other))
        self.assertLess(time.monotonic() - start, 3.5)
        self.assertIn('WRITTEN', self.done(same))
        self.assertGreaterEqual(time.monotonic() - start, 2.5)
        self.assertIn('WRITTEN', self.done(holder))
        saved = self.done(self.spawn(self.first, 'read'))
        self.assertIn('"one":true', saved)
        self.assertIn('"two":true', saved)

    def test_timeout_and_unheld_write_fail_closed(self):
        holder = self.spawn(self.first, 'write', 'holder', 12000)
        self.assertEqual(holder.stdout.readline().strip(), 'ACQUIRED')
        start = time.monotonic()
        self.assertEqual(self.done(self.spawn(self.first, 'timeout')), 'TIMEOUT_REJECTED')
        self.assertGreaterEqual(time.monotonic() - start, 9)
        self.assertIn('WRITTEN', self.done(holder))
        self.assertEqual(self.done(self.spawn(self.second, 'unheld')), 'REJECTED')

    def test_destroy_then_new_session(self):
        self.assertIn('CYCLE_OK', self.done(self.spawn(self.first, 'cycle')))


if __name__ == '__main__':
    unittest.main()
