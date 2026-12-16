# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import hashlib
import json
import logging
import os
import re
import requests
import tempfile
import urllib.parse

from scale_build.utils.manifest import get_apt_repos
from scale_build.utils.apt_keyring import keyring_filename
from scale_build.utils.run import run
from scale_build.utils.paths import BUILDER_DIR, CACHE_DIR, HASH_DIR, REFERENCE_FILES, REFERENCE_FILES_DIR

from .utils import get_apt_preferences


logging.getLogger('urllib3').setLevel(logging.INFO)


INSTALLED_PACKAGES_REGEX = re.compile(r'([^\t]+)\t([^\t]+)\t([\S]+)\n')


def atomic_write_text(path, value):
    fd, temporary_path = tempfile.mkstemp(prefix=f'.{os.path.basename(path)}.', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(value)
        os.replace(temporary_path, path)
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)


def get_reference_files_hash():
    digest = hashlib.sha256()
    for name in REFERENCE_FILES:
        digest.update(name.encode() + b'\0')
        with open(os.path.join(REFERENCE_FILES_DIR, name), 'rb') as stream:
            digest.update(stream.read())
    return digest.hexdigest()


def get_repo_hash(repo_url: str, distribution: str) -> str:
    release_url = urllib.parse.urljoin(repo_url, os.path.join('dists', distribution, 'Release'))
    resp = requests.get(release_url, timeout=60)
    if resp.status_code == 404:
        # Signed mirror archives may carry InRelease without a separate Release.
        resp = requests.get(urllib.parse.urljoin(repo_url, os.path.join('dists', distribution, 'InRelease')),
                            timeout=60)
    resp.raise_for_status()
    return hashlib.sha256(resp.content + repo_url.encode()).hexdigest()


def get_all_repo_hash():
    apt_repos = get_apt_repos(check_custom=True)
    # Start by validating the main APT repo
    all_repo_hash = get_repo_hash(apt_repos['url'], apt_repos['distribution'])

    for repo_config in apt_repos['additional']:
        all_repo_hash += get_repo_hash(repo_config['url'], repo_config['distribution'])

    # Release metadata can stay unchanged while a repository key changes.
    # Include both the source material and its destination in cache identity.
    key_identity = []
    for repo_config in (apt_repos, *apt_repos['additional']):
        key = repo_config.get('key') or apt_repos['key']
        source = key if os.path.isabs(key) else os.path.join(BUILDER_DIR, key)
        with open(source, 'rb') as stream:
            key_digest = hashlib.sha256(stream.read()).hexdigest()
        key_identity.append((os.path.normpath(key), keyring_filename(key, apt_repos), key_digest))
    all_repo_hash += hashlib.sha256(json.dumps(key_identity).encode()).hexdigest()

    all_repo_hash += hashlib.sha256(get_apt_preferences().encode()).hexdigest()

    return all_repo_hash


class HashMixin:

    @property
    def cache_hash_filename(self):
        return f'{self.cache_filename}.hash'

    @property
    def cache_hash_file_path(self):
        return os.path.join(CACHE_DIR, self.cache_hash_filename)

    def update_mirror_cache(self, mirror_hash=None):
        atomic_write_text(self.cache_hash_file_path, mirror_hash or get_all_repo_hash())

    @property
    def saved_packages_file_path(self):
        return os.path.join(HASH_DIR, f'{os.path.splitext(self.cache_filename)[0]}_packages.json')

    @property
    def reference_files_hash_file_path(self):
        return f'{self.saved_packages_file_path}.references'

    @property
    def saved_reference_files_hash(self):
        if os.path.exists(self.reference_files_hash_file_path):
            with open(self.reference_files_hash_file_path) as stream:
                return stream.read().strip()

    def update_reference_files_hash(self):
        atomic_write_text(self.reference_files_hash_file_path, get_reference_files_hash())

    @property
    def installed_packages_in_cache(self):
        if os.path.exists(self.saved_packages_file_path):
            try:
                with open(self.saved_packages_file_path, 'r') as f:
                    value = json.load(f)
                if isinstance(value, dict) and all(
                    isinstance(name, str) and isinstance(package, dict) for name, package in value.items()
                ):
                    return value
            except (ValueError, OSError):
                pass
            return None
        else:
            return None

    def update_saved_packages_list(self, installed_packages):
        atomic_write_text(self.saved_packages_file_path, json.dumps(installed_packages))

    def get_packages(self):
        return {
            e[0]: {'version': e[1], 'architecture': e[2]}
            for e in INSTALLED_PACKAGES_REGEX.findall(run([
                'chroot', self.chroot_basedir, 'dpkg-query', '-W', '-f', '${Package}\t${Version}\t${Architecture}\n'
            ], log=False).stdout)
        }
