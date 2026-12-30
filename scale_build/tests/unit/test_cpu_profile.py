# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os
import shutil
import subprocess
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from scale_build.exceptions import CallError
from scale_build import epoch
from scale_build.utils import cpu_profile


class TestCpuProfile(unittest.TestCase):
    def test_incus_build_uses_available_processors(self):
        script = Path(__file__).resolve().parents[3] / 'scripts/incus/build.sh'
        command = next(line for line in script.read_text().splitlines() if line.startswith('dpkg-buildpackage '))
        for processors in (2, 8):
            with self.subTest(processors=processors):
                stubs = (
                    f"nproc() {{ printf '%s\\n' {processors}; }}\n"
                    "dpkg-buildpackage() { printf '%s\\n' \"$@\"; }\n"
                )
                result = subprocess.run(
                    ['bash', '-eu', '-c', stubs + command], check=True, capture_output=True, text=True,
                )
                self.assertEqual(result.stdout.splitlines(), ['-us', '-uc', '-b', f'-j{processors}'])

    def test_goldmont_sets_instruction_target(self):
        self.assertEqual(cpu_profile.profile_flags('goldmont'), '-march=goldmont')

    def test_explicit_v3_is_not_redirected(self):
        self.assertEqual(cpu_profile.profile_flags('x86-64-v3'), '-march=x86-64-v3')

    def test_compiler_target_is_not_permission_listed(self):
        self.assertEqual(cpu_profile.profile_flags('znver4'), '-march=znver4')

    def test_explicit_compiler_flags_pass_unchanged(self):
        flags = '-march=x86-64-v3 -mtune=znver4'
        self.assertEqual(cpu_profile.profile_flags(flags), flags)

    def test_unrecognized_target_reaches_compiler(self):
        self.assertEqual(cpu_profile.profile_flags('future-cpu'), '-march=future-cpu')

    def test_profile_change_refuses_cached_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            epoch_path = os.path.join(tmp, '.buildEpoch')
            with open(epoch_path, 'w') as f:
                f.write('14')
            with (
                patch.object(epoch, 'EPOCH_PATH', epoch_path),
                patch.object(epoch, 'CLEANUP_REQUIRED_PATH', os.path.join(tmp, '.cleanup-required')),
                patch.object(epoch, 'CPU_PROFILE', 'x86-64-v3'),
                patch.object(epoch, 'get_manifest', return_value={'build-epoch': 14}),
                patch.object(epoch, 'FORCE_CLEANUP_WITH_EPOCH_CHANGE', False),
            ):
                with self.assertRaisesRegex(CallError, 'Build epoch changed'):
                    epoch.check_epoch()

    def test_failed_profile_cleanup_keeps_old_epoch_marker(self):
        with tempfile.TemporaryDirectory() as root:
            tmp = os.path.join(root, 'tmp')
            os.mkdir(tmp)
            epoch_path = os.path.join(tmp, '.buildEpoch')
            with open(epoch_path, 'w') as stream:
                stream.write('14')
            with (
                patch.object(epoch, 'TMP_DIR', tmp),
                patch.object(epoch, 'EPOCH_PATH', epoch_path),
                patch.object(epoch, 'CLEANUP_REQUIRED_PATH', os.path.join(root, '.cleanup-required')),
                patch.object(epoch, 'LOG_DIR', os.path.join(root, 'logs')),
                patch.object(epoch, 'SOURCES_DIR', os.path.join(root, 'sources')),
                patch.object(epoch, 'CPU_PROFILE', 'x86-64-v3'),
                patch.object(epoch, 'get_manifest', return_value={'build-epoch': 14}),
                patch.object(epoch, 'FORCE_CLEANUP_WITH_EPOCH_CHANGE', True),
                patch.object(epoch, 'complete_cleanup'),
                patch.object(epoch, 'setup_dirs') as setup,
            ):
                with self.assertRaisesRegex(CallError, 'cleanup incomplete'):
                    epoch.check_epoch()
                setup.assert_not_called()
                with open(epoch_path) as stream:
                    self.assertEqual(stream.read(), '14')

    def test_successful_profile_cleanup_records_new_marker(self):
        with tempfile.TemporaryDirectory() as root:
            tmp = os.path.join(root, 'tmp')
            os.mkdir(tmp)
            epoch_path = os.path.join(tmp, '.buildEpoch')
            with open(epoch_path, 'w') as stream:
                stream.write('14')
            with (
                patch.object(epoch, 'TMP_DIR', tmp),
                patch.object(epoch, 'EPOCH_PATH', epoch_path),
                patch.object(epoch, 'CLEANUP_REQUIRED_PATH', os.path.join(root, '.cleanup-required')),
                patch.object(epoch, 'LOG_DIR', os.path.join(root, 'logs')),
                patch.object(epoch, 'SOURCES_DIR', os.path.join(root, 'sources')),
                patch.object(epoch, 'CPU_PROFILE', 'x86-64-v3'),
                patch.object(epoch, 'get_manifest', return_value={'build-epoch': 14}),
                patch.object(epoch, 'FORCE_CLEANUP_WITH_EPOCH_CHANGE', True),
                patch.object(epoch, 'complete_cleanup', side_effect=lambda: shutil.rmtree(tmp)),
                patch.object(epoch, 'setup_dirs', side_effect=lambda: os.mkdir(tmp)),
            ):
                epoch.check_epoch()
                with open(epoch_path) as stream:
                    self.assertEqual(stream.read(), '14:x86-64-v3')

    def test_failed_cleanup_marker_forces_retry_even_for_generic_profile(self):
        with tempfile.TemporaryDirectory() as root:
            tmp = os.path.join(root, 'tmp')
            os.mkdir(tmp)
            epoch_path = os.path.join(tmp, '.buildEpoch')
            marker = os.path.join(root, '.cleanup-required')
            with open(epoch_path, 'w') as stream:
                stream.write('14:x86-64-v3')
            calls = 0

            def cleanup():
                nonlocal calls
                calls += 1
                if calls == 1:
                    os.unlink(epoch_path)
                else:
                    shutil.rmtree(tmp)

            with (
                patch.object(epoch, 'TMP_DIR', tmp),
                patch.object(epoch, 'EPOCH_PATH', epoch_path),
                patch.object(epoch, 'CLEANUP_REQUIRED_PATH', marker),
                patch.object(epoch, 'LOG_DIR', os.path.join(root, 'logs')),
                patch.object(epoch, 'SOURCES_DIR', os.path.join(root, 'sources')),
                patch.object(epoch, 'CPU_PROFILE', 'generic'),
                patch.object(epoch, 'get_manifest', return_value={'build-epoch': 14}),
                patch.object(epoch, 'FORCE_CLEANUP_WITH_EPOCH_CHANGE', True),
                patch.object(epoch, 'complete_cleanup', side_effect=cleanup),
                patch.object(epoch, 'setup_dirs', side_effect=lambda: os.mkdir(tmp)),
            ):
                with self.assertRaisesRegex(CallError, 'cleanup incomplete'):
                    epoch.check_epoch()
                self.assertTrue(os.path.exists(marker))
                self.assertFalse(os.path.exists(epoch_path))
                epoch.check_epoch()
                self.assertFalse(os.path.exists(marker))
                with open(epoch_path) as stream:
                    self.assertEqual(stream.read(), '14')


if __name__ == '__main__':
    unittest.main()
