# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
import copy
import unittest

from unittest.mock import patch

from scale_build.exceptions import CallError
from scale_build.utils import manifest


class LockedForkSourcesTest(unittest.TestCase):
    def test_exact_locked_fork_sources_are_accepted(self):
        with patch.object(manifest, 'SKIP_SOURCE_REPO_VALIDATION', False):
            manifest.validate_manifest()

    def test_unlocked_fork_source_is_rejected(self):
        for repo in (
            'https://github.com/pi0n00r/unpinned-middleware',
            'https://github.com/another-owner/truenas-middleware',
        ):
            with self.subTest(repo=repo):
                candidate = copy.deepcopy(manifest.get_manifest())
                next(source for source in candidate['sources'] if source['name'] == 'truenas')['repo'] = repo
                with patch.object(manifest, 'get_manifest', return_value=candidate), \
                        patch.object(manifest, 'SKIP_SOURCE_REPO_VALIDATION', False):
                    with self.assertRaisesRegex(CallError, 'truenas'):
                        manifest.validate_manifest()
