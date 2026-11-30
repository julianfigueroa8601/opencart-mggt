#!/usr/bin/env python3
"""Install only the pinned GPL-3.0 Burbuja Spanish language resources."""
import argparse
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
import zipfile


URL = ('https://github.com/burbuja/opencart-spanish/releases/download/'
       '4.1.0.4%2Bbbj1/opencart_spanish.ocmod.zip')
SHA256 = 'fb4ee76b89d9bc9603da71060ac03fe7ef7ee930e15d0df1b24c18d513078342'
CODE = 'es-cl'
AREAS = ('admin', 'catalog')


def destination(path):
    if len(path.parts) < 4 or path.parts[0] not in AREAS or path.parts[1:3] != ('language', CODE):
        return None
    area = path.parts[0]
    relative = PurePosixPath(*path.parts[3:])
    if relative == PurePosixPath(f'{CODE}.png') and area == 'catalog':
        return PurePosixPath(area, 'language', CODE), relative
    if relative.suffix != '.php' or relative == PurePosixPath('language/spanish.php'):
        return None
    if relative.parts[:2] == ('extension', 'opencart') and len(relative.parts) >= 3:
        return PurePosixPath('extension', 'opencart', area, 'language', CODE), PurePosixPath(*relative.parts[2:])
    return PurePosixPath(area, 'language', CODE), relative


def resources(archive):
    package = archive.read_bytes()
    if hashlib.sha256(package).hexdigest() != SHA256:
        raise ValueError('Spanish OpenCart language pack digest mismatch')
    trees = {}
    seen = set()
    with zipfile.ZipFile(io.BytesIO(package)) as bundle:
        for item in bundle.infolist():
            raw = item.filename.rstrip('/')
            path = PurePosixPath(raw)
            kind = stat.S_IFMT(item.external_attr >> 16)
            if (not raw or raw != path.as_posix() or path.is_absolute() or '..' in path.parts
                    or '\\' in raw or ':' in raw or raw in seen
                    or kind != (stat.S_IFDIR if item.is_dir() else stat.S_IFREG)):
                raise ValueError('Unexpected entry in Spanish OpenCart language pack')
            seen.add(raw)
            location = destination(path) if not item.is_dir() else None
            if location is None:
                continue
            root, name = location
            tree = trees.setdefault(root, {})
            if name in tree:
                raise ValueError('Duplicate Spanish OpenCart resource destination')
            tree[name] = bundle.read(item)

        catalog = PurePosixPath('catalog', 'language', CODE)
        # Retain the source license without copying the extension installer or controllers.
        trees[catalog][PurePosixPath('LICENSE')] = bundle.read('LICENSE')

    required = {
        PurePosixPath('admin', 'language', CODE): ('default.php', 'common/login.php'),
        catalog: ('default.php', f'{CODE}.png', 'checkout/cart.php', 'product/product.php'),
        PurePosixPath('extension', 'opencart', 'admin', 'language', CODE): ('payment/cod.php', 'shipping/flat.php'),
        PurePosixPath('extension', 'opencart', 'catalog', 'language', CODE): ('payment/cod.php', 'shipping/flat.php'),
    }
    if set(trees) != set(required) or any(
        PurePosixPath(name) not in trees[root] for root, names in required.items() for name in names
    ):
        raise ValueError('Required Spanish OpenCart language resources missing')
    return trees


def verify_archive(archive):
    resources(archive)


def checked_target(webroot, relative):
    parent = webroot.joinpath(*relative.parts[:-1])
    if parent.resolve(strict=True) != parent or not parent.is_dir():
        raise ValueError(f'Expected canonical OpenCart language directory: {relative.parent}')
    return parent / relative.name


def verify_tree(target, tree):
    if target.is_symlink() or not target.is_dir():
        raise ValueError(f'Expected a Spanish language tree: {target}')
    found = set()
    for path in target.rglob('*'):
        if path.is_symlink():
            raise ValueError(f'Unexpected symbolic link in Spanish language resources: {path}')
        if path.is_dir():
            continue
        name = PurePosixPath(path.relative_to(target).as_posix())
        if name not in tree or not path.is_file() or path.read_bytes() != tree[name]:
            raise ValueError(f'Spanish language resource conflict: {path}')
        found.add(name)
    if found != set(tree):
        raise ValueError(f'Incomplete Spanish language resources: {target}')


def apply(archive, webroot):
    """Add complete new trees under the caller's release lock, preserving identical existing trees."""
    webroot = webroot.resolve(strict=True)
    missing = []
    for relative, tree in resources(archive).items():
        target = checked_target(webroot, relative)
        if os.path.lexists(target):
            verify_tree(target, tree)
        else:
            missing.append((target, tree))

    for target, tree in missing:
        with tempfile.TemporaryDirectory(prefix=f'.{CODE}-', dir=target.parent) as staging:
            staged = Path(staging)
            for relative, data in tree.items():
                path = staged.joinpath(*relative.parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                path.chmod(0o640)
            for directory, _, _ in os.walk(staged):
                Path(directory).chmod(0o750)
            if os.path.lexists(target):
                raise ValueError(f'Spanish language tree appeared during installation: {target}')
            staged.rename(target)


def verify(archive, webroot):
    webroot = webroot.resolve(strict=True)
    for relative, tree in resources(archive).items():
        verify_tree(checked_target(webroot, relative), tree)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('verify-archive', 'apply', 'verify'))
    parser.add_argument('archive', type=Path)
    parser.add_argument('webroot', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'verify-archive' and args.webroot is None:
        verify_archive(args.archive)
    elif args.action in ('apply', 'verify') and args.webroot is not None:
        (apply if args.action == 'apply' else verify)(args.archive, args.webroot)
    else:
        parser.error('apply and verify require the OpenCart upload directory')
    print('Pinned Spanish OpenCart language resources verified')


if __name__ == '__main__':
    main()
