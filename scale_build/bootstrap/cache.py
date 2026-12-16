# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
import os
import shutil

from scale_build.utils.paths import CACHE_DIR
from scale_build.utils.reference_files import compare_reference_files
from scale_build.utils.run import run
from scale_build.exceptions import CallError

from .hash import atomic_write_text, get_all_repo_hash, get_reference_files_hash


class CacheMixin:

    @property
    def cache_filename(self):
        raise NotImplementedError

    @property
    def cache_file_path(self):
        return os.path.join(CACHE_DIR, self.cache_filename)

    @property
    def package_output_invalid_file_path(self):
        return f'{self.cache_file_path}.package-output-invalid'

    def mark_package_output_invalid(self):
        os.makedirs(os.path.dirname(self.package_output_invalid_file_path), exist_ok=True)
        atomic_write_text(self.package_output_invalid_file_path, 'cleanup required\n')

    def clear_package_output_invalid(self):
        if os.path.exists(self.package_output_invalid_file_path):
            os.unlink(self.package_output_invalid_file_path)

    @property
    def cache_exists(self):
        return all(
            os.path.exists(p) for p in (self.cache_file_path, self.saved_packages_file_path, self.cache_hash_file_path)
        )

    def remove_cache(self):
        for path in filter(
            lambda p: os.path.exists(p),
            (self.cache_file_path, self.cache_hash_file_path)
        ):
            os.unlink(path)

    def get_mirror_cache(self):
        if self.cache_exists:
            with open(self.cache_hash_file_path, 'r') as f:
                return f.read().strip()

    def save_build_cache(self, installed_packages):
        self.logger.debug('Caching CHROOT_BASEDIR for future runs...')
        # A failed repository refresh must not replace the inventory that
        # identifies already-built packages.
        mirror_hash = get_all_repo_hash()
        run(['mksquashfs', self.chroot_basedir, self.cache_file_path])
        self.update_saved_packages_list(installed_packages)
        self.update_reference_files_hash()
        self.update_mirror_cache(mirror_hash)
        # The package bootstrap has completed its cleanup before this point.
        self.clear_package_output_invalid()

    @property
    def mirror_cache_intact(self):
        # Compare against the last completed bootstrap inventory. A repository
        # Release change alone does not mean built packages changed.
        self._previous_installed_packages = self.installed_packages_in_cache
        current_reference_hash = get_reference_files_hash()
        saved_reference_hash = self.saved_reference_files_hash
        self._reference_files_changed = bool(
            saved_reference_hash and saved_reference_hash != current_reference_hash
        )
        intact = not os.path.exists(self.package_output_invalid_file_path)
        if os.path.exists(self.saved_packages_file_path) and self._previous_installed_packages is None:
            intact = False
            self.mark_package_output_invalid()
        if self._reference_files_changed:
            intact = False
        if not self.cache_exists:
            # No hash file? Lets remove to be safe
            intact = False
            self.logger.debug('Cache does not exist')
            if saved_reference_hash is None and os.path.exists(self.saved_packages_file_path):
                self._reference_files_changed = True
        else:
            if get_all_repo_hash() != self.get_mirror_cache():
                self.logger.debug('Upstream repo changed! Removing squashfs cache to re-create.')
                intact = False

            # Reference files can change at the same time as a repository. A
            # corrupt cache cannot establish that old package output is safe.
            try:
                self.restore_cache(self.chroot_basedir)
                for reference_file, diff in compare_reference_files(cut_nonexistent_user_group_membership=True):
                    if diff:
                        intact = False
                        self._reference_files_changed = True
                        self.logger.debug(
                            'Reference file %r changed, removing squashfs cache to re-create with it '
                            'having following diff:\n%s',
                            reference_file, '\n'.join(diff)
                        )
                        break
            except (CallError, OSError) as exc:
                intact = False
                self._reference_files_changed = True
                self.logger.warning('Cannot validate cached chroot; rebuilding it: %s', exc)
            finally:
                shutil.rmtree(self.chroot_basedir, ignore_errors=True)
            if not self._reference_files_changed and saved_reference_hash is None:
                # Migrate an intact legacy cache before removing its squashfs.
                self.update_reference_files_hash()

        if self._reference_files_changed:
            # This must survive removal of the squashfs and a failed rebuild.
            self.mark_package_output_invalid()
        if not intact:
            self.remove_cache()

        return intact

    @property
    def installed_packages_in_cache_changed(self):
        previous = (
            self._previous_installed_packages
            if hasattr(self, '_previous_installed_packages') else self.installed_packages_in_cache
        )
        return (
            os.path.exists(self.package_output_invalid_file_path)
            or getattr(self, '_reference_files_changed', False)
            or previous != self.get_packages()
        )

    def restore_cache(self, chroot_basedir):
        run(['unsquashfs', '-f', '-d', chroot_basedir, self.cache_file_path])
