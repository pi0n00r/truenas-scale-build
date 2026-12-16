# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import hashlib
import os

from scale_build.exceptions import CallError
from scale_build.utils.paths import BUILDER_DIR


def keyring_filename(key, apt_repos):
    """Give each distinct repository key a stable, collision-free filename."""
    if not key:
        raise CallError('APT repository key path is empty')

    def identity(path):
        source = path if os.path.isabs(path) else os.path.join(BUILDER_DIR, path)
        return os.path.realpath(source)

    key_id = identity(key)
    basename = os.path.basename(key_id)
    if not basename or basename == '.':
        raise CallError(f'APT repository key path has no filename: {key!r}')

    archive_key = apt_repos['key']
    keys = {identity(archive_key)}
    keys.update(identity(repo.get('key') or archive_key) for repo in apt_repos['additional'])
    keys.add(key_id)
    # All names use the same namespace. A literal basename can otherwise
    # collide with the hashed name generated for another key.
    destinations = {
        path: f'key-{hashlib.sha256(path.encode()).hexdigest()}.gpg'
        for path in keys
    }
    if len(set(destinations.values())) != len(destinations):
        raise CallError('APT repository key destination collision')
    return destinations[key_id]
