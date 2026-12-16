# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import json
import logging
import os
import shutil

from .utils.paths import HASH_DIR, LOG_DIR, PKG_DIR, SOURCES_DIR, TMP_DIR
from .utils.run import run


logger = logging.getLogger(__name__)


def clean_bootstrap_logs():
    with os.scandir(LOG_DIR) as logdir:
        for i in logdir:
            if i.is_file() and i.name.startswith('bootstrap'):
                os.unlink(i.path)


def clean_packages():
    for path in (HASH_DIR, PKG_DIR):
        try:
            shutil.rmtree(path)
        except FileNotFoundError:
            pass
        # Other cleanup failures must stop the build. Otherwise a retry could
        # accept stale package output after its invalidation marker is cleared.
        os.makedirs(path, exist_ok=True)


def unmount_build_mounts():
    root = os.path.abspath(TMP_DIR)
    if os.path.realpath(root) != root:
        raise ValueError(f'Refusing symlinked build cleanup root: {root}')
    output = run(['findmnt', '-J', '-l', '-o', 'TARGET'], log=False).stdout
    mounts = json.loads(output)['filesystems']
    for target in sorted({entry['target'] for entry in mounts}, key=len, reverse=True):
        if target == root or target.startswith(root + os.sep):
            run(['umount', '-f', target], log=False)


def complete_cleanup():
    unmount_build_mounts()
    for path in (LOG_DIR, SOURCES_DIR, TMP_DIR):
        try:
            shutil.rmtree(path)
        except (FileNotFoundError, NotADirectoryError):
            # these shouldn't happen but they're explicitly
            # ignored so a comment can be made and you are
            # able to gather context
            continue
    logger.debug('Removed %s, %s, and %s directories', LOG_DIR, SOURCES_DIR, TMP_DIR)
