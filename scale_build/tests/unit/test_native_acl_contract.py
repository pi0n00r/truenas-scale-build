import ast
import importlib.util
import copy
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

    def test_each_package_requires_the_explicit_final_revision(self):
        openzfs = self.sources['openzfs']
        for package in (openzfs, *openzfs['subpackages']):
            original = package.pop('debian_version')
            for version in (None, '2.4.5-1genasis1', '2.4.5-1genasis3'):
                with self.subTest(package=package['name'], version=version):
                    if version is not None:
                        package['debian_version'] = version
                    with self.assertRaisesRegex(ValueError, 'explicit final Debian revision'):
                        contract.check_recipe(self.manifest, self.lock)
            package['debian_version'] = original

    def test_binding_fork_scope_and_source_verification_are_required(self):
        binding = self.lock['truenas_pylibzfs']
        for key, value in (
            ('baseline_commit', '0' * 40),
            ('modified_paths', ['src/truenas_pylibzfs_enums.h']),
            ('modified_paths', binding['modified_paths'] + ['unrelated.c']),
        ):
            with self.subTest(key=key, value=value):
                candidate = copy.deepcopy(self.lock)
                candidate['truenas_pylibzfs'][key] = value
                with self.assertRaisesRegex(ValueError, 'bounded pool-property backport'):
                    contract.check_recipe(self.manifest, candidate)
        revision_source = ast.parse((ROOT / 'scripts/check-source-revisions.py').read_text())
        upstream = next(
            ast.literal_eval(node.value) for node in revision_source.body
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'FORK_UPSTREAM' for target in node.targets
            )
        )
        self.assertEqual(upstream['truenas_pylibzfs'], 'https://github.com/truenas/truenas_pylibzfs')
        payload_source = ast.parse((ROOT / 'scripts/verify-fork-payload.py').read_text())
        self.assertTrue(any(
            isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name) and node.value.func.id == 'check_commit'
            and node.value.args and isinstance(node.value.args[0], ast.Constant)
            and node.value.args[0].value == 'truenas_pylibzfs'
            for node in payload_source.body
        ))

    def pool_property_sources(self):
        properties = (
            ('INVAL', 'INVAL'), ('NAME', 'NAME'), ('DEDUPUSED', 'DEDUPUSED'),
            ('DEDUPSAVED', 'DEDUPSAVED'), ('NORMAL_SIZE', 'CLASS_NORMAL_SIZE'),
            ('NORMAL_EXPANDSZ', 'CLASS_NORMAL_EXPANDSIZE'), ('SELOG_SIZE', 'CLASS_SPECIAL_ELOG_SIZE'),
            ('SELOG_FRAGMENTATION', 'CLASS_SPECIAL_ELOG_FRAGMENTATION'),
        )
        zfs_header = 'typedef enum {\n' + ''.join(
            f'    ZPOOL_PROP_{symbol}' + (' = -1' if symbol == 'INVAL' else '') + ',\n'
            for symbol, name in properties
        ) + '    ZPOOL_NUM_PROPS\n} zpool_prop_t;\n'
        binding_header = 'zpool_prop_table[] = {\n' + ''.join(
            f'    {{ ZPOOL_PROP_{symbol}, "{name}" }},\n' for symbol, name in properties
        ) + '};\n_Static_assert(ZPOOL_NUM_PROPS -1 == ZPOOL_PROP_SELOG_FRAGMENTATION);\n'
        return binding_header, zfs_header

    def test_binding_pool_property_sequence_and_public_names(self):
        contract.check_binding_pool_properties(*self.pool_property_sources())

    def test_binding_pool_property_regressions_are_rejected(self):
        binding, header = self.pool_property_sources()
        changes = (
            ('    { ZPOOL_PROP_DEDUPUSED, "DEDUPUSED" },\n', '', 'complete ordered'),
            ('ZPOOL_PROP_NORMAL_SIZE, "CLASS_NORMAL_SIZE"',
             'ZPOOL_PROP_SELOG_SIZE, "CLASS_NORMAL_SIZE"', 'complete ordered'),
            ('"CLASS_SPECIAL_ELOG_SIZE"', '"CLASS_SELOG_SIZE"', 'public names'),
            ('"CLASS_NORMAL_EXPANDSIZE"', '"CLASS_NORMAL_EXPANDSZ"', 'public names'),
            ('_Static_assert(ZPOOL_NUM_PROPS -1 == ZPOOL_PROP_SELOG_FRAGMENTATION);',
             '_Static_assert(1);', 'completeness assertion'),
            ('== ZPOOL_PROP_SELOG_FRAGMENTATION', '== ZPOOL_PROP_SELOG_SIZE', 'completeness assertion'),
            ('zpool_prop_table[]', 'unrelated_table[]', 'table is missing'),
            ('zpool_prop_table[] = {', 'zpool_prop_table[] = { { 42, "UNEXPECTED" },',
             'unsupported entry'),
            ('_Static_assert(ZPOOL_NUM_PROPS -1 == ZPOOL_PROP_SELOG_FRAGMENTATION);',
             '/* _Static_assert(ZPOOL_NUM_PROPS -1 == ZPOOL_PROP_SELOG_FRAGMENTATION); */',
             'completeness assertion'),
            ('    { ZPOOL_PROP_DEDUPUSED, "DEDUPUSED" },\n    { ZPOOL_PROP_DEDUPSAVED, "DEDUPSAVED" },',
             '    { ZPOOL_PROP_DEDUPSAVED, "DEDUPSAVED" },\n    { ZPOOL_PROP_DEDUPUSED, "DEDUPUSED" },',
             'complete ordered'),
        )
        for before, after, error in changes:
            with self.subTest(regression=before):
                changed = binding.replace(before, after, 1)
                self.assertNotEqual(changed, binding)
                with self.assertRaisesRegex(ValueError, error):
                    contract.check_binding_pool_properties(changed, header)
        for before, after, error in (
            ('ZPOOL_NUM_PROPS', 'ZPOOL_PROP_FUTURE,\n    ZPOOL_NUM_PROPS', 'complete ordered'),
            ('ZPOOL_PROP_NAME,', 'ZPOOL_PROP_NAME = 99,', 'pool property values'),
            ('ZPOOL_PROP_NAME,', 'ZPOOL_PROP_NAME = unknown,', 'declaration is unsupported'),
            ('zpool_prop_t;', 'unrelated_type;', 'enum is missing'),
        ):
            with self.subTest(header_regression=before):
                changed = header.replace(before, after, 1)
                self.assertNotEqual(changed, header)
                with self.assertRaisesRegex(ValueError, error):
                    contract.check_binding_pool_properties(binding, changed)

    def package_records(self):
        version = self.lock['openzfs']['debian_version']
        names = (
            'openzfs-libnvpair3', 'openzfs-libpam-zfs', 'openzfs-libuutil3', 'openzfs-libzfs-dev',
            'openzfs-libzfs7', 'openzfs-libzfsbootenv1', 'openzfs-libzpool7', 'openzfs-python3-pyzfs',
            'openzfs-pyzfs-doc', 'openzfs-zfs-initramfs', 'openzfs-zfs-test', 'openzfs-zfs-zed', 'openzfs-zfsutils',
        )
        records = [{'Package': name, 'Version': version, 'Source': 'openzfs-linux',
                    'Architecture': 'all' if name in {'openzfs-pyzfs-doc', 'openzfs-zfs-initramfs'} else 'amd64'}
                   for name in names]
        records[-1]['Provides'] = 'openzfs, openzfsutils'
        dependencies = {
            'openzfs-libpam-zfs': 'openzfs-libnvpair3 (>= 2.4.5), openzfs-libzfs7 (>= 2.4.5)',
            'openzfs-libzfs-dev': ', '.join(f'{name} (= {version})' for name in (
                'openzfs-libnvpair3', 'openzfs-libuutil3', 'openzfs-libzfs7',
                'openzfs-libzfsbootenv1', 'openzfs-libzpool7',
            )),
            'openzfs-libzfs7': 'openzfs-libnvpair3 (>= 2.4.5), openzfs-libuutil3 (>= 2.4.5)',
            'openzfs-libzfsbootenv1': 'openzfs-libnvpair3 (>= 2.4.5), openzfs-libzfs7 (>= 2.4.5)',
            'openzfs-libzpool7': 'openzfs-libnvpair3 (>= 2.4.5)',
            'openzfs-python3-pyzfs': f'openzfs-zfsutils (= {version})',
            'openzfs-zfs-initramfs': f'openzfs-zfs-modules | openzfs-zfs-dkms, openzfs-zfsutils (>= {version})',
            'openzfs-zfs-test': (f'openzfs-zfs-modules | openzfs-zfs-dkms, openzfs-zfsutils (>= {version}), '
                               'openzfs-python3-pyzfs, openzfs-libnvpair3 (>= 2.4.5), '
                               'openzfs-libzfs7 (>= 2.4.5), openzfs-libzpool7 (>= 2.4.5)'),
            'openzfs-zfs-zed': (f'openzfs-zfs-modules | openzfs-zfs-dkms, openzfs-zfsutils (>= {version}), '
                              'openzfs-libnvpair3 (>= 2.4.5), openzfs-libuutil3 (>= 2.4.5), openzfs-libzfs7 (>= 2.4.5)'),
            'openzfs-zfsutils': ', '.join([f'{name} (= {version})' for name in (
                'openzfs-libnvpair3', 'openzfs-libuutil3', 'openzfs-libzfs7', 'openzfs-libzpool7',
            )] + ['openzfs-zfs-modules | openzfs-zfs-dkms']),
        }
        for record in records:
            record['Depends'] = dependencies.get(record['Package'], '')
        for name in ('openzfs-libnvpair3', 'openzfs-libpam-zfs', 'openzfs-libuutil3', 'openzfs-libzfs7',
                     'openzfs-libzfsbootenv1', 'openzfs-libzpool7', 'openzfs-zfs-test', 'openzfs-zfs-zed',
                     'openzfs-zfsutils'):
            records.append({'Package': name + '-dbgsym', 'Version': version, 'Source': 'openzfs-linux',
                            'Architecture': 'amd64', 'Depends': f'{name} (= {version})'})
        for flavor, alias in (('production', 'openzfs-zfs-modules'), ('debug', 'openzfs-zfs-modules-dbg')):
            kernel = f'{self.lock["kernel"]["version"]}-{flavor}+truenas'
            records.append({'Package': f'openzfs-zfs-modules-{kernel}', 'Version': version,
                            'Source': 'openzfs-linux', 'Architecture': 'amd64', 'Provides': alias,
                            'Depends': f'linux-image-{kernel} | linux-image-amd64', 'Recommends': 'openzfsutils'})
        return records

    def test_built_archive_contract_accepts_exact_inventory(self):
        contract.check_package_records(self.package_records(), self.lock)

    def test_built_archive_contract_rejects_identity_and_abi_drift(self):
        original = self.package_records()
        changes = (
            (0, 'Version', '2.4.5-1', 'archive version'),
            (0, 'Source', 'zfs-linux', 'source package'),
            (0, 'Architecture', 'arm64', 'architecture'),
            (0, 'Depends', 'openzfs-libzfs7 (= 2.4.5-1genasis1)', 'stale exact dependency'),
            (12, 'Provides', 'openzfs', 'utilities archive aliases'),
            (-1, 'Provides', 'openzfs-zfs-modules', 'module alias'),
            (-1, 'Depends', 'linux-image-amd64', 'kernel ABI'),
            (-1, 'Recommends', 'openzfs', 'utilities recommendation'),
            (13, 'Depends', '', 'internal dependency'),
            (12, 'Depends', 'python3', 'internal dependency'),
            (3, 'Depends', 'openzfs-libnvpair3 (>= 2.4.5-1genasis999)', 'internal dependency'),
        )
        for index, field, value, error in changes:
            with self.subTest(field=field, value=value):
                records = copy.deepcopy(original)
                records[index][field] = value
                with self.assertRaisesRegex(ValueError, error):
                    contract.check_package_records(records, self.lock)

    def test_built_archive_contract_rejects_missing_duplicate_and_unexpected(self):
        original = self.package_records()
        with self.assertRaisesRegex(ValueError, 'inventory mismatch'):
            contract.check_package_records(original[:-1], self.lock)
        with self.assertRaisesRegex(ValueError, 'duplicate OpenZFS'):
            contract.check_package_records(original + [original[0]], self.lock)
        extra = {**original[0], 'Package': 'openzfs-zfs-dkms'}
        with self.assertRaisesRegex(ValueError, 'inventory mismatch'):
            contract.check_package_records(original + [extra], self.lock)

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
        binding_header, zfs_header = self.pool_property_sources()
        files = {
            'truenas_pylibzfs/src/truenas_pylibzfs_enums.h': binding_header,
            'openzfs/include/sys/fs/zfs.h': zfs_header,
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
            ('truenas_pylibzfs/src/truenas_pylibzfs_enums.h', '', 'table is missing'),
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
