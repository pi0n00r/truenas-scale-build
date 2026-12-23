import os
import stat
import tempfile
import unittest
from unittest.mock import patch

from scale_build.image import iso, update


class TestNoticeAccess(unittest.TestCase):
    def test_rootfs_notices_remain_traversable(self):
        with tempfile.TemporaryDirectory() as chroot:
            os.makedirs(os.path.join(chroot, 'etc/ssh'))
            notice_dir = os.path.join(chroot, 'usr/share/doc/example')
            os.makedirs(notice_dir)
            notice_path = os.path.join(notice_dir, 'copyright')
            with open(notice_path, 'w') as stream:
                stream.write('Example license\n')
            for path in ('var/cache/apt', 'var/lib/apt/lists', 'var/trash'):
                os.makedirs(os.path.join(chroot, path))
            with (
                patch.object(update, 'CHROOT_BASEDIR', chroot),
                patch.object(update, 'get_manifest', return_value={'base-prune': []}),
                patch.object(update, 'run_in_chroot'),
            ):
                update.clean_rootfs()
            doc_root = os.path.join(chroot, 'usr/share/doc')
            self.assertEqual(stat.S_IMODE(os.stat(doc_root).st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(os.stat(notice_dir).st_mode), 0o755)
            with open(notice_path) as stream:
                self.assertEqual(stream.read(), 'Example license\n')

    def test_live_iso_does_not_exclude_notices(self):
        with patch.object(iso, 'CHROOT_BASEDIR', '/tmp/example-chroot'):
            excluded = tuple(iso.pruning_cd_basedir_contents())
        self.assertNotIn('usr/share/doc', excluded)
