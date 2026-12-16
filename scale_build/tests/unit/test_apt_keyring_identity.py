# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scale_build.utils.apt_keyring import keyring_filename

class AptKeyringIdentityTests(unittest.TestCase):
    def test_keyring_identity_follows_symlink_before_parent_component(self):
        from scale_build.utils import apt_keyring
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            (base / 'keys').mkdir()
            (base / 'vendor/nested').mkdir(parents=True)
            (base / 'keys/link').symlink_to(base / 'vendor/nested')
            repos = {'key': 'keys/link/../archive.gpg', 'additional': [
                {'key': 'keys/archive.gpg'},
            ]}
            with patch.object(apt_keyring, 'BUILDER_DIR', root):
                self.assertNotEqual(keyring_filename(repos['key'], repos),
                                    keyring_filename('keys/archive.gpg', repos))
