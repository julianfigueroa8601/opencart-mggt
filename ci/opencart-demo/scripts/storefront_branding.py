"""Install the versioned ModaGuzzyGT storefront overlay on OpenCart 4.1.0.4."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile


SOURCE = Path(__file__).resolve().parents[1] / 'assets/modaguzzygt'
HEADER = Path('catalog/view/template/common/header.twig')
UPSTREAM_SHA256 = '2f496c1591f7c73630debe008aa8a81b0714696ea286763dd5cbf7fb8ae40da3'
LOGO = (
    b'            {% if logo %}\n'
    b'              <a href="{{ home }}"><img src="{{ logo }}" title="{{ name }}" alt="{{ name }}" class="img-fluid"/></a>\n'
    b'            {% else %}\n'
    b'              <h1><a href="{{ home }}">{{ name }}</a></h1>\n'
    b'            {% endif %}\n'
)
STYLE = b'  <link href="{{ stylesheet }}" type="text/css" rel="stylesheet"/>\n'
BRAND_LOGO = (
    b'            <a href="{{ home }}"><img src="%s" alt="ModaGuzzyGT"'
    b' width="1600" height="533" class="img-fluid"/></a>\n'
)
BRAND_STYLE = b'  <link href="%s" rel="stylesheet"/>\n'


def assets():
    files = {}
    for name, route in (
        ('storefront.css', 'catalog/view/stylesheet/modaguzzygt-%s.css'),
        ('logo.png', 'image/modaguzzygt-%s.png'),
    ):
        contents = (SOURCE / name).read_bytes()
        fingerprint = hashlib.sha256(contents).hexdigest()[:16]
        files[route % fingerprint] = contents
    return files


def branded_header(original, files):
    # Accept the pinned template or that template with an earlier brand revision.
    if original is None:
        raise ValueError('Missing storefront header')
    css_route, logo_route = (route.encode() for route in files)
    previous_css = rb'catalog/view/stylesheet/modaguzzygt-[0-9a-f]{16}\.css'
    previous_logo = rb'image/modaguzzygt-[0-9a-f]{16}\.png'
    previous_style_tag = re.escape(BRAND_STYLE).replace(b'%s', previous_css)
    previous_logo_tag = re.escape(BRAND_LOGO).replace(b'%s', previous_logo)
    upstream = re.sub(previous_style_tag, b'', original)
    upstream = re.sub(previous_logo_tag, LOGO, upstream)
    if hashlib.sha256(upstream).hexdigest() != UPSTREAM_SHA256:
        raise ValueError('Unexpected upstream storefront header')
    return upstream.replace(STYLE, STYLE + BRAND_STYLE % css_route).replace(LOGO, BRAND_LOGO % logo_route)


def file_contents(path):
    if path.resolve() != path:
        raise ValueError('Expected a canonical storefront path')
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(mode):
        raise ValueError('Expected a regular storefront file')
    return path.read_bytes()


def atomic_write(path, contents, mode):
    descriptor, temporary = tempfile.mkstemp(prefix='.modaguzzygt-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def is_current(webroot):
    files = assets()
    original = file_contents(webroot / HEADER)
    return original == branded_header(original, files) and all(
        file_contents(webroot / route) == contents for route, contents in files.items()
    )


@contextmanager
def apply(webroot):
    """Publish assets before switching the header, and restore it on smoke failure."""
    header = webroot / HEADER
    files = assets()
    original = file_contents(header)
    updated = branded_header(original, files)
    mode = stat.S_IMODE(header.stat().st_mode)
    for route, contents in files.items():
        path = webroot / route
        existing = file_contents(path)
        if existing is None:
            atomic_write(path, contents, mode)
        elif existing != contents:
            raise ValueError('Unexpected contents at a versioned brand asset path')
    if original != updated:
        atomic_write(header, updated, mode)
    try:
        yield
    except BaseException:
        if original != updated:
            atomic_write(header, original, mode)
        raise
