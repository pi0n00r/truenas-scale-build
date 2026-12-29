import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scale_build.exceptions import CallError
from scale_build.packages.package import Package


class DebianVersionTest(unittest.TestCase):
    def package(self, **kwargs):
        return Package(name='example', branch='reviewed', repo='https://example.invalid/source', **kwargs)

    def test_legacy_command_is_unchanged(self):
        package = self.package(generate_version=False)
        self.assertEqual(package.changelog_command, 'dch -b -M --force-distribution '
                         "--distribution bullseye-truenas-unstable 'Tagged from truenas-build'")
        with patch('scale_build.packages.build.datetime') as clock:
            clock.today.return_value.strftime.return_value = '20261229000000'
            self.assertEqual(self.package().changelog_command, 'dch -b -M  -v 20261229000000~truenas+1 '
                             "--force-distribution --distribution bullseye-truenas-unstable 'Tagged from truenas-build'")

    def test_explicit_version_uses_one_configuration_independent_command(self):
        package = self.package(generate_version=False, debian_version='2.4.5-1genasis2')
        self.assertEqual(package.changelog_command, 'dch --no-conf -b -M -v 2.4.5-1genasis2 '
                         "--force-distribution --distribution bullseye-truenas-unstable 'Tagged from truenas-build'")

    def test_invalid_and_conflicting_versions_are_rejected(self):
        with self.assertRaisesRegex(CallError, 'generate_version=false'):
            self.package(debian_version='2.4.5-1genasis2')
        for version in ('', 2, 'foo', '1;id', '1\n2', '1$(id)', '1-', ' 1.0', '-1.0'):
            with self.subTest(version=version), self.assertRaisesRegex(CallError, 'Invalid explicit'):
                self.package(generate_version=False, debian_version=version)

    def test_build_hash_invalidates_only_explicit_version_packages(self):
        with patch('scale_build.packages.package.run', return_value=SimpleNamespace(stdout='abc123\n')):
            self.assertEqual(self.package(generate_version=False).build_hash, 'abc123')
            for version in ('2.4.5-1genasis2', '2.4.5-1genasis3'):
                package = self.package(generate_version=False, debian_version=version)
                self.assertEqual(package.source_hash, 'abc123')
                self.assertEqual(package.build_hash, f'abc123:debian_version={version}')

    @unittest.skipUnless(shutil.which('dch'), 'real dch is required on the release builder')
    def test_real_dch_preserves_final_revision_under_user_configuration(self):
        for heuristic in ('changelog', 'log'):
            for variant in ('openzfs', 'openzfs-dbg'):
                with self.subTest(heuristic=heuristic, variant=variant), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    (root / 'debian').mkdir()
                    source = os.environ.get('GENASIS_TEST_OPENZFS_SOURCE')
                    if source:
                        source = Path(source)
                        changelog = (source / 'contrib/debian/changelog.in').read_text()
                        changelog = changelog.replace('(@VERSION@-1)', '(2.4.5-1genasis1)', 1)
                        changelog = changelog.replace('@VERSION@', '2.4.5')
                        shutil.copyfile(source / 'contrib/debian/control', root / 'debian/control')
                    else:
                        changelog = ('openzfs-linux (2.4.5-1genasis1) unstable; urgency=low\n\n'
                                     '  * Prepared source.\n\n'
                                     ' -- Package Builder <builder@example.invalid>  Mon, 28 Dec 2026 00:00:00 +0000\n')
                        (root / 'debian/control').write_text('Source: openzfs-linux\n\nPackage: openzfs-zfsutils\n')
                    (root / 'debian/changelog').write_text(changelog)
                    (root / '.devscripts').write_text(f'DEBCHANGE_RELEASE_HEURISTIC={heuristic}\n')
                    package = self.package(generate_version=False, debian_version='2.4.5-1genasis2')
                    environment = {**os.environ, 'HOME': str(root), 'DEBEMAIL': 'builder@example.invalid',
                                   'DEBFULLNAME': 'Package Builder'}
                    for attempt in range(2):
                        subprocess.run(['sh', '-eu', '-c', package.changelog_command], cwd=root,
                                       env=environment, check=True, capture_output=True)
                        version = subprocess.check_output(['dpkg-parsechangelog', '-S', 'Version'], cwd=root, text=True)
                        self.assertEqual(version.strip(), package.debian_version)
