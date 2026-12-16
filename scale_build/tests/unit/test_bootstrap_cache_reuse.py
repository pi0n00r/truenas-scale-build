# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import json
import logging
import os
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scale_build.bootstrap import bootstrapdir
from scale_build.bootstrap import cache as cache_module
from scale_build.bootstrap.cache import CacheMixin
from scale_build.bootstrap.hash import HashMixin
from scale_build.exceptions import CallError


class _Cache(CacheMixin, HashMixin):
    def __init__(self, root, installed):
        self.root = Path(root)
        self.chroot_basedir = str(self.root / 'chroot')
        self.installed = installed
        self.logger = logging.getLogger(__name__)

    @property
    def cache_filename(self):
        return 'base.squashfs'

    @property
    def cache_file_path(self):
        return str(self.root / self.cache_filename)

    @property
    def saved_packages_file_path(self):
        return str(self.root / 'packages.json')

    @property
    def cache_hash_file_path(self):
        return str(self.root / 'base.hash')

    def get_packages(self):
        return self.installed

    def restore_cache(self, destination):
        os.mkdir(destination)


class TestBootstrapCacheReuse(unittest.TestCase):
    def make_cache(self, root, installed):
        cache = _Cache(root, installed)
        Path(cache.cache_file_path).touch()
        Path(cache.cache_hash_file_path).write_text('old')
        Path(cache.saved_packages_file_path).write_text(json.dumps({'base': {'version': '1'}}))
        return cache

    def test_repo_metadata_change_preserves_unchanged_package_inventory(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            with (
                patch.object(cache_module, 'get_all_repo_hash', return_value='new'),
                patch.object(cache_module, 'compare_reference_files', return_value=[]),
            ):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertFalse(cache.installed_packages_in_cache_changed)
            self.assertTrue(Path(cache.saved_packages_file_path).exists())
            self.assertFalse(Path(cache.package_output_invalid_file_path).exists())

            # A failed repository refresh starts a new process without a
            # replacement cache; it still needs the old package inventory.
            retry = _Cache(root, {'base': {'version': '1'}})
            self.assertFalse(retry.mirror_cache_intact)
            self.assertFalse(retry.installed_packages_in_cache_changed)

    def test_corrupt_cache_rebuilds_without_reusing_package_output(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            with (
                patch.object(cache_module, 'get_all_repo_hash', return_value='old'),
                patch.object(cache, 'restore_cache', side_effect=CallError('corrupt squashfs')),
            ):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertTrue(cache.installed_packages_in_cache_changed)
            self.assertFalse(Path(cache.cache_file_path).exists())
            self.assertTrue(Path(cache.saved_packages_file_path).exists())
            self.assertTrue(Path(cache.package_output_invalid_file_path).exists())

    def test_missing_squashfs_detects_reference_change_after_failed_refresh(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            Path(cache.reference_files_hash_file_path).write_text('old-reference')
            Path(cache.cache_file_path).unlink()
            with patch.object(cache_module, 'get_reference_files_hash', return_value='new-reference'):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertTrue(cache.installed_packages_in_cache_changed)
            self.assertTrue(Path(cache.package_output_invalid_file_path).exists())

    def test_invalid_inventory_marks_package_output_before_reconstruction(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            Path(cache.saved_packages_file_path).write_text('{invalid')
            with (
                patch.object(cache_module, 'get_all_repo_hash', return_value='old'),
                patch.object(cache_module, 'compare_reference_files', return_value=[]),
            ):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertTrue(cache.installed_packages_in_cache_changed)
            self.assertTrue(Path(cache.package_output_invalid_file_path).exists())

    def test_failed_repository_hash_does_not_replace_saved_inventory(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '2'}})
            with (
                patch.object(cache_module, 'run') as run,
                patch.object(cache_module, 'get_all_repo_hash', side_effect=CallError('repository unavailable')),
            ):
                with self.assertRaisesRegex(CallError, 'repository unavailable'):
                    cache.save_build_cache({'base': {'version': '2'}})
                run.assert_not_called()
            self.assertEqual(cache.installed_packages_in_cache, {'base': {'version': '1'}})

    def test_changed_package_inventory_requires_rebuild(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '2'}})
            with (
                patch.object(cache_module, 'get_all_repo_hash', return_value='new'),
                patch.object(cache_module, 'compare_reference_files', return_value=[]),
            ):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertTrue(cache.installed_packages_in_cache_changed)

    def test_reference_file_change_requires_rebuild(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            with (
                patch.object(cache_module, 'get_all_repo_hash', return_value='old'),
                patch.object(cache_module, 'compare_reference_files', return_value=[('etc/group', ['changed'])]),
            ):
                self.assertFalse(cache.mirror_cache_intact)
            self.assertTrue(cache.installed_packages_in_cache_changed)
            self.assertTrue(Path(cache.package_output_invalid_file_path).exists())

            # The safety state survives a failed bootstrap and a new process.
            retry = _Cache(root, {'base': {'version': '1'}})
            self.assertFalse(retry.mirror_cache_intact)
            self.assertTrue(retry.installed_packages_in_cache_changed)

    def test_package_cache_reset_requires_explicit_override(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, 'completed.deb').touch()
            cache = SimpleNamespace(installed_packages_in_cache_changed=True,
                                    mark_package_output_invalid=Mock())
            with (
                patch.object(bootstrapdir, 'PKG_DIR', root),
                patch.object(bootstrapdir, 'clean_packages') as clean,
                patch.dict(os.environ, {}, clear=True),
            ):
                with self.assertRaisesRegex(CallError, 'verified VM snapshot'):
                    bootstrapdir.PackageBootstrapDir.after_extra_packages_installation_steps(cache)
                clean.assert_not_called()
                cache.mark_package_output_invalid.assert_called_once_with()
                with patch.dict(os.environ, {'GENASIS_ALLOW_PACKAGE_CACHE_RESET': '1'}):
                    bootstrapdir.PackageBootstrapDir.after_extra_packages_installation_steps(cache)
                clean.assert_called_once_with()

    def test_failed_package_cleanup_keeps_retry_marker(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.make_cache(root, {'base': {'version': '1'}})
            cache.mark_package_output_invalid()
            Path(root, 'completed.deb').touch()
            with (
                patch.object(bootstrapdir, 'PKG_DIR', root),
                patch.object(bootstrapdir, 'clean_packages', side_effect=OSError('cleanup failed')),
                patch.dict(os.environ, {'GENASIS_ALLOW_PACKAGE_CACHE_RESET': '1'}),
            ):
                with self.assertRaisesRegex(OSError, 'cleanup failed'):
                    bootstrapdir.PackageBootstrapDir.after_extra_packages_installation_steps(cache)
            self.assertTrue(Path(cache.package_output_invalid_file_path).exists())


if __name__ == '__main__':
    unittest.main()
