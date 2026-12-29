# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os
import unittest
from unittest.mock import patch

from scale_build.image import update


class TestOptionalNextcloudHostSource(unittest.TestCase):
    def test_plain_image_build_does_not_stage_nc34(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(update, 'stage_nextcloud34_host') as stage:
            self.assertFalse(update.stage_requested_nextcloud34_host('/rootfs'))
        stage.assert_not_called()

    def test_explicit_bundle_still_uses_exact_hash_verifier(self):
        with patch.dict(os.environ, {'GENASIS_NC34_HOST_BUNDLE': '/bundle.tar'}, clear=True), patch.object(update, 'stage_nextcloud34_host') as stage:
            self.assertTrue(update.stage_requested_nextcloud34_host('/rootfs'))
        stage.assert_called_once_with('/rootfs', '/bundle.tar')

    def test_invalid_explicit_bundle_fails_instead_of_being_ignored(self):
        with patch.dict(os.environ, {'GENASIS_NC34_HOST_BUNDLE': ''}, clear=True), patch.object(update, 'stage_nextcloud34_host', side_effect=ValueError('bundle invalid')):
            with self.assertRaisesRegex(ValueError, 'bundle invalid'):
                update.stage_requested_nextcloud34_host('/rootfs')
