"""Check the recipe and selected sources required for native Linux NFSv4 ACLs."""

import argparse
import re
import subprocess
import tempfile
import tomllib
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
    require(version == f'{lock["openzfs"]["version"]}-1genasis1', 'openzfs: distinct Debian revision required')
    stamp = f"sed -i '1s/(@VERSION@-1)/({version})/' contrib/debian/changelog.in"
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

    packages = {package['name'] for package in manifest['base-packages']}
    require('nfs4xdr-acl-tools' in packages, 'native ACL tools must be installed')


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe-only', action='store_true')
    parser.add_argument('--source-root', type=Path, default=ROOT / 'sources')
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
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Native ACL contract failed: {error}') from error
    print('Native ACL recipe contract passed' if args.recipe_only else 'Native ACL source contract passed')


if __name__ == '__main__':
    main()
