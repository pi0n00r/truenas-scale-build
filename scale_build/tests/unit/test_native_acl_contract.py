import importlib.util
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('native_acl_contract', ROOT / 'scripts/check-native-acl-contract.py')
contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contract)


class NativeACLContractTest(unittest.TestCase):
    def setUp(self):
        self.manifest = yaml.safe_load((ROOT / 'conf/build.manifest').read_text())
        self.lock = tomllib.loads((ROOT / 'conf/fork-source-lock.toml').read_text())
        self.sources = {source['name']: source for source in self.manifest['sources']}

    def test_selected_recipe_passes(self):
        contract.check_recipe(self.manifest, self.lock)

    def test_vanilla_source_is_rejected_even_with_matching_lock(self):
        self.sources['openzfs']['repo'] = 'https://github.com/openzfs/zfs'
        self.lock['openzfs']['repo'] = self.sources['openzfs']['repo']
        with self.assertRaisesRegex(ValueError, 'native ACL repository'):
            contract.check_recipe(self.manifest, self.lock)

    def test_unlocked_revision_is_rejected(self):
        self.sources['openzfs']['branch'] = 'truenas/zfs-2.4-release'
        with self.assertRaisesRegex(ValueError, 'same exact commit'):
            contract.check_recipe(self.manifest, self.lock)

    def test_reused_package_revision_is_rejected(self):
        self.lock['openzfs']['debian_version'] = '2.4.5-1'
        with self.assertRaisesRegex(ValueError, 'distinct Debian revision'):
            contract.check_recipe(self.manifest, self.lock)

    def test_missing_native_acl_tools_are_rejected(self):
        self.manifest['base-packages'] = [
            package for package in self.manifest['base-packages'] if package['name'] != 'nfs4xdr-acl-tools'
        ]
        with self.assertRaisesRegex(ValueError, 'native ACL tools must be installed'):
            contract.check_recipe(self.manifest, self.lock)

    def test_effective_openzfs_package_controls(self):
        control = (
            'Source: openzfs-linux\nBuild-Depends: libtool,\n\n'
            'Package: openzfs-libzfs7\n\n'
            'Package: openzfs-libzpool7\n\n'
            'Package: openzfs-libzfs-dev\n\n'
            'Package: openzfs-zfsutils\nProvides: openzfs\n'
        )
        recipe = self.sources['openzfs']
        contract.check_openzfs_package_controls(control, recipe)
        for provides in ('openzfsutils, openzfs', 'openzfs,\n openzfsutils'):
            with self.subTest(provides=provides):
                contract.check_openzfs_package_controls(control.replace('Provides: openzfs', f'Provides: {provides}'),
                                                       recipe)
        for provides in ('openzfsutils', 'openzfs-other', 'openzfsutils, openzfs-other'):
            with self.subTest(missing_alias=provides):
                with self.assertRaisesRegex(ValueError, 'utilities must provide'):
                    contract.check_openzfs_package_controls(
                        control.replace('Provides: openzfs', f'Provides: {provides}'), recipe,
                    )
        misplaced = control.replace('Provides: openzfs', '') + '\nPackage: unrelated\nProvides: openzfsutils, openzfs\n'
        with self.assertRaisesRegex(ValueError, 'utilities must provide'):
            contract.check_openzfs_package_controls(misplaced, recipe)
        for name in ('openzfs-libzfs7', 'openzfs-libzpool7', 'openzfs-libzfs-dev', 'openzfs-zfsutils'):
            with self.subTest(missing_package=name):
                with self.assertRaisesRegex(ValueError, f'effective control lacks {name}'):
                    contract.check_openzfs_package_controls(control.replace(f'Package: {name}', 'Package: unrelated'),
                                                           recipe)
        with self.assertRaisesRegex(ValueError, 'duplicate binary package'):
            contract.check_openzfs_package_controls(control + '\nPackage: openzfs-zfsutils\n', recipe)

    def test_each_openzfs_package_requires_reviewed_metadata_preparation(self):
        openzfs = self.sources['openzfs']
        for package in (openzfs, *openzfs['subpackages']):
            with self.subTest(package=package['name']):
                commands = package['predepscmd']
                compatibility = commands.pop()
                with self.assertRaisesRegex(ValueError, 'reviewed package metadata preparation'):
                    contract.check_recipe(self.manifest, self.lock)
                commands.append(compatibility)
                commands.append('false')
                with self.assertRaisesRegex(ValueError, 'reviewed package metadata preparation'):
                    contract.check_openzfs_package_controls('', openzfs)
                commands.pop()

    def test_each_kernel_configuration_must_be_checked(self):
        kernel = self.sources['kernel']
        for package in (kernel, *kernel['subpackages']):
            with self.subTest(package=package['name']):
                commands = package['predepscmd']
                position = commands.index('grep -qx CONFIG_TRUENAS=y .config')
                check = commands.pop(position)
                with self.assertRaisesRegex(ValueError, 'final CONFIG_TRUENAS'):
                    contract.check_recipe(self.manifest, self.lock)
                commands.insert(position, check)

    def test_each_package_stamps_the_distinct_revision(self):
        openzfs = self.sources['openzfs']
        for package in (openzfs, *openzfs['subpackages']):
            with self.subTest(package=package['name']), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                changelog = root / 'contrib/debian/changelog.in'
                changelog.parent.mkdir(parents=True)
                changelog.write_text('openzfs-linux (@VERSION@-1) unstable; urgency=low\n')
                commands = package['prebuildcmd']
                stamp = next(command for command in commands if 'changelog.in' in command)
                subprocess.run(['sh', '-c', stamp], cwd=root, check=True)
                self.assertEqual(changelog.read_text(), 'openzfs-linux (2.4.5-1genasis1) unstable; urgency=low\n')
                position = commands.index(stamp)
                commands.pop(position)
                with self.assertRaisesRegex(ValueError, 'deterministic Debian revision'):
                    contract.check_recipe(self.manifest, self.lock)
                commands.insert(position, stamp)

    def test_selected_sources_require_native_acl_behavior(self):
        files = {
            'openzfs/META': 'Version:       2.4.5\n',
            'openzfs/module/os/linux/zfs/zfs_vfsops.c': (
                'case ZFS_ACLTYPE_NFSV4:\n'
                'zfsvfs->z_acl_type = ZFS_ACLTYPE_NFSV4;\n'
                'zfsvfs->z_sb->s_flags |= SB_NFSV4ACL;\nbreak;\n'
            ),
            'openzfs/module/os/linux/zfs/zpl_xattr.c': (
                '#define NFS41ACL_XATTR "system.nfs4_acl_xdr"\n&zpl_xattr_nfs41acl_handler,\n'
            ),
            'openzfs/module/os/linux/zfs/zpl_inode.c': '.permission = zpl_permission,\n' * 3,
            'openzfs/module/zcommon/zfs_prop.c': (
                'zprop_register_index(ZFS_PROP_ACLTYPE, "acltype", ZFS_ACLTYPE_NFSV4,\n'
            ),
            'kernel/scripts/package/truenas/truenas.config': 'CONFIG_TRUENAS=y\n',
            'kernel/scripts/package/truenas/debian_amd64.config': 'CONFIG_FS_POSIX_ACL=y\nCONFIG_NFSD_V4=y\n',
            'kernel/include/linux/fs.h': '\n'.join(
                f'#define {symbol} 1' for symbol in (
                    'SB_NFSV4ACL', 'SB_LARGEXATTR', 'MAY_WRITE_ACL', 'MAY_WRITE_OWNER', 'MAY_DELETE_CHILD'
                )
            ),
            'kernel/fs/nfsd/nfs4acl.c': 'if (IS_NFSV4ACL(inode)) get_nfs4_nfsv41xdr_acl();\n',
            'nfs4xdr_acl_tools/include/libacl_nfs4.h': '#define SYSTEM_XATTR "system.nfs4_acl_xdr"\n',
        }
        regressions = (
            ('openzfs/module/os/linux/zfs/zfs_vfsops.c',
             'case ZFS_ACLTYPE_NFSV4:\ncase ZFS_ACLTYPE_OFF:\n'
             'zfsvfs->z_acl_type = ZFS_ACLTYPE_OFF;\nbreak;\n', 'instead of mapping'),
            ('openzfs/module/os/linux/zfs/zpl_xattr.c', '', 'xattr handler'),
            ('openzfs/module/os/linux/zfs/zpl_inode.c', '', 'permission hooks'),
            ('openzfs/module/zcommon/zfs_prop.c',
             'zprop_register_index(ZFS_PROP_ACLTYPE, "acltype", ZFS_ACLTYPE_OFF,\n', 'ACL default'),
            ('kernel/scripts/package/truenas/truenas.config', 'CONFIG_TRUENAS=n\n', 'CONFIG_TRUENAS'),
            ('kernel/scripts/package/truenas/debian_amd64.config', '', 'CONFIG_FS_POSIX_ACL'),
            ('kernel/include/linux/fs.h', '', 'Kernel native ACL hook'),
            ('kernel/fs/nfsd/nfs4acl.c', '', 'NFS server native ACL path'),
            ('nfs4xdr_acl_tools/include/libacl_nfs4.h', '', 'system.nfs4_acl_xdr interface'),
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for filename, content in files.items():
                path = root / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
            contract.check_sources(root, '2.4.5')
            for filename, content, error in regressions:
                with self.subTest(regression=filename):
                    (root / filename).write_text(content)
                    with self.assertRaisesRegex(ValueError, error):
                        contract.check_sources(root, '2.4.5')
                    (root / filename).write_text(files[filename])


if __name__ == '__main__':
    unittest.main()
