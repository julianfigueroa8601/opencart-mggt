#!/usr/bin/env python3
"""Derive demo row identifiers and counts directly from the pinned official SQL."""
import hashlib
import json
import pathlib
import re
import sys
import zipfile

TABLES = ('product', 'product_to_store', 'category', 'category_to_store', 'manufacturer', 'manufacturer_to_store', 'product_option', 'product_option_value', 'product_image')


def tuples(sql, start):
    quote = False
    escaped = False
    depth = 0
    begin = None
    for i in range(start, len(sql)):
        c = sql[i]
        if quote:
            if escaped: escaped = False
            elif c == '\\': escaped = True
            elif c == "'": quote = False
        elif c == "'": quote = True
        elif c == '(':
            if depth == 0: begin = i + 1
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0: yield sql[begin:i]
        elif c == ';' and depth == 0: return
    raise ValueError('unterminated SQL insert')


def derive(sql):
    result = {}
    for table in TABLES:
        pattern = re.compile(r'INSERT\s+INTO\s+`oc_' + re.escape(table) + r'`\s*\([^;]*?\)\s*VALUES\s*', re.I | re.S)
        rows = []
        for match in pattern.finditer(sql):
            rows.extend(tuples(sql, match.end()))
        ids = []
        for row in rows:
            match = re.match(r'\s*(\d+)', row)
            if not match: raise ValueError('unexpected identifier in ' + table)
            ids.append(int(match.group(1)))
        if not rows: raise ValueError('no rows found for ' + table)
        result[table] = {'count': len(rows), 'first_column_ids': ids}
        if table == 'product_to_store':
            pairs = []
            for row in rows:
                match = re.fullmatch(r'\s*(\d+)\s*,\s*(\d+)\s*', row)
                if not match: raise ValueError('unexpected product-store association')
                pairs.append([int(match.group(1)), int(match.group(2))])
            result[table]['pairs'] = pairs
    return result


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit('usage: demo-manifest.py VERIFIED.zip')
    expected = json.loads((pathlib.Path(__file__).resolve().parent.parent / 'opencart-package.json').read_text(encoding='utf-8-sig'))['sha256']
    with open(sys.argv[1], 'rb') as source:
        digest = hashlib.sha256(source.read()).hexdigest()
    if digest != expected: raise SystemExit('SHA-256 mismatch')
    with zipfile.ZipFile(sys.argv[1]) as archive:
        sql = archive.read('upload/install/opencart-en-gb.sql').decode('utf-8-sig')
    print(json.dumps(derive(sql), indent=2))


