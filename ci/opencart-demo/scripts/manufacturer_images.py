#!/usr/bin/env python3
"""Install or verify two pinned OpenCart upstream demo images."""
import hashlib
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
IMAGES = {
    'htc_logo.jpg': 'ae1ee2e895e84b7c80fe22cef321135c74cad7f5d387bdc351440cc9c005a64a',
    'hp_logo.jpg': 'd48d838192e4bd481e89f52cc13ea1c828237107b01d12bba5f43cda13bd7096',
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def images(webroot, install=False):
    dest = webroot / 'image' / 'catalog' / 'demo'
    for name, expected in IMAGES.items():
        source = ROOT / 'assets' / 'manufacturer' / name
        if digest(source) != expected:
            raise ValueError('upstream image digest mismatch: ' + name)
        target = dest / name
        if install and not target.exists():
            shutil.copyfile(source, target)
        if not target.is_file() or digest(target) != expected:
            raise ValueError('candidate image missing or digest mismatch: ' + name)
