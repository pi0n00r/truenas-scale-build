import importlib.util
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('admin_contract', ROOT / 'scripts/check-admin-console-contract.py')
contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contract)


def member(name, uid=950, gid=950, mode=0o700, kind=tarfile.DIRTYPE):
    entry = tarfile.TarInfo(name)
    entry.uid, entry.gid, entry.mode, entry.type = uid, gid, mode, kind
    return entry


def homes():
    return [member('./home/' + username + '/') for username in contract.ADMIN_HOMES] + [
        member('./root/', uid=0, gid=0),
    ]


class AdminHomePackagingTest(unittest.TestCase):
    def test_source_control_requires_root_ownership_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            control = Path(directory) / 'control'
            control.write_text('Source: truenas-files\nRules-Requires-Root: binary-targets\n\nPackage: truenas-files\n')
            contract.verify_packaging_control(control)
            for text in (
                'Source: truenas-files\n\nPackage: truenas-files\n',
                'Source: truenas-files\nRules-Requires-Root: no\n\nPackage: truenas-files\n',
                'Source: truenas-files\n\nPackage: truenas-files\nRules-Requires-Root: binary-targets\n',
            ):
                with self.subTest(text=text):
                    control.write_text(text)
                    with self.assertRaises(SystemExit):
                        contract.verify_packaging_control(control)

    def test_valid_archive_ownership(self):
        contract.verify_home_members(homes() + [member('./home/genasis_admin/.zshrc', mode=0o644,
                                                        kind=tarfile.REGTYPE)])

    def test_root_owned_archive_home_is_rejected(self):
        for field in ('uid', 'gid'):
            entries = homes()
            setattr(entries[0], field, 0)
            with self.subTest(field=field), self.assertRaisesRegex(SystemExit, '950:950'):
                contract.verify_home_members(entries)

    def test_root_owned_home_child_is_rejected(self):
        with self.assertRaisesRegex(SystemExit, '950:950'):
            contract.verify_home_members(homes() + [member('./home/genasis_admin/.zshrc', uid=0)])

    def test_root_home_retains_root_ownership(self):
        entries = homes()
        entries[-1].uid = 950
        with self.assertRaisesRegex(SystemExit, '0:0'):
            contract.verify_home_members(entries)

    def test_missing_duplicate_symlink_or_open_home_is_rejected(self):
        symlink_entries = homes()
        symlink_entries[1].type = tarfile.SYMTYPE
        open_entries = homes()
        open_entries[1].mode = 0o755
        for entries, message in (
                (homes()[:1], 'missing'),
                (homes() + homes()[:1], 'one mode-0700 directory'),
                (symlink_entries, 'one mode-0700 directory'),
                (open_entries, 'one mode-0700 directory')):
            with self.subTest(entries=entries), self.assertRaisesRegex(SystemExit, message):
                contract.verify_home_members(entries)

    def test_rootfs_metadata_is_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / 'home/genasis_admin'
            home.mkdir(parents=True, mode=0o700)
            contract.verify_home(root, 'genasis_admin', ownership=False)
            metadata = home.stat()
            with patch.object(contract.Path, 'lstat', return_value=type('Metadata', (), {
                    'st_mode': metadata.st_mode, 'st_uid': 0, 'st_gid': 0})()):
                with self.assertRaisesRegex(SystemExit, '950:950'):
                    contract.verify_home(root, 'genasis_admin')
            home.chmod(0o755)
            with self.assertRaisesRegex(SystemExit, '0700'):
                contract.verify_home(root, 'genasis_admin', ownership=False)


if __name__ == '__main__':
    unittest.main()
