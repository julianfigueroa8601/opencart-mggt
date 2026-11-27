#!/usr/bin/env python3
"""Disposable-only gate: replace a local pointer only after a command succeeds."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('--pointer', type=Path, required=True)
parser.add_argument('--candidate', required=True)
parser.add_argument('command', nargs=argparse.REMAINDER)
a = parser.parse_args()
if not a.command or a.command[0] != '--' or len(a.command) < 2:
    parser.error('test command must follow --')
if subprocess.run(a.command[1:]).returncode != 0:
    raise SystemExit('Tests failed: promotion blocked')
if not a.pointer.parent.is_dir(): raise SystemExit('Pointer directory does not exist')
fd, tmp = tempfile.mkstemp(prefix='.promotion-', dir=a.pointer.parent, text=True)
try:
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(a.candidate + '\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, a.pointer)
finally:
    if os.path.exists(tmp): os.unlink(tmp)
print('Disposable pointer promoted')
