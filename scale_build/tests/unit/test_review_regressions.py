# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os
import subprocess
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

from scale_build import extensions
from scale_build.bootstrap import hash as hash_module
from scale_build.exceptions import CallError
from scale_build.image import update
from scale_build.packages.git import GitPackageMixin
from scale_build.utils.apt_keyring import keyring_filename


class TestAptKeyrings(unittest.TestCase):
    def test_distinct_keys_with_same_basename_get_distinct_sources(self):
        repos = {
            'key': '/usr/share/keyrings/archive.gpg',
            'url': 'https://example.invalid/debian',
            'distribution': 'trixie',
            'components': 'main',
            'additional': [
                {'key': 'keys/archive.gpg', 'url': 'https://example.invalid/vendor',
                 'distribution': 'stable', 'component': 'main'},
                {'key': '', 'url': 'https://example.invalid/fallback',
                 'distribution': 'stable', 'component': 'main'},
            ],
        }
        archive = keyring_filename(repos['key'], repos)
        vendor = keyring_filename(repos['additional'][0]['key'], repos)
        self.assertNotEqual(archive, vendor)
        with patch.object(update, 'get_apt_repos', return_value=repos):
            sources = update.get_apt_sources()
        self.assertIn(f'/etc/apt/keyrings/{archive}', sources[0])
        self.assertIn(f'/etc/apt/keyrings/{vendor}', sources[1])
        self.assertIn(f'/etc/apt/keyrings/{archive}', sources[2])

    def test_generated_name_cannot_collide_with_another_key_basename(self):
        repos = {
            'key': 'a/archive.gpg',
            'additional': [
                {'key': 'b/archive.gpg'},
                {'key': 'c/archive-62c20ef2018c.gpg'},
            ],
        }
        keys = [repos['key'], *(repo['key'] for repo in repos['additional'])]
        self.assertEqual(len({keyring_filename(key, repos) for key in keys}), len(keys))
        self.assertEqual(keyring_filename(keys[0], repos), keyring_filename('a/../a/archive.gpg', repos))

    def test_key_content_and_path_change_bootstrap_cache_identity(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, 'keys'))
            first = os.path.join(root, 'keys', 'first.gpg')
            second = os.path.join(root, 'keys', 'second.gpg')
            with open(first, 'wb') as stream:
                stream.write(b'first key material')
            repos = {
                'key': 'keys/first.gpg', 'url': 'https://example.invalid/debian',
                'distribution': 'trixie', 'additional': [
                    {'key': '', 'url': 'https://example.invalid/extra', 'distribution': 'stable'},
                ],
            }
            with (
                patch.object(hash_module, 'BUILDER_DIR', root),
                patch.object(hash_module, 'get_apt_repos', return_value=repos),
                patch.object(hash_module, 'get_repo_hash', return_value='unchanged-release'),
                patch.object(hash_module, 'get_apt_preferences', return_value='unchanged-preferences'),
            ):
                original = hash_module.get_all_repo_hash()
                with open(first, 'wb') as stream:
                    stream.write(b'updated key material')
                content_changed = hash_module.get_all_repo_hash()
                self.assertNotEqual(original, content_changed)
                with open(second, 'wb') as stream:
                    stream.write(b'updated key material')
                repos['additional'][0]['key'] = 'keys/second.gpg'
                self.assertNotEqual(hash_module.get_all_repo_hash(), content_changed)


class TestExtensionCleanup(unittest.TestCase):
    def test_same_filesystem_bind_mount_blocks_cleanup(self):
        with patch('builtins.open', mock_open(read_data=(
            '36 25 0:31 /package-cache /tmp/genasis-extension/packages rw - ext4 /dev/sda rw\n'
        ))):
            self.assertEqual(
                extensions.mounted_paths_under('/tmp/genasis-extension'),
                ['/tmp/genasis-extension/packages'],
            )

    def test_sys_mount_failure_unmounts_proc(self):
        with tempfile.TemporaryDirectory() as root:
            chroot = os.path.join(root, 'chroot')
            calls = []

            def run(command, **kwargs):
                calls.append(command)
                if command[:2] == ['mount', 'sysfs']:
                    raise CallError('sysfs mount failed')

            extension = extensions.Extension('base.squashfs', root, chroot)
            with patch.object(extensions, 'run', side_effect=run):
                with self.assertRaisesRegex(CallError, 'sysfs mount failed'):
                    extension.build('test', os.path.join(root, 'test.raw'))
            self.assertIn(['umount', os.path.join(chroot, 'proc')], calls)


class TestExactSourceRetry(unittest.TestCase):
    def test_incomplete_submodule_update_retries_without_overwriting_edits(self):
        def git(*args):
            return subprocess.check_output(['git', *args], text=True).strip()

        with tempfile.TemporaryDirectory() as root:
            child = Path(root, 'child')
            parent = Path(root, 'parent')
            git('init', '-q', str(child))
            git('-C', str(child), 'config', 'user.email', 'test@example.invalid')
            git('-C', str(child), 'config', 'user.name', 'Test')
            (child / 'content').write_text('first')
            git('-C', str(child), 'add', 'content')
            git('-C', str(child), 'commit', '-qm', 'first')
            first = git('-C', str(child), 'rev-parse', 'HEAD')
            (child / 'content').write_text('second')
            git('-C', str(child), 'commit', '-qam', 'second')
            second = git('-C', str(child), 'rev-parse', 'HEAD')

            git('init', '-q', str(parent))
            git('-C', str(parent), 'config', 'user.email', 'test@example.invalid')
            git('-C', str(parent), 'config', 'user.name', 'Test')
            git('-C', str(parent), '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(child), 'dep')
            git('-C', str(parent / 'dep'), 'checkout', '-q', first)
            git('-C', str(parent), 'add', '.')
            git('-C', str(parent), 'commit', '-qm', 'pin first')

            package = SimpleNamespace(source_path=str(parent), name='test')
            check = GitPackageMixin.check_existing_checkout_clean
            git('-C', str(parent / 'dep'), 'checkout', '-q', second)
            check(package)
            (parent / 'dep' / 'content').write_text('user edit')
            with self.assertRaisesRegex(CallError, 'submodule'):
                check(package)


if __name__ == '__main__':
    unittest.main()
