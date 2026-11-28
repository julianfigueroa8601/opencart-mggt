"""Apply the versioned session fix only to the pinned, unmodified release."""
import hashlib
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_SHA256 = '4632ebb99d97ab07bfcc1d5e3d9cb4840b2ca5fbb73d95c16d6868742c568fe9'
OVERLAY_SHA256 = 'ecc1ceb2c4a6bc3ac8b971d66ea7917075358bae44dbbdf57159990f0ff93cf8'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(webroot):
    target = webroot / 'system/library/session/db.php'
    if digest(ROOT / 'assets/session-db-locked.php') != OVERLAY_SHA256:
        raise ValueError('session overlay source digest mismatch')
    if not target.is_file() or digest(target) != OVERLAY_SHA256:
        raise ValueError('session overlay missing or digest mismatch; no update attempted')


def apply(webroot):
    target = webroot / 'system/library/session/db.php'
    source = ROOT / 'assets/session-db-locked.php'
    if digest(source) != OVERLAY_SHA256:
        raise ValueError('session overlay source digest mismatch')
    if not target.is_file() or digest(target) != UPSTREAM_SHA256:
        raise ValueError('upstream session adapter digest mismatch; no update attempted')
    shutil.copyfile(source, target)
    verify(webroot)
