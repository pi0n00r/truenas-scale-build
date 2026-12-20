# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

"""Check the pinned source and required configuration surfaces before package builds."""

import hashlib
import sqlite3
import subprocess
import tomllib
import runpy
from pathlib import Path
import yaml


ROOT = Path(__file__).resolve().parents[1]
LOCK = tomllib.loads((ROOT / 'conf/fork-source-lock.toml').read_text())
MANIFEST = (ROOT / 'conf/build.manifest').read_text()
SOURCES = MANIFEST.split('\nsources:\n', 1)[1]


def check_manifest(name: str) -> None:
    block = SOURCES.split(f'- name: {name}\n', 1)
    if len(block) != 2:
        raise SystemExit(f'{name}: missing build manifest source entry')
    entry = block[1].split('\n- name:', 1)[0]
    for key in ('repo', 'branch'):
        if f'  {key}: {LOCK[name][key]}\n' not in entry + '\n':
            raise SystemExit(f'{name}: {key} differs from source lock')


def check_commit(name: str) -> Path:
    check_manifest(name)
    source = ROOT / 'sources' / name
    if not source.is_dir():
        raise SystemExit(f'Missing {source}; run make checkout first')
    actual = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    expected = LOCK[name]['commit']
    if actual != expected:
        raise SystemExit(f'{name}: expected {expected}, found {actual}')
    origin = subprocess.check_output(['git', '-C', str(source), 'remote', 'get-url', 'origin'], text=True).strip()
    if origin.removesuffix('.git') != LOCK[name]['repo']:
        raise SystemExit(f'{name}: unexpected source origin {origin}')
    baseline = LOCK[name]['baseline_commit']
    ancestor = subprocess.run(
        ['git', '-C', str(source), 'merge-base', '--is-ancestor', baseline, actual],
        check=False,
    )
    if ancestor.returncode:
        raise SystemExit(f'{name}: locked baseline is not an ancestor')
    changed = set(subprocess.check_output(
        ['git', '-C', str(source), 'diff', '--name-only', baseline, actual],
        text=True,
    ).splitlines())
    if 'modified_paths' in LOCK[name]:
        expected_paths = set(LOCK[name]['modified_paths'])
        if changed != expected_paths:
            raise SystemExit(f'{name}: source changes differ from lock: {sorted(changed ^ expected_paths)}')
    else:
        digest = hashlib.sha256(('\n'.join(sorted(changed)) + '\n').encode()).hexdigest()
        if digest != LOCK[name]['changed_paths_sha256']:
            raise SystemExit(f'{name}: source change paths differ from lock')
    return source


def check_upstream_patch(name: str, commit: str) -> None:
    source = ROOT / 'sources' / name
    recipe = f'git show --format= {commit} | git apply'
    entry = SOURCES.split(f'- name: {name}\n', 1)[1].split('\n- name:', 1)[0]
    if recipe not in entry:
        raise SystemExit(f'{name}: missing pinned upstream patch {commit}')
    patch = subprocess.check_output(['git', '-C', str(source), 'show', '--format=', commit])
    result = subprocess.run(['git', '-C', str(source), 'apply', '--check', '-'], input=patch, check=False)
    if result.returncode:
        raise SystemExit(f'{name}: upstream patch {commit} does not apply')


middleware = check_commit('truenas')
country_code_source = (middleware / 'src/middlewared/middlewared/utils/country_codes.py').read_text()
middleware_control = (middleware / 'src/middlewared/debian/control').read_text()
if '/usr/share/iso-codes/json/iso_3166-1.json' in country_code_source and '\n         iso-codes,\n' not in middleware_control:
    raise SystemExit('ISO country data used by certificate authorities lacks its runtime package dependency')
webui = check_commit('truenas_webui')
installer = check_commit('truenas_installer')
check_commit('midcli')
check_commit('zettarepl')
check_commit('nfs4xdr_acl_tools')
spdk = check_commit('truenas_spdk')
if 'dh_installsystemd --no-enable --no-start' not in (spdk / 'debian/rules').read_text():
    raise SystemExit('SPDK package starts unconfigured NVMe-oF service by default')
pyos = check_commit('truenas_pyos')
pyos_links = (pyos / 'debian/python3-truenas-pyos.links').read_text()
if any(line.strip() and not line.lstrip().startswith('#') for line in pyos_links.splitlines()):
    raise SystemExit('truenas_pyos still claims standalone NFS tool paths')
spdk_exclusions = (spdk / 'debian/not-installed').read_text()
if 'usr/local/lib/python3.11/dist-packages/spdk' in spdk_exclusions:
    raise SystemExit('SPDK exclusions still hard-code Debian 12 Python')
if 'usr/local/lib/python*/dist-packages/spdk/sma' not in spdk_exclusions:
    raise SystemExit('SPDK source omits version-independent Python exclusions')
spdk_control = (spdk / 'debian/control').read_text()
if '\n libaio1,\n' in spdk_control or '\n libicu72,\n' in spdk_control:
    raise SystemExit('SPDK package still has Debian 12-only runtime dependencies')
if '\n ${shlibs:Depends}' not in spdk_control:
    raise SystemExit('SPDK package no longer uses generated shared-library dependencies')
if 'systemctl mask ipa-epn.service ipa-epn.timer' not in (middleware / 'debian/debian/postinst').read_text():
    raise SystemExit('IPA notification timer would start its masked service at boot')
for package in ('py_libzfs', 'py_cryptit', 'py_sg3', 'zectl', 'truenas_binaries', 'grub2', 'truenas_ipaclient'):
    check_commit(package)
check_commit('python_truenas_requirements')
check_upstream_patch('apps_validation', '8cabb62af2039079b2306940bf7d37c837e29b71')
check_upstream_patch('truenas_samba', 'c4500c3621d74222e5846b337e89ab8f63221656')
check_upstream_patch('truenas_samba', '5f36b9b3c0ac253f790cc8ee20aa867c102c55d5')
samba = check_commit('truenas_samba')
samba_control = (samba / 'debian/control').read_text()
samba_recipe = next(
    source for source in yaml.safe_load(MANIFEST)['sources']
    if source['name'] == 'truenas_samba'
)
for anchor, dependency in (
    ('               libtasn1-bin,\n', 'libtirpc-dev'),
    ('               python3,\n', 'rpcsvc-proto'),
):
    insertion = any(
        'grep -Eq' in command
        and 'sed -i' in command
        and anchor.strip() in command
        and f'{dependency},' in command
        for command in samba_recipe['predepscmd']
    )
    if samba_control.count(anchor) != 1 or dependency in samba_control or not insertion:
        raise SystemExit(f'Trixie preflight: Samba {dependency} build dependency recipe has drifted')
check_manifest('kernel')
check_manifest('openzfs')
openzfs_control = (ROOT / 'sources/openzfs/contrib/debian/control').read_text()
if 'Package: openzfs-libzfs7\n' not in openzfs_control or 'Package: openzfs-libzpool7\n' not in openzfs_control:
    raise SystemExit('Selected OpenZFS source does not provide the 2.4.5 userspace ABI')
if 'Package: openzfs-libzfs-dev\n' not in openzfs_control:
    raise SystemExit('Selected OpenZFS source lacks its matching development package')
zfs_recipe = next(source for source in yaml.safe_load(MANIFEST)['sources'] if source['name'] == 'openzfs')
if not any('Provides: openzfsutils, openzfs' in command for command in zfs_recipe['predepscmd']):
    raise SystemExit('OpenZFS utilities no longer provide the appliance package name')
for name, control in (
    ('truenas_samba', samba_control),
    ('truenas_pylibzfs', (ROOT / 'sources/truenas_pylibzfs/debian/control').read_text()),
    ('py_libzfs', (ROOT / 'sources/py_libzfs/debian/control').read_text()),
    ('zectl', (ROOT / 'sources/zectl/packaging/debian/control').read_text()),
):
    recipe = next(source for source in yaml.safe_load(MANIFEST)['sources'] if source['name'] == name)
    transforms = [command for command in recipe.get('predepscmd', []) if "openzfs-libzfs7" in command]
    if len(transforms) != 1:
        raise SystemExit(f'{name}: missing single OpenZFS 2.4.5 dependency transform')
    for before, after in (
        ('libnvpair3,', 'openzfs-libnvpair3,'),
        ('libuutil3,', 'openzfs-libuutil3,'),
        ('libzfs6,', 'openzfs-libzfs7,'),
        ('libzfs6-devel,', 'openzfs-libzfs-dev,'),
    ):
        if before not in control or f"s/{before}/{after}/" not in transforms[0]:
            raise SystemExit(f'{name}: OpenZFS dependency transform lacks {before}')
    if name == 'zectl' and "s/libzpool6,/openzfs-libzpool7,/" not in transforms[0]:
        raise SystemExit('zectl: missing libzpool7 dependency transform')

python_requirements = (ROOT / 'sources/python_truenas_requirements/debian/control').read_text()
if 'python3-urllib3 (<< 1.27)' in python_requirements:
    raise SystemExit('Trixie preflight: Python requirements still constrain urllib3 below Debian 13')
etc_renderer = (middleware / 'src/middlewared/middlewared/plugins/etc.py').read_text()
if '\nimport imp\n' in etc_renderer:
    raise SystemExit('Trixie preflight: middleware etc renderer still imports removed Python imp module')

kernel_source = ROOT / 'sources/kernel/Makefile'
kernel_makefile = kernel_source.read_text()
kernel_version = '.'.join(
    kernel_makefile.split(f'{field} = ', 1)[1].splitlines()[0]
    for field in ('VERSION', 'PATCHLEVEL', 'SUBLEVEL')
)
if kernel_version != LOCK['kernel']['version']:
    raise SystemExit(f'Locked kernel version differs from source: {kernel_version}')

openzfs_meta = (ROOT / 'sources/openzfs/META').read_text()
if f"Version:       {LOCK['openzfs']['version']}\n" not in openzfs_meta:
    raise SystemExit('Locked OpenZFS version differs from source META')

seed = middleware / 'src/middlewared/middlewared/alembic/initial.sql'
db = sqlite3.connect(':memory:')
db.executescript(seed.read_text())
if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
    raise SystemExit('Factory database failed SQLite integrity check')
if db.execute('SELECT version_num FROM alembic_version').fetchone()[0] != '9fbe2e3c32b6':
    raise SystemExit('Factory database is not at the supported migration head')
ssh = db.execute('SELECT ssh_options FROM services_ssh').fetchone()[0]
nfs = db.execute('''
    SELECT nfs_srv_allow_nonroot, nfs_srv_protocols, nfs_srv_mountd_port,
           nfs_srv_rpcstatd_port, nfs_srv_rpclockd_port, nfs_srv_mountd_log
    FROM services_nfs
''').fetchone()
if ssh != '' or nfs != (1, '["NFSV3", "NFSV4"]', 892, 662, 4045, 0):
    raise SystemExit(f'Unexpected factory SSH/NFS defaults: {ssh!r}, {nfs!r}')

nfs_model = (middleware / 'src/middlewared/middlewared/plugins/nfs.py').read_text()
for setting in (
    'nfs_srv_allow_nonroot = sa.Column(sa.Boolean(), default=True)',
    'nfs_srv_mountd_port = sa.Column(sa.SmallInteger(), nullable=True, default=892)',
    'nfs_srv_rpcstatd_port = sa.Column(sa.SmallInteger(), nullable=True, default=662)',
    'nfs_srv_rpclockd_port = sa.Column(sa.SmallInteger(), nullable=True, default=4045)',
    'nfs_srv_mountd_log = sa.Column(sa.Boolean(), default=False)',
):
    if setting not in nfs_model:
        raise SystemExit(f'Golden Gate NFS model default missing: {setting}')
if 'if await self.middleware.call("system.is_enterprise"):' in nfs_model.split('if data["expose_snapshots"]:', 1)[1]:
    raise SystemExit('NFS snapshot export still has an edition gate')
if 'export path is not the root directory of a dataset.' not in nfs_model:
    raise SystemExit('NFS snapshot export dataset-root validation missing')
general = (middleware / 'src/middlewared/middlewared/plugins/system_general/update.py').read_text()
if "if data['ds_auth'] and not await self.middleware.call('system.is_enterprise'):" in general:
    raise SystemExit('Directory service authentication still has an edition gate')

renderer = middleware / 'src/middlewared/middlewared/etc_files/local/ssh/sshd_config.mako'
if "strictmodes = strictmodes or 'yes'" not in renderer.read_text():
    raise SystemExit('Default-on SSH StrictModes renderer missing')

profile_file = installer / 'truenas_installer/profile.py'
profile_text = profile_file.read_text()
if 'services_nfs' in profile_text or 'nfs_srv_' in profile_text:
    raise SystemExit('Nextcloud installer profile unexpectedly modifies NFS')
installation_sql = runpy.run_path(str(profile_file))['installation_sql']
if installation_sql('', optimize_for_nextcloud=False):
    raise SystemExit('Default installer profile must make no SQL changes')
db.executescript(installation_sql('', optimize_for_nextcloud=True))
if db.execute('SELECT ssh_options FROM services_ssh').fetchone()[0] != 'StrictModes no':
    raise SystemExit('Opt-in Nextcloud profile did not set SSH StrictModes')
if db.execute('''
    SELECT nfs_srv_allow_nonroot, nfs_srv_protocols, nfs_srv_mountd_port,
           nfs_srv_rpcstatd_port, nfs_srv_rpclockd_port, nfs_srv_mountd_log
    FROM services_nfs
''').fetchone() != nfs:
    raise SystemExit('Nextcloud profile changed independent NFS defaults')
console = (installer / 'truenas_installer/installer_menu.py').read_text()
cli = (installer / 'truenas_installer/__main__.py').read_text()
rpc = (installer / 'truenas_installer/server/api/install.py').read_text()
if 'default_no=True' not in console or 'installation_sql(' not in console:
    raise SystemExit('Console Nextcloud opt-in is not connected')
if '"--nextcloud"' not in cli:
    raise SystemExit('Command-line Nextcloud opt-in is not connected')
if '"optimize_for_nextcloud"' not in rpc or 'installation_sql(' not in rpc:
    raise SystemExit('Remote installer Nextcloud opt-in is not connected')

ui = webui / 'src/app/pages'
required = [
    ui / 'credentials/certificates-dash/certificate-authority-list/certificate-authority-list.component.ts',
    ui / 'credentials/certificates-dash/certificate-authority-add/certificate-authority-add.component.ts',
    ui / 'system/advanced/self-encrypting-drive/self-encrypting-drive-form/self-encrypting-drive-form.component.ts',
    ui / 'services/components/service-ssh/service-ssh.component.html',
    ui / 'services/components/service-smb/service-smb.component.html',
    ui / 'sharing/nfs/nfs-form/nfs-form.component.html',
    ui / 'sharing/smb/smb-form/smb-form.component.html',
    ui / 'apps/components/catalog-settings/apps-settings.component.html',
    ui / 'vm/vm-list.component.html',
    ui / 'data-protection/cloudsync/cloudsync-list/cloudsync-list.component.html',
]
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing UI feature: {path.relative_to(webui)}')
dashboard = (ui / 'credentials/certificates-dash/certificates-dash.component.html').read_text()
if '<ix-certificate-authority-list' not in dashboard:
    raise SystemExit('Certificate Authority list is not wired into credentials UI')
ca_ui = ''.join(path.read_text() for path in (
    ui / 'credentials/certificates-dash/certificate-authority-list/certificate-authority-list.component.ts',
    ui / 'credentials/certificates-dash/certificate-authority-add/certificate-authority-add.component.ts',
    ui / 'credentials/certificates-dash/certificate-authority-edit/certificate-authority-edit.component.ts',
    ui / 'credentials/certificates-dash/sign-csr-dialog/sign-csr-dialog.component.ts',
))
for method in ('query', 'create', 'update', 'delete'):
    if f'certificateauthority.{method}' not in ca_ui:
        raise SystemExit(f'Certificate Authority {method} UI operation missing')
if 'certificateauthority.ca_sign_csr' not in ca_ui:
    raise SystemExit('Certificate Authority sign-CSR UI operation missing')
pool_upgrade_ui = (ui / 'storage/components/dashboard-pool/dashboard-pool.component.ts').read_text()
pool_upgrade_api = (middleware / 'src/middlewared/middlewared/plugins/pool_/pool_operations.py').read_text()
if "dialogService.confirm({" not in pool_upgrade_ui or "this.api.call('pool.upgrade'" not in pool_upgrade_ui:
    raise SystemExit('Confirmed pool feature upgrade option is missing from UI')
if "async def upgrade(self, oid):" not in pool_upgrade_api or "'zfs.pool.upgrade'" not in pool_upgrade_api:
    raise SystemExit('Pool feature upgrade API is missing')
advanced = (ui / 'system/advanced/advanced-settings.component.html').read_text()
if '<ix-self-encrypting-drive-card' not in advanced:
    raise SystemExit('SED card is not wired into advanced settings UI')
if 'showSedCard' in advanced:
    raise SystemExit('SED card remains hidden behind an edition gate')
disk_form = (ui / 'storage/modules/disks/components/disk-form/disk-form.component.html').read_text()
disk_card = (ui / 'storage/modules/devices/components/hardware-disk-encryption/hardware-disk-encryption.component.html').read_text()
if 'formControlName="passwd"' not in disk_form or 'showSedSection' in disk_form:
    raise SystemExit('Per-disk SED form remains hidden behind an edition gate')
if 'Manage SED Password' not in disk_card or 'hasSedSupport' in disk_card:
    raise SystemExit('Per-disk SED card remains hidden behind an edition gate')
ssh_ui = (ui / 'services/components/service-ssh/service-ssh.component.html').read_text()
if 'formControlName="options"' not in ssh_ui:
    raise SystemExit('SSH auxiliary parameter UI missing')
nfs_ui = ui / 'services/components/service-nfs/service-nfs.component.html'
html = nfs_ui.read_text()
for field in ('servers_auto', 'protocols', 'allow_nonroot', 'mountd_port',
              'rpcstatd_port', 'rpclockd_port', 'mountd_log', 'statd_lockd_log'):
    if f'formControlName="{field}"' not in html:
        raise SystemExit(f'NFS {field} control missing from UI')

print('Fork source and factory payload checks passed')
