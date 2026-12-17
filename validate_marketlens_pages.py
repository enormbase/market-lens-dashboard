#!/usr/bin/env python3
"""V4.30.7.1: fail closed before Pages upload if a public artifact is incomplete.
Checks files and status metadata only, not upstream freshness or browser behavior.
"""
import argparse
import hashlib
import json
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from generate_marketlens_check_status import SOURCE_FOR_FILE


class AssetRefs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        value = attrs.get('src' if tag == 'script' else 'href' if tag == 'link' else '')
        if value:
            path = urlsplit(value).path
            if path.startswith('assets/'):
                self.refs.add(path)


def validate(root, site):
    def require(rel, same=True):
        target = site / rel
        if not target.is_file() or not target.stat().st_size:
            raise ValueError('Missing or empty public file: ' + str(rel))
        if same and target.read_bytes() != (root / rel).read_bytes():
            raise ValueError('Public file differs from repository: ' + str(rel))
        return target

    html = require('index.html')
    parser = AssetRefs()
    parser.feed(html.read_text(encoding='utf-8'))
    if not parser.refs or not {'assets/refresh_badges.js','assets/official_snapshot.js'} <= parser.refs:
        raise ValueError('Required HTML asset references missing')
    for rel in sorted(parser.refs):
        if '..' in Path(rel).parts:
            raise ValueError('Unsafe asset path: ' + rel)
        require(rel)
    for filename in sorted(SOURCE_FOR_FILE):
        p = require('data/' + filename)
        json.loads(p.read_text(encoding='utf-8-sig'))
    status = json.loads(require('data/refresh_status.json', same=False).read_text(encoding='utf-8'))
    if not isinstance(status, dict) or status.get('schema') != 1 or status.get('content_binding') != 'sha256-v1':
        raise ValueError('Invalid refresh status schema')
    checked = datetime.fromisoformat(status['checked_at_kst'])
    if checked.utcoffset() != timedelta(hours=9) or checked.date().isoformat() != status.get('date_kst'):
        raise ValueError('Invalid refresh status date')
    files = status.get('files')
    if not isinstance(files, dict) or set(SOURCE_FOR_FILE) != set(files):
        missing = sorted(set(SOURCE_FOR_FILE) - set(files or {})) if isinstance(files, dict) else ['all']
        raise ValueError('Missing refresh status entries: ' + ', '.join(missing))
    for name in SOURCE_FOR_FILE:
        entry = files[name]
        if not isinstance(entry, dict) or entry.get('sha256') != hashlib.sha256((site/'data'/name).read_bytes()).hexdigest():
            raise ValueError('Refresh status data SHA-256 mismatch: ' + name)
        if (not isinstance(entry, dict) or type(entry.get('audit_ok')) is not bool or entry.get('storage_verified') is not True or
                entry.get('collector_outcome') not in {'success', 'failure', 'skipped', 'unknown'}):
            raise ValueError('Invalid refresh status entry: ' + name)
    if not (site / '.nojekyll').is_file():
        raise ValueError('Missing .nojekyll')
    print(f'PASS: complete Pages artifact: {len(parser.refs)} HTML assets, {len(SOURCE_FOR_FILE)} data JSON and refresh status')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--site', default='_site')
    args = p.parse_args()
    validate(Path(__file__).resolve().parent, Path(args.site).resolve())


if __name__ == '__main__':
    main()
