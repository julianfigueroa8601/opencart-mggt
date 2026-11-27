#!/usr/bin/env python3
"""Experimental first-publication primitive; not wired to Jenkins.

The caller must isolate the candidate and hold any broader deployment lock. This
only handles a first publication; updates and database recovery are rejected.
"""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--precheck', required=True, type=Path)
    parser.add_argument('--postcheck', required=True, type=Path)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    releases = (root / 'releases').resolve(strict=True)
    candidate = args.candidate.resolve(strict=True)
    if releases.parent != root or candidate.parent != releases or not candidate.is_dir():
        raise ValueError('candidate must be a direct release directory')
    if not (candidate / '.opencart-package.json').is_file():
        raise ValueError('candidate package marker missing')
    current = root / 'current'
    journal = root / '.first-publication-pending'
    with (root / '.promotion.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(current):
            raise ValueError('existing publication requires separate compatible update flow')
        if os.path.lexists(journal):
            raise ValueError('previous publication interrupted; inspect before recovery')
        subprocess.run([str(args.precheck.resolve(strict=True))], check=True)
        # The journal prevents a subsequent run from assuming no publication
        # occurred after an interruption; it deliberately requires inspection.
        with journal.open('x', encoding='utf-8') as state:
            state.write(candidate.name + '\n')
            state.flush()
            os.fsync(state.fileno())
        published = False
        try:
            # Creating a new symlink is atomic and fails if a path appeared.
            os.symlink(os.path.relpath(candidate, root), current, target_is_directory=True)
            published = True
            subprocess.run([str(args.postcheck.resolve(strict=True))], check=True)
        except Exception:
            if published and current.is_symlink() and current.resolve() == candidate:
                current.unlink()
            elif published:
                raise RuntimeError('publication pointer changed; inspect journal')
            journal.unlink()
            raise
        journal.unlink()
        print('First publication verified')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('Publication blocked:', type(exc).__name__, file=sys.stderr)
        sys.exit(1)
