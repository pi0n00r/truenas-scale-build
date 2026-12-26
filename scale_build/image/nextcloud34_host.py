# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Stage the exact Nextcloud 34 host source without activating lifecycle hooks."""

import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import tarfile
import tempfile

BUNDLE_SHA256 = 'adb844b119bd0e826ff3930785eae46c68b85045cc8ca06455a338a79c679d09'
LOCK_SHA256 = 'e7b4f441e766527d973f48b52ff91c29336d66d12383db9ec3f641511b6aaad2'
TARGET = Path('usr/share/genasis/nextcloud34/1.2.8')


def stage(chroot_root, bundle_path):
    """Install verified regular source members into a fresh rootfs directory."""
    bundle = Path(bundle_path)
    if not bundle.is_file() or bundle.is_symlink():
        raise ValueError('Nextcloud 34 host bundle is absent or not a regular file')
    data = bundle.read_bytes()
    if hashlib.sha256(data).hexdigest() != BUNDLE_SHA256:
        raise ValueError('Nextcloud 34 host bundle SHA256 mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(members) != 72 or len(set(names)) != len(names) or not all(member.isfile() for member in members):
            raise ValueError('Nextcloud 34 host bundle member set changed')
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or not path.parts or str(path) != name:
                raise ValueError('Nextcloud 34 host bundle contains an unsafe path')
        manifest = archive.extractfile('MANIFEST.sha256').read().decode('ascii').splitlines()
        expected = {}
        for line in manifest:
            sha, separator, name = line.partition('  ')
            if separator != '  ' or len(sha) != 64 or name in expected or name == 'MANIFEST.sha256':
                raise ValueError('Nextcloud 34 host manifest is invalid')
            expected[name] = sha
        if set(expected) != set(names) - {'MANIFEST.sha256'}:
            raise ValueError('Nextcloud 34 host manifest does not cover every member')
        payload = {}
        for member in members:
            contents = archive.extractfile(member).read()
            if member.name != 'MANIFEST.sha256' and hashlib.sha256(contents).hexdigest() != expected[member.name]:
                raise ValueError('Nextcloud 34 host member SHA256 mismatch')
            payload[member.name] = contents
    if hashlib.sha256(payload['deployment.lock.yaml']).hexdigest() != LOCK_SHA256:
        raise ValueError('Nextcloud 34 deployment lock SHA256 mismatch')
    root = Path(chroot_root)
    destination = root / TARGET
    if destination.exists() or destination.is_symlink():
        raise ValueError('Nextcloud 34 host target already exists')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.nextcloud34-', dir=destination.parent) as temporary:
        temporary_path = Path(temporary)
        for name, contents in payload.items():
            output = temporary_path / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(contents)
            os.chmod(output, 0o644)
        os.chmod(temporary_path, 0o755)
        os.replace(temporary_path, destination)
    return destination
