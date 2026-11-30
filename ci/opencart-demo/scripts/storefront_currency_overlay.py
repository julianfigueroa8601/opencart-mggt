#!/usr/bin/env python3
"""Give a fresh storefront session a display currency without changing its base."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import zipfile


CONTROLLER = Path('catalog/controller/startup/currency.php')
UPSTREAM_SHA256 = '113244d7fbb366f5a158ede18c79019d7e42cf1ecee59d90ce4eddda5ccfe488'
OVERLAY_SHA256 = 'fec42b7eac01c8c38b78688ea0e98ae9979abe8587dbf113631322caff82786c'
UPSTREAM_FALLBACK = b"$code = $this->config->get('config_currency');"
DISPLAY_FALLBACK = (
    b"$catalog_code = $this->config->get('config_currency_catalog');\n"
    b'\t\t\t$code = is_string($catalog_code) && array_key_exists($catalog_code, $currencies)\n'
    b'\t\t\t\t? $catalog_code\n'
    b"\t\t\t\t: $this->config->get('config_currency');"
)


def digest(contents):
    return hashlib.sha256(contents).hexdigest()


def overlay(contents):
    if digest(contents) != UPSTREAM_SHA256 or contents.count(UPSTREAM_FALLBACK) != 1:
        raise ValueError('Unrecognized upstream storefront currency controller')
    updated = contents.replace(UPSTREAM_FALLBACK, DISPLAY_FALLBACK)
    if digest(updated) != OVERLAY_SHA256:
        raise ValueError('Storefront currency controller overlay digest mismatch')
    return updated


def verify_archive(archive):
    with zipfile.ZipFile(archive) as package:
        overlay(package.read('upload/' + CONTROLLER.as_posix()))


def target_file(webroot):
    root = webroot.absolute()
    target = root / CONTROLLER
    if target.resolve(strict=True) != target or not stat.S_ISREG(target.lstat().st_mode):
        raise ValueError('Expected a regular storefront currency controller inside the release')
    return target


def is_current(webroot):
    contents = target_file(webroot).read_bytes()
    if digest(contents) == OVERLAY_SHA256:
        return True
    overlay(contents)
    return False


def apply(webroot):
    target = target_file(webroot)
    original = target.read_bytes()
    if digest(original) == OVERLAY_SHA256:
        return
    updated = overlay(original)
    permissions = target.stat()
    descriptor, filename = tempfile.mkstemp(prefix='.currency-overlay-', dir=target.parent)
    temporary = Path(filename)
    try:
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(updated)
            handle.flush()
            if os.name == 'posix':
                info = os.fstat(handle.fileno())
                if info.st_uid != permissions.st_uid or info.st_gid != permissions.st_gid:
                    os.fchown(handle.fileno(), permissions.st_uid, permissions.st_gid)
            temporary.chmod(stat.S_IMODE(permissions.st_mode))
            os.fsync(handle.fileno())
        if target_file(webroot).read_bytes() != original:
            raise ValueError('Storefront currency controller changed during preparation')
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    if not is_current(webroot):
        raise ValueError('Storefront currency controller was not updated')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    verify_archive(args.archive)
    print('Pinned storefront currency controller overlay verified')
