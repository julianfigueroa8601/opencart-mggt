#!/usr/bin/env python3
"""Install pinned Burbuja Spanish resources with Guatemala's number format."""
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
DEFAULT = PurePosixPath('default.php')
FORMAT = (
    (b"$_['decimal_point'] = ',';", b"$_['decimal_point'] = '.';"),
    (b"$_['thousand_point'] = '.';", b"$_['thousand_point'] = ',';"),
)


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


def formatted_resources(archive):
    trees = resources(archive)
    previous = {}
    for area in AREAS:
        root = PurePosixPath(area, 'language', CODE)
        data = trees[root][DEFAULT]
        previous[root] = {DEFAULT: data}
        for original, replacement in FORMAT:
            if data.count(original) != 1:
                raise ValueError(f'Unexpected Spanish number format in {root / DEFAULT}')
            data = data.replace(original, replacement)
        trees[root][DEFAULT] = data
    return trees, previous


def verify_archive(archive):
    formatted_resources(archive)


def checked_target(webroot, relative):
    parent = webroot.joinpath(*relative.parts[:-1])
    if parent.resolve(strict=True) != parent or not parent.is_dir():
        raise ValueError(f'Expected canonical OpenCart language directory: {relative.parent}')
    return parent / relative.name


def verify_tree(target, tree, previous):
    if target.is_symlink() or not target.is_dir():
        raise ValueError(f'Expected a Spanish language tree: {target}')
    found = set()
    updates = []
    for path in target.rglob('*'):
        if path.is_symlink():
            raise ValueError(f'Unexpected symbolic link in Spanish language resources: {path}')
        if path.is_dir():
            continue
        name = PurePosixPath(path.relative_to(target).as_posix())
        if name not in tree or not path.is_file():
            raise ValueError(f'Spanish language resource conflict: {path}')
        data = path.read_bytes()
        if data != tree[name]:
            if data != previous.get(name):
                raise ValueError(f'Spanish language resource conflict: {path}')
            updates.append((path, data, tree[name]))
        found.add(name)
    if found != set(tree):
        raise ValueError(f'Incomplete Spanish language resources: {target}')
    return updates


def replace_previous(path, previous, formatted):
    metadata = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode) or path.read_bytes() != previous:
        raise ValueError(f'Spanish language resource changed during installation: {path}')
    with tempfile.TemporaryDirectory(prefix=f'.{CODE}-', dir=path.parent) as temporary:
        staged = Path(temporary) / path.name
        with staged.open('xb') as handle:
            handle.write(formatted)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == 'posix':
            os.chown(staged, -1, metadata.st_gid)
        staged.chmod(stat.S_IMODE(metadata.st_mode))
        staged.replace(path)


def apply(archive, webroot):
    """Add complete trees or adjust the two known original files under the caller's release lock."""
    webroot = webroot.resolve(strict=True)
    trees, previous = formatted_resources(archive)
    missing = []
    updates = []
    for relative, tree in trees.items():
        target = checked_target(webroot, relative)
        if os.path.lexists(target):
            updates.extend(verify_tree(target, tree, previous.get(relative, {})))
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
    for path, original, formatted in updates:
        replace_previous(path, original, formatted)


def verify(archive, webroot, *, allow_previous=False):
    """Return whether formatting is current. Reject any unrecognized resource."""
    webroot = webroot.resolve(strict=True)
    trees, previous = formatted_resources(archive)
    updates = []
    for relative, tree in trees.items():
        allowed = previous.get(relative, {}) if allow_previous else {}
        updates.extend(verify_tree(checked_target(webroot, relative), tree, allowed))
    return not updates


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
