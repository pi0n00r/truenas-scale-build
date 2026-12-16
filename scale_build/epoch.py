# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import logging
import os

from .clean import complete_cleanup
from .config import FORCE_CLEANUP_WITH_EPOCH_CHANGE
from .exceptions import CallError
from .preflight import setup_dirs
from .utils.cpu_profile import CPU_PROFILE
from .utils.manifest import get_manifest
from .utils.paths import BUILDER_DIR, LOG_DIR, PKG_DIR, SOURCES_DIR, TMP_DIR


logger = logging.getLogger(__name__)
EPOCH_PATH = os.path.join(TMP_DIR, '.buildEpoch')
CLEANUP_REQUIRED_PATH = os.path.join(BUILDER_DIR, '.build-cleanup-required')


def update_epoch(epoch_value):
    os.makedirs(TMP_DIR, exist_ok=True)
    with open(EPOCH_PATH, 'w') as f:
        f.write(str(epoch_value))


def force_cleanup(current_epoch):
    # This marker survives partial deletion of TMP_DIR, including .buildEpoch.
    with open(CLEANUP_REQUIRED_PATH, 'w') as stream:
        stream.write(current_epoch)
    complete_cleanup()
    remaining = [path for path in (LOG_DIR, SOURCES_DIR, TMP_DIR) if os.path.lexists(path)]
    if remaining:
        raise CallError('Build cleanup incomplete; old package output may remain: ' + ', '.join(remaining))
    setup_dirs()
    update_epoch(current_epoch)
    os.unlink(CLEANUP_REQUIRED_PATH)


def check_epoch():
    current_epoch = str(get_manifest()['build-epoch'])
    if CPU_PROFILE != 'generic':
        current_epoch = f'{current_epoch}:{CPU_PROFILE}'
    if os.path.exists(CLEANUP_REQUIRED_PATH):
        if not FORCE_CLEANUP_WITH_EPOCH_CHANGE:
            raise CallError('Previous build cleanup is incomplete; resume with FORCE_CLEANUP_WITH_EPOCH_CHANGE=1')
        force_cleanup(current_epoch)
        return
    if os.path.exists(EPOCH_PATH):
        with open(EPOCH_PATH, 'r') as f:
            epoch_num = f.read().strip()
            if epoch_num != current_epoch:
                if FORCE_CLEANUP_WITH_EPOCH_CHANGE:
                    logger.warning('Build epoch changed! Removing temporary files and forcing clean build.')
                    force_cleanup(current_epoch)
                else:
                    raise CallError(
                        'Build epoch changed, either run "make clean" or set '
                        '"FORCE_CLEANUP_WITH_EPOCH_CHANGE" environment variable to proceed.'
                    )
    else:
        if os.path.isdir(PKG_DIR) and any(
            name.endswith(('.deb', '.udeb')) for name in os.listdir(PKG_DIR)
        ):
            raise CallError('Existing packages have no build profile marker; run "make clean" first.')
        update_epoch(current_epoch)
