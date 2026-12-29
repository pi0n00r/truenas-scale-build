"""Check the recipe and selected sources required for native Linux NFSv4 ACLs."""

import argparse
import re
import subprocess
import tempfile
import tomllib
from email.parser import Parser
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def openzfs_predeps(package):
    flavor = {'openzfs': 'production', 'openzfs-dbg': 'debug'}[package['name']]
    expected = [
        'cp -r contrib/debian debian',
        "sed -i 's/libtool,/libtool, "
        f"linux-image-truenas-{flavor}-amd64, linux-headers-truenas-{flavor}-amd64,/' debian/control",
        "sed -i 's/^Provides: openzfs$/Provides: openzfsutils, openzfs/' debian/control",
    ]
    require(package['predepscmd'] == expected,
            f'{package["name"]}: reviewed package metadata preparation required')
    return expected


def check_openzfs_package_controls(control, recipe):
    preparations = [(package, openzfs_predeps(package)) for package in (recipe, *recipe['subpackages'])]
    for package, commands in preparations:
        with tempfile.TemporaryDirectory(prefix='openzfs-control-') as temporary:
            root = Path(temporary)
            source = root / 'contrib/debian/control'
            source.parent.mkdir(parents=True)
            source.write_text(control)
            for command in commands:
                subprocess.run(['sh', '-eu', '-c', command], cwd=root, check=True, capture_output=True)
            effective = (root / 'debian/control').read_text()
        paragraphs = re.split(r'\n[ \t]*\n', effective)
        binaries = {}
        for paragraph in paragraphs:
            name = re.search(r'^Package: ([^\n]+)$', paragraph, re.M)
            if name:
                require(name[1] not in binaries, f'{package["name"]}: duplicate binary package {name[1]}')
                binaries[name[1]] = paragraph
        for name in ('openzfs-libzfs7', 'openzfs-libzpool7', 'openzfs-libzfs-dev', 'openzfs-zfsutils'):
            require(name in binaries, f'{package["name"]}: effective control lacks {name}')
        utilities = re.sub(r'\n[ \t]+', ' ', binaries['openzfs-zfsutils'])
        provides = re.search(r'^Provides: (.+)$', utilities, re.M)
        names = set() if not provides else {value.strip() for value in provides[1].split(',')}
        require({'openzfs', 'openzfsutils'} <= names,
                f'{package["name"]}: utilities must provide openzfs and openzfsutils for installer and modules')


def check_recipe(manifest, lock):
    sources = {source['name']: source for source in manifest['sources']}
    for name, repo in (
        ('openzfs', 'https://github.com/truenas/zfs'),
        ('truenas_pylibzfs', 'https://github.com/pi0n00r/truenas_pylibzfs'),
        ('kernel', 'https://github.com/truenas/linux'),
        ('nfs4xdr_acl_tools', 'https://github.com/truenas/nfs4xdr-acl-tools'),
    ):
        source = sources[name]
        require(source['repo'] == lock[name]['repo'] == repo, f'{name}: native ACL repository required')
        require(
            source['branch'] == lock[name]['branch'] == lock[name]['commit']
            and re.fullmatch(r'[0-9a-f]{40}', source['branch']),
            f'{name}: manifest and source lock must select the same exact commit',
        )

    binding = lock['truenas_pylibzfs']
    require(
        binding.get('baseline_commit') == 'c078ae2f212a801fc26cda3fb26047c991a6c668'
        and binding.get('modified_paths') == [
            'src/truenas_pylibzfs_enums.h', 'tests/test_zpool_property_enum.py',
        ],
        'Python binding must retain the bounded pool-property backport',
    )

    kernel = sources['kernel']
    for package in (kernel, *kernel['subpackages']):
        commands = package['predepscmd']
        check = 'grep -qx CONFIG_TRUENAS=y .config'
        require(check in commands, f'{package["name"]}: final CONFIG_TRUENAS check required')
        require(
            commands.index('make syncconfig') < commands.index(check) < commands.index('make archprepare'),
            f'{package["name"]}: check CONFIG_TRUENAS after configuration resolution',
        )

    version = lock['openzfs']['debian_version']
    prepared = lock['openzfs']['prepared_changelog_version']
    require(version == f'{lock["openzfs"]["version"]}-1genasis2', 'openzfs: distinct Debian revision required')
    require(prepared == f'{lock["openzfs"]["version"]}-1genasis1', 'openzfs: prepared changelog revision required')
    stamp = f"sed -i '1s/(@VERSION@-1)/({prepared})/' contrib/debian/changelog.in"
    openzfs = sources['openzfs']
    for package in (openzfs, *openzfs['subpackages']):
        openzfs_predeps(package)
        commands = package['prebuildcmd']
        require(stamp in commands, f'{package["name"]}: deterministic Debian revision required')
        require(
            commands.index(stamp) < commands.index('sh autogen.sh') < commands.index('./configure')
            < commands.index('cp contrib/debian/changelog debian/changelog'),
            f'{package["name"]}: stamp the changelog before generating package metadata',
        )
        require(package['generate_version'] is False, f'{package["name"]}: preserve the Debian revision')
        require(package.get('debian_version') == version,
                f'{package["name"]}: explicit final Debian revision must match the source lock')

    packages = {package['name'] for package in manifest['base-packages']}
    require('nfs4xdr-acl-tools' in packages, 'native ACL tools must be installed')


def check_binding_pool_properties(binding_header, zfs_header):
    binding_header = re.sub(r'/\*.*?\*/|//[^\n]*', '', binding_header, flags=re.S)
    zfs_header = re.sub(r'/\*.*?\*/|//[^\n]*', '', zfs_header, flags=re.S)
    enumeration = re.search(r'typedef\s+enum\s*\{([^}]+)\}\s*zpool_prop_t\s*;', zfs_header, re.S)
    require(enumeration is not None, 'OpenZFS pool property enum is missing')
    properties = []
    value = -1
    for declaration in enumeration[1].split(','):
        if not declaration.strip():
            continue
        member = re.fullmatch(
            r'\s*(ZPOOL_PROP_[A-Z0-9_]+|ZPOOL_NUM_PROPS)(?:\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|[0-9]+)))?\s*',
            declaration,
        )
        require(member is not None, 'OpenZFS pool property declaration is unsupported')
        value = int(member[2], 0) if member[2] is not None else value + 1
        properties.append((member[1], value))
    require(
        properties and properties[0] == ('ZPOOL_PROP_INVAL', -1)
        and properties[-1] == ('ZPOOL_NUM_PROPS', len(properties) - 2)
        and [value for symbol, value in properties] == list(range(-1, len(properties) - 1)),
        'OpenZFS pool property values must form the complete ordered enum',
    )
    properties = properties[:-1]
    symbols = [symbol for symbol, value in properties]
    require(len(set(symbols)) == len(symbols), 'OpenZFS pool property symbols must be unique')
    table = re.search(r'zpool_prop_table\[\]\s*=\s*\{(.*?)\n\};', binding_header, re.S)
    require(table is not None, 'Python binding pool property table is missing')
    entry_pattern = r'\{\s*(ZPOOL_PROP_[A-Z0-9_]+)\s*,\s*"([A-Z0-9_]+)"\s*\}'
    entries = re.findall(entry_pattern, table[1])
    require(not re.sub(entry_pattern, '', table[1]).strip(' \t\r\n,'),
            'Python binding pool property table has an unsupported entry')
    require([symbol for symbol, name in entries] == symbols,
            'Python binding pool property symbols must match the complete ordered OpenZFS enum')
    expected_names = []
    for symbol in symbols:
        name = symbol.removeprefix('ZPOOL_PROP_')
        allocation = re.fullmatch(
            r'(NORMAL|SPECIAL|DEDUP|LOG|ELOG|SELOG)_'
            r'(SIZE|CAPACITY|FREE|ALLOCATED|AVAILABLE|USABLE|USED|EXPANDSZ|FRAGMENTATION)',
            name,
        )
        if allocation:
            allocation_class = 'SPECIAL_ELOG' if allocation[1] == 'SELOG' else allocation[1]
            property_name = 'EXPANDSIZE' if allocation[2] == 'EXPANDSZ' else allocation[2]
            name = f'CLASS_{allocation_class}_{property_name}'
        expected_names.append(name)
    require(
        [name for symbol, name in entries] == expected_names
        and len(set(expected_names)) == len(expected_names),
        'Python binding pool property public names differ from the upstream API',
    )
    terminal = re.search(
        r'_Static_assert\s*\(\s*ZPOOL_NUM_PROPS\s*-\s*1\s*==\s*(ZPOOL_PROP_[A-Z0-9_]+)\s*\)\s*;',
        binding_header,
    )
    require(terminal is not None and terminal[1] == symbols[-1],
            'Python binding pool property completeness assertion is missing or stale')


def check_sources(source_root, version):
    def read(package, path):
        return (source_root / package / path).read_text()

    meta = read('openzfs', 'META')
    require(re.search(rf'^Version:\s+{re.escape(version)}$', meta, re.M), 'OpenZFS version differs from lock')
    vfsops = read('openzfs', 'module/os/linux/zfs/zfs_vfsops.c')
    acl_case = re.search(r'case ZFS_ACLTYPE_NFSV4:(.*?)break;', vfsops, re.S)
    require(
        acl_case and 'zfsvfs->z_acl_type = ZFS_ACLTYPE_NFSV4;' in acl_case[1]
        and 'ZFS_ACLTYPE_OFF' not in acl_case[1] and 'SB_NFSV4ACL' in acl_case[1],
        'OpenZFS must activate native NFSv4 ACLs instead of mapping them to OFF',
    )
    xattr = read('openzfs', 'module/os/linux/zfs/zpl_xattr.c')
    require(
        re.search(r'#define\s+NFS41ACL_XATTR\s+"system\.nfs4_acl_xdr"', xattr)
        and '&zpl_xattr_nfs41acl_handler,' in xattr,
        'OpenZFS native NFSv4 xattr handler is missing',
    )
    inode = read('openzfs', 'module/os/linux/zfs/zpl_inode.c')
    require(len(re.findall(r'\.permission\s*=\s*zpl_permission', inode)) >= 3,
            'OpenZFS inode permission hooks are missing')
    properties = read('openzfs', 'module/zcommon/zfs_prop.c')
    require(re.search(r'zprop_register_index\(ZFS_PROP_ACLTYPE,\s*"acltype",\s*ZFS_ACLTYPE_NFSV4', properties),
            'Preserve the reviewed downstream ACL default')
    require(re.search(r'^CONFIG_TRUENAS=y$', read('kernel', 'scripts/package/truenas/truenas.config'), re.M),
            'Kernel source must enable CONFIG_TRUENAS')
    config = read('kernel', 'scripts/package/truenas/debian_amd64.config')
    for option in ('CONFIG_FS_POSIX_ACL', 'CONFIG_NFSD_V4'):
        require(re.search(rf'^{option}=y$', config, re.M), f'Kernel source must enable {option}')
    header = read('kernel', 'include/linux/fs.h')
    for symbol in ('SB_NFSV4ACL', 'SB_LARGEXATTR', 'MAY_WRITE_ACL', 'MAY_WRITE_OWNER', 'MAY_DELETE_CHILD'):
        require(re.search(rf'^#define\s+{symbol}\s', header, re.M), f'Kernel native ACL hook missing: {symbol}')
    nfsd = read('kernel', 'fs/nfsd/nfs4acl.c')
    require('IS_NFSV4ACL(inode)' in nfsd and 'get_nfs4_nfsv41xdr_acl(' in nfsd,
            'Kernel NFS server native ACL path is missing')
    tools = read('nfs4xdr_acl_tools', 'include/libacl_nfs4.h')
    require(re.search(r'#define\s+SYSTEM_XATTR\s+"system\.nfs4_acl_xdr"', tools),
            'ACL tools must use the native system.nfs4_acl_xdr interface')
    check_binding_pool_properties(
        read('truenas_pylibzfs', 'src/truenas_pylibzfs_enums.h'),
        read('openzfs', 'include/sys/fs/zfs.h'),
    )


def check_package_records(records, lock):
    version = lock['openzfs']['debian_version']
    kernel = lock['kernel']['version']
    userspace = {
        'openzfs-libnvpair3', 'openzfs-libpam-zfs', 'openzfs-libuutil3', 'openzfs-libzfs-dev',
        'openzfs-libzfs7', 'openzfs-libzfsbootenv1', 'openzfs-libzpool7', 'openzfs-python3-pyzfs',
        'openzfs-pyzfs-doc', 'openzfs-zfs-initramfs', 'openzfs-zfs-test', 'openzfs-zfs-zed', 'openzfs-zfsutils',
    }
    debug_symbols = {
        'openzfs-libnvpair3', 'openzfs-libpam-zfs', 'openzfs-libuutil3', 'openzfs-libzfs7',
        'openzfs-libzfsbootenv1', 'openzfs-libzpool7', 'openzfs-zfs-test', 'openzfs-zfs-zed', 'openzfs-zfsutils',
    }
    modules = {f'openzfs-zfs-modules-{kernel}-{flavor}+truenas' for flavor in ('production', 'debug')}
    expected = userspace | {f'{name}-dbgsym' for name in debug_symbols} | modules
    selected = {}
    for record in records:
        name = record['Package']
        if not (name.startswith('openzfs-') or record.get('Source', '').split(' ')[0] == 'openzfs-linux'):
            continue
        require(name not in selected, f'duplicate OpenZFS archive: {name}')
        selected[name] = record
        require(record.get('Version') == version, f'{name}: archive version differs from lock')
        require(record.get('Source') == 'openzfs-linux', f'{name}: unexpected source package')
        architecture = 'all' if name in {'openzfs-pyzfs-doc', 'openzfs-zfs-initramfs'} else 'amd64'
        require(record.get('Architecture') == architecture, f'{name}: unexpected architecture')
        for dependency, relation, dependency_version in re.findall(
            r'\b(openzfs-[a-z0-9.+-]+)\s*\(([<>=]+)\s*([^\s)]+)\)', record.get('Depends', ''),
        ):
            if relation == '=':
                require(dependency_version == version, f'{name}: stale exact dependency on {dependency}')
    require(set(selected) == expected,
            f'OpenZFS archive inventory mismatch: missing={sorted(expected - set(selected))}; '
            f'unexpected={sorted(set(selected) - expected)}')
    upstream_version = lock['openzfs']['version']
    module_dependency = 'openzfs-zfs-modules | openzfs-zfs-dkms'
    internal_dependencies = {
        'openzfs-libpam-zfs': [f'openzfs-libnvpair3 (>= {upstream_version})',
                             f'openzfs-libzfs7 (>= {upstream_version})'],
        'openzfs-libzfs-dev': [f'{name} (= {version})' for name in (
            'openzfs-libnvpair3', 'openzfs-libuutil3', 'openzfs-libzfs7',
            'openzfs-libzfsbootenv1', 'openzfs-libzpool7',
        )],
        'openzfs-libzfs7': [f'openzfs-libnvpair3 (>= {upstream_version})',
                          f'openzfs-libuutil3 (>= {upstream_version})'],
        'openzfs-libzfsbootenv1': [f'openzfs-libnvpair3 (>= {upstream_version})',
                                 f'openzfs-libzfs7 (>= {upstream_version})'],
        'openzfs-libzpool7': [f'openzfs-libnvpair3 (>= {upstream_version})'],
        'openzfs-python3-pyzfs': [f'openzfs-zfsutils (= {version})'],
        'openzfs-zfs-initramfs': [module_dependency, f'openzfs-zfsutils (>= {version})'],
        'openzfs-zfs-test': [module_dependency, 'openzfs-python3-pyzfs', f'openzfs-zfsutils (>= {version})',
                            f'openzfs-libnvpair3 (>= {upstream_version})',
                            f'openzfs-libzfs7 (>= {upstream_version})',
                            f'openzfs-libzpool7 (>= {upstream_version})'],
        'openzfs-zfs-zed': [module_dependency, f'openzfs-zfsutils (>= {version})',
                           f'openzfs-libnvpair3 (>= {upstream_version})',
                           f'openzfs-libuutil3 (>= {upstream_version})',
                           f'openzfs-libzfs7 (>= {upstream_version})'],
        'openzfs-zfsutils': [module_dependency, *[f'{name} (= {version})' for name in (
            'openzfs-libnvpair3', 'openzfs-libuutil3', 'openzfs-libzfs7', 'openzfs-libzpool7',
        )]],
        **{f'{name}-dbgsym': [f'{name} (= {version})'] for name in debug_symbols},
    }
    for name, record in selected.items():
        dependencies = [' '.join(group.split()) for group in record.get('Depends', '').split(',')
                        if re.search(r'\bopenzfs-', group)]
        require(sorted(dependencies) == sorted(internal_dependencies.get(name, [])),
                f'{name}: internal dependency contract differs')
    utilities = {name.strip() for name in selected['openzfs-zfsutils'].get('Provides', '').split(',')}
    require(utilities == {'openzfs', 'openzfsutils'}, 'utilities archive aliases differ')
    for flavor, alias in (('production', 'openzfs-zfs-modules'), ('debug', 'openzfs-zfs-modules-dbg')):
        name = f'openzfs-zfs-modules-{kernel}-{flavor}+truenas'
        record = selected[name]
        require(record.get('Provides') == alias, f'{name}: module alias differs')
        require(record.get('Depends') == f'linux-image-{kernel}-{flavor}+truenas | linux-image-amd64',
                f'{name}: kernel ABI dependency differs')
        require(record.get('Recommends') == 'openzfsutils', f'{name}: utilities recommendation differs')


def check_built_packages(package_dir, lock):
    records = []
    for archive in sorted((*package_dir.glob('*.deb'), *package_dir.glob('*.udeb'))):
        control = subprocess.check_output(['dpkg-deb', '--field', str(archive)], text=True, timeout=30)
        record = Parser().parsestr(control)
        require(all(len(record.get_all(field, [])) <= 1 for field in record.keys()),
                f'{archive.name}: duplicate archive control field')
        require(record.get('Package') is not None, f'{archive.name}: missing package identity')
        records.append(record)
    check_package_records(records, lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe-only', action='store_true')
    parser.add_argument('--source-root', type=Path, default=ROOT / 'sources')
    parser.add_argument('--package-dir', type=Path)
    args = parser.parse_args()
    manifest = yaml.safe_load((ROOT / 'conf/build.manifest').read_text())
    lock = tomllib.loads((ROOT / 'conf/fork-source-lock.toml').read_text())
    try:
        check_recipe(manifest, lock)
        if not args.recipe_only:
            check_sources(args.source_root, lock['openzfs']['version'])
            openzfs = next(source for source in manifest['sources'] if source['name'] == 'openzfs')
            check_openzfs_package_controls(
                (args.source_root / 'openzfs/contrib/debian/control').read_text(), openzfs,
            )
        if args.package_dir is not None:
            check_built_packages(args.package_dir, lock)
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f'Native ACL contract failed: {error}') from error
    print('Native ACL package contract passed' if args.package_dir is not None else
          'Native ACL recipe contract passed' if args.recipe_only else 'Native ACL source contract passed')


if __name__ == '__main__':
    main()
