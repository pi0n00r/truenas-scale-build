# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import logging
import os
import shutil
import tempfile

from scale_build.clean import clean_packages
from scale_build.exceptions import CallError
from scale_build.utils.apt_keyring import keyring_filename
from scale_build.utils.manifest import get_manifest, get_apt_repos
from scale_build.utils.paths import BUILDER_DIR, CHROOT_BASEDIR, PKG_DIR, REFERENCE_FILES, REFERENCE_FILES_DIR
from scale_build.utils.run import run

from .cache import CacheMixin
from .hash import HashMixin
from .utils import get_apt_preferences


logger = logging.getLogger(__name__)


def materialize_keyring(key: str, destination: str) -> None:
    source = key if os.path.isabs(key) else os.path.join(BUILDER_DIR, key)
    with open(source, 'rb') as stream:
        armored = stream.read(32).startswith(b'-----BEGIN PGP')
    if armored:
        run(['gpg', '--batch', '--yes', '--dearmor', '--output', destination, source])
    else:
        shutil.copyfile(source, destination)


class BootstrapDir(CacheMixin, HashMixin):

    def __init__(self):
        self.logger = logger
        self.chroot_basedir = CHROOT_BASEDIR

    def setup(self):
        self.clean_setup()
        try:
            self.setup_impl()
        finally:
            self.clean_setup()

    def _debootstrap_first_stage(self, foreign=False):
        manifest = get_manifest()
        with tempfile.TemporaryDirectory(prefix='genasis-keyring-') as directory:
            keyring = os.path.join(directory, 'archive.gpg')
            materialize_keyring(manifest['apt-repos']['key'], keyring)
            options = ['--foreign'] if foreign else []
            run(['debootstrap', *self.deopts, *options, '--keyring', keyring,
                 manifest['debian_release'], self.chroot_basedir,
                 get_apt_repos(check_custom=True)['url']])

    def debootstrap_debian(self):
        self._debootstrap_first_stage()

    def setup_impl(self):
        if self.mirror_cache_intact:
            # Mirror cache is intact, we do not need to re-create the bootstrap directory
            self.logger.debug('Basechroot cache is intact and does not need to be changed')
            return

        apt_repos = get_apt_repos(check_custom=True)
        self.debootstrap_debian()
        self.setup_mounts()

        self.logger.debug('Updating apt preferences')
        apt_path = os.path.join(self.chroot_basedir, 'etc/apt')
        apt_sources_path = os.path.join(apt_path, 'sources.list')

        # Set up apt preferences
        with open(os.path.join(apt_path, 'preferences'), 'w') as f:
            f.write(get_apt_preferences())

        # Create keyrings directory in chroot
        keyring_dir = os.path.join(self.chroot_basedir, 'etc/apt/keyrings')
        os.makedirs(keyring_dir, exist_ok=True)

        # Keep each repository bound to the key declared in the manifest.
        archive_key = apt_repos['key']
        archive_key_name = keyring_filename(archive_key, apt_repos)
        materialize_keyring(archive_key, os.path.join(keyring_dir, archive_key_name))

        # Build sources.list with signed-by directives
        # Main repository
        apt_sources = [
            f'deb [signed-by=/etc/apt/keyrings/{archive_key_name}] '
            f'{apt_repos["url"]} {apt_repos["distribution"]} {apt_repos["components"]}'
        ]

        # Add additional repos
        for repo in apt_repos['additional']:
            self.logger.debug('Adding additional repo: %r', repo['url'])
            key = repo.get('key') or archive_key
            key_name = keyring_filename(key, apt_repos)
            key_path = os.path.join(keyring_dir, key_name)
            if not os.path.exists(key_path):
                materialize_keyring(key, key_path)
            apt_sources.append(
                f'deb [signed-by=/etc/apt/keyrings/{key_name}] '
                f'{repo["url"]} {repo["distribution"]} {repo["component"]}'
            )

        # Write initial sources.list
        with open(apt_sources_path, 'w') as f:
            f.write('\n'.join(apt_sources))

        # Update and upgrade
        run(['chroot', self.chroot_basedir, 'apt', 'update'])
        run(['chroot', self.chroot_basedir, 'apt', 'upgrade', '-y'])

        if self.extra_packages_to_install:
            run(['chroot', self.chroot_basedir, 'apt', 'install', '-y'] + self.extra_packages_to_install)

        installed_packages = self.get_packages()

        self.after_extra_packages_installation_steps()

        # Put our local package up at the top of the food chain
        apt_sources.insert(0, 'deb [trusted=yes] file:/packages /')
        with open(apt_sources_path, 'w') as f:
            f.write('\n'.join(apt_sources))

        self.clean_mounts()
        self.save_build_cache(installed_packages)

    def after_extra_packages_installation_steps(self):
        pass

    @property
    def extra_packages_to_install(self):
        raise NotImplementedError

    @property
    def deopts(self):
        raise NotImplementedError

    def setup_mounts(self):
        run(['mount', 'proc', os.path.join(self.chroot_basedir, 'proc'), '-t', 'proc'])
        run(['mount', 'sysfs', os.path.join(self.chroot_basedir, 'sys'), '-t', 'sysfs'])

    def clean_mounts(self):
        for command in (
            ['umount', '-f', os.path.join(self.chroot_basedir, 'proc')],
            ['umount', '-f', os.path.join(self.chroot_basedir, 'sys/firmware/efi/efivars')],
            ['umount', '-f', os.path.join(self.chroot_basedir, 'sys')],
        ):
            run(command, check=False, log=False)
        for path in ('proc', 'sys/firmware/efi/efivars', 'sys'):
            if os.path.ismount(os.path.join(self.chroot_basedir, path)):
                raise RuntimeError(f'Cannot remove mounted bootstrap directory: {path}')

    def clean_setup(self):
        self.clean_mounts()
        if os.path.exists(self.chroot_basedir):
            shutil.rmtree(self.chroot_basedir)


class RootfsBootstrapDir(BootstrapDir):

    @property
    def deopts(self):
        return []

    @property
    def extra_packages_to_install(self):
        return []

    @property
    def cache_filename(self):
        return 'basechroot-rootfs.squashfs'

    def debootstrap_debian(self):
        self._debootstrap_first_stage(foreign=True)
        for reference_file in REFERENCE_FILES:
            shutil.copyfile(
                os.path.join(REFERENCE_FILES_DIR, reference_file),
                os.path.join(self.chroot_basedir, reference_file)
            )
        run(['chroot', self.chroot_basedir, '/debootstrap/debootstrap', '--second-stage'])
        # For some reason debootstrap --second stage is removing ftp group, it does get added back by some
        # other package later on but currently it results in base cache not reflecting reference files
        # so we add it back here
        # FIXME: Figure out why debootstrap --second-stage is removing ftp group
        shutil.copyfile(os.path.join(REFERENCE_FILES_DIR, 'etc/group'), os.path.join(self.chroot_basedir, 'etc/group'))


class PackageBootstrapDir(RootfsBootstrapDir):

    @property
    def extra_packages_to_install(self):
        return ['build-essential', 'dh-make', 'devscripts', 'fakeroot']

    @property
    def cache_filename(self):
        return 'basechroot-package.squashfs'

    def after_extra_packages_installation_steps(self):
        if self.installed_packages_in_cache_changed:
            self.mark_package_output_invalid()
            existing = os.path.isdir(PKG_DIR) and any(
                name.endswith(('.deb', '.udeb')) for name in os.listdir(PKG_DIR)
            )
            if existing and os.environ.get('GENASIS_ALLOW_PACKAGE_CACHE_RESET') != '1':
                raise CallError(
                    'Base package inventory changed; preserve a verified VM snapshot before setting '
                    'GENASIS_ALLOW_PACKAGE_CACHE_RESET=1 to discard existing package output'
                )
            clean_packages()


class CdromBootstrapDirectory(BootstrapDir):

    @property
    def deopts(self):
        return ['--components=main,contrib,nonfree', '--variant=minbase', '--include=systemd-sysv,gnupg']

    @property
    def extra_packages_to_install(self):
        return []

    @property
    def cache_filename(self):
        return 'basechroot-cdrom.squashfs'
