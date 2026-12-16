# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import unittest
from unittest.mock import patch

from scale_build.exceptions import CallError
from scale_build.utils import manifest as manifest_module


class TestVendorAptOverride(unittest.TestCase):
    def tearDown(self):
        manifest_module.get_apt_repos.cache_clear()

    def test_disposable_build_uses_mirror_but_installed_sources_do_not(self):
        with patch.object(manifest_module, 'APT_BASE_CUSTOM', None), patch.object(
            manifest_module, 'GENASIS_VENDOR_APT_BASE', 'http://127.0.0.1:8765/'
        ):
            build = manifest_module.get_apt_repos(check_custom=True)
            installed = manifest_module.get_apt_repos(check_custom=False)
        self.assertEqual(build['url'], installed['url'])
        self.assertEqual(
            [repo['url'] for repo in build['additional'] if '127.0.0.1' in repo['url']],
            ['http://127.0.0.1:8765/debian-debug/',
             'http://127.0.0.1:8765/netdata/',
             'http://127.0.0.1:8765/docker/'],
        )
        self.assertTrue(all('127.0.0.1' not in repo['url'] for repo in installed['additional']))

    def test_rejects_non_http_mirror(self):
        with patch.object(manifest_module, 'GENASIS_VENDOR_APT_BASE', 'file:/tmp/mirror/'):
            with self.assertRaisesRegex(CallError, 'HTTP'):
                manifest_module.get_apt_repos(check_custom=True)


if __name__ == '__main__':
    unittest.main()
