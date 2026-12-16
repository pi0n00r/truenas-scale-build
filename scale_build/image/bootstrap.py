# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import logging
import os
import shutil

from scale_build.utils.run import run
from scale_build.utils.paths import CHROOT_BASEDIR, PKG_DIR, TMPFS

from .utils import PACKAGE_PATH


logger = logging.getLogger(__name__)


def setup_chroot_basedir(bootstrapdir_obj):
    if os.path.exists(CHROOT_BASEDIR):
        shutil.rmtree(CHROOT_BASEDIR)
    os.makedirs(TMPFS, exist_ok=True)
    run(['mount', '-t', 'tmpfs', '-o', 'size=20G', 'tmpfs', TMPFS])
    bootstrapdir_obj.restore_cache(CHROOT_BASEDIR)
    run(['mount', 'proc', os.path.join(CHROOT_BASEDIR, 'proc'), '-t', 'proc'])
    run(['mount', 'sysfs', os.path.join(CHROOT_BASEDIR, 'sys'), '-t', 'sysfs'])
    os.makedirs(PACKAGE_PATH, exist_ok=True)
    run(['mount', '--bind', PKG_DIR, PACKAGE_PATH])


def umount_tmpfs_and_clean_chroot_dir():
    umount_chroot_basedir()
    for path in (PACKAGE_PATH, os.path.join(CHROOT_BASEDIR, 'proc'),
                 os.path.join(CHROOT_BASEDIR, 'sys/firmware/efi/efivars'),
                 os.path.join(CHROOT_BASEDIR, 'sys')):
        if os.path.ismount(path):
            raise RuntimeError(f'Cannot remove mounted image directory: {path}')
    if os.path.exists(CHROOT_BASEDIR):
        shutil.rmtree(CHROOT_BASEDIR)
    run(['umount', '-f', TMPFS], check=False, log=False)


def umount_chroot_basedir():
    for command in (
        ['umount', '-f', PACKAGE_PATH],
        ['umount', '-f', os.path.join(CHROOT_BASEDIR, 'proc')],
        ['umount', '-f', os.path.join(CHROOT_BASEDIR, 'sys/firmware/efi/efivars')],
        ['umount', '-f', os.path.join(CHROOT_BASEDIR, 'sys')],
    ):
        run(command, check=False, log=False)


def clean_mounts():
    umount_tmpfs_and_clean_chroot_dir()
