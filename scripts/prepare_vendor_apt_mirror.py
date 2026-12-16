#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Lay out the archived signed vendor indexes and selected packages for HTTP.

Usage: prepare_vendor_apt_mirror.py INPUT_DIR OUTPUT_DIR
The output directory must be empty or absent. Serve it from a disposable build
host and set GENASIS_VENDOR_APT_BASE to its HTTP root URL for that build only.
"""

import gzip
import hashlib
import json
import shutil
import sys
from pathlib import Path


REPOS = {
    'docker': ('trixie', 'stable'),
    'netdata': ('trixie', 'main'),
    'debug': ('trixie-debug', 'main'),
}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def package_entries(index):
    for stanza in gzip.open(index, 'rt').read().split('\n\n'):
        fields = {}
        for line in stanza.splitlines():
            if line and not line[0].isspace() and ': ' in line:
                key, value = line.split(': ', 1)
                fields[key] = value
        if 'Package' in fields:
            yield fields


def check_index_digest(release, index, component):
    section = False
    expected = None
    wanted = f'{component}/binary-amd64/Packages.gz'
    for line in release.read_text().splitlines():
        if line == 'SHA256:':
            section = True
            continue
        if section and line and not line[0].isspace():
            break
        if section:
            fields = line.split()
            if len(fields) == 3 and fields[2] == wanted:
                expected = (fields[0], int(fields[1]))
                break
    if expected != (digest(index), index.stat().st_size):
        raise ValueError(f'Signed index digest mismatch: {index}')


def prepare(source, target):
    source = Path(source).resolve(strict=True)
    target = Path(target).resolve()
    if target.exists() and any(target.iterdir()):
        raise ValueError(f'Output directory is not empty: {target}')

    selected = json.loads((source / 'selected-packages.json').read_text())['packages']
    indexed = {}
    for repo, (suite, component) in REPOS.items():
        index = source / f'{repo}-Packages.gz'
        check_index_digest(source / f'{repo}-InRelease', index, component)
        indexed[repo] = {
            (entry['Package'], entry['Version']): entry for entry in package_entries(index)
        }
        repo_dir = target / ('debian-debug' if repo == 'debug' else repo)
        index_dir = repo_dir / 'dists' / suite / component / 'binary-amd64'
        index_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / f'{repo}-InRelease', repo_dir / 'dists' / suite / 'InRelease')
        shutil.copyfile(index, index_dir / 'Packages.gz')

    for item in selected:
        repo = item['repo']
        record = indexed[repo][(item['name'], item['version'])]
        if (record['Version'] != item['version'] or
                record['SHA256'] != item['sha256'] or
                int(record['Size']) != item['bytes']):
            raise ValueError(f'Archived package differs from signed index: {item["name"]}')
        package = source / item['filename']
        if package.stat().st_size != item['bytes'] or digest(package) != item['sha256']:
            raise ValueError(f'Archived package digest mismatch: {package}')
        repo_dir = target / ('debian-debug' if repo == 'debug' else repo)
        destination = repo_dir / record['Filename']
        if not destination.resolve().is_relative_to(repo_dir.resolve()):
            raise ValueError(f'Invalid indexed package path: {record["Filename"]}')
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(package, destination)
    return len(selected)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(f'Prepared {prepare(sys.argv[1], sys.argv[2])} signed-index packages')
