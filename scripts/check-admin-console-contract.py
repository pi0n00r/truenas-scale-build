#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Block an image whose installer, console, API, or first-login UI disagree."""
import argparse
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path


ADMIN_HOMES = ("genasis_admin", "truenas_admin")
HOME_OWNERS = {f"home/{username}": (950, 950) for username in ADMIN_HOMES} | {"root": (0, 0)}


def text(path):
    if not path.is_file():
        raise SystemExit(f"missing selected file: {path}")
    return path.read_text()


def require(path, *needles):
    data = text(path)
    for needle in needles:
        if needle not in data:
            raise SystemExit(f"missing {needle!r} in {path}")
    return data


def verify_installer(root):
    path = root / "usr/lib/python3/dist-packages/truenas_installer/installer_menu.py"
    data = require(path, '"Administrative user (genasis_admin)"',
                   'async def _authentication_genasis_admin')
    if '"Administrative user (truenas_admin)":' in data:
        raise SystemExit(f"old administrator choice remains in {path}")


def verify_home(root, username, ownership=True):
    relative = "root" if username == "root" else f"home/{username}"
    home = root / relative
    if not home.exists() or not stat.S_ISDIR(home.lstat().st_mode):
        raise SystemExit(f"missing real administrator home: {home}")
    metadata = home.lstat()
    if stat.S_IMODE(metadata.st_mode) != 0o700:
        raise SystemExit(f"administrator home must be mode 0700: {home}")
    expected_owner = HOME_OWNERS[relative]
    if ownership and (metadata.st_uid, metadata.st_gid) != expected_owner:
        raise SystemExit(f"administrator home must be owned by {expected_owner[0]}:{expected_owner[1]}: {home}")


def verify_home_members(members):
    found = set()
    for member in members:
        name = member.name.removeprefix("./").rstrip("/")
        for home, expected_owner in HOME_OWNERS.items():
            if name != home and (home == "root" or not name.startswith(home + "/")):
                continue
            if (member.uid, member.gid) != expected_owner:
                raise SystemExit(f"packaged administrator path must be owned by {expected_owner[0]}:{expected_owner[1]}: {name}")
            if name == home:
                if name in found or not member.isdir() or member.mode != 0o700:
                    raise SystemExit(f"packaged administrator home must be one mode-0700 directory: {name}")
                found.add(name)
    if found != set(HOME_OWNERS):
        raise SystemExit("package is missing an administrator home directory")


def verify_home_package(package):
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", str(package)], stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            verify_home_members(archive)
        if process.wait() != 0:
            raise SystemExit(f"failed to inspect package ownership: {package}")


def verify_packaging_control(path):
    source = text(path).split("\n\n", 1)[0]
    fields = [line for line in source.splitlines() if line.startswith("Rules-Requires-Root:")]
    if fields != ["Rules-Requires-Root: binary-targets"]:
        raise SystemExit(f"administrator ownership requires explicit binary-targets packaging: {path}")


def verify_payload(root, ownership=True):
    midcli = root / "usr/lib/python3/dist-packages/midcli/menu/items.py"
    data = require(midcli, '"Open geNASis CLI Shell"',
                   '"1) Administrative user"', 'os.path.isdir("/home/genasis_admin")')
    if '"Open TrueNAS CLI Shell"' in data or '"1) Administrative user (admin)"' in data:
        raise SystemExit(f"obsolete console item remains in {midcli}")

    api = root / "usr/lib/python3/dist-packages/middlewared/api/v25_04_2/user.py"
    require(api, "'genasis_admin'", "'truenas_admin'")
    for username in (*ADMIN_HOMES, "root"):
        verify_home(root, username, ownership)

    assets = root / "usr/share/truenas/webui"
    scripts = sorted(assets.glob("main-*.js"))
    if len(scripts) != 1:
        raise SystemExit(f"expected one compiled WebUI main script in {assets}: {scripts}")
    compiled = scripts[0].read_bytes()
    if b"genasis_admin" not in compiled or b"truenas_admin" in compiled:
        raise SystemExit(f"compiled first-login username disagrees in {scripts[0]}")


def verify_source(root):
    installer = root / "truenas_installer/truenas_installer/installer_menu.py"
    data = require(installer, '"Administrative user (genasis_admin)"',
                   'async def _authentication_genasis_admin')
    if '"Administrative user (truenas_admin)":' in data:
        raise SystemExit(f"obsolete installer menu choice: {installer}")
    midcli = root / "midcli/midcli/menu/items.py"
    require(midcli, '"Open geNASis CLI Shell"', '"1) Administrative user"',
            'os.path.isdir("/home/genasis_admin")')
    middleware = root / "truenas"
    verify_packaging_control(middleware / "src/freenas/debian/control")
    for rel in (
        "src/middlewared/middlewared/api/v25_04_2/user.py",
        "src/middlewared/middlewared/plugins/account.py",
        "src/middlewared/middlewared/plugins/config.py",
        "src/freenas/debian/rules",
    ):
        require(middleware / rel, "genasis_admin")
    require(root / "truenas_webui/src/app/pages/signin/set-admin-password-form/set-admin-password-form.component.ts",
            "const adminUsername = 'genasis_admin'")


def verify_packages(pkgdir):
    names = ("python3-midcli", "python3-truenas-installer", "middlewared", "truenas-files", "truenas-webui")
    with tempfile.TemporaryDirectory(prefix="genasis-admin-packages-") as directory:
        root = Path(directory)
        for name in names:
            packages = sorted(pkgdir.glob(f"{name}_*.deb"))
            if len(packages) != 1:
                raise SystemExit(f"expected one {name} package in {pkgdir}, found {len(packages)}")
            if name == "truenas-files":
                verify_home_package(packages[0])
            subprocess.run(["dpkg-deb", "-x", str(packages[0]), str(root)], check=True)
        verify_installer(root)
        verify_payload(root, ownership=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("source").add_argument("root", type=Path)
    sub.add_parser("packages").add_argument("pkgdir", type=Path)
    image = sub.add_parser("image")
    image.add_argument("payload", type=Path)
    image.add_argument("installer", type=Path)
    args = parser.parse_args()
    if args.mode == "source":
        verify_source(args.root)
    elif args.mode == "packages":
        verify_packages(args.pkgdir)
    else:
        verify_payload(args.payload)
        verify_installer(args.installer)
        installed_installer = args.payload / "usr/lib/python3/dist-packages/truenas_installer/installer_menu.py"
        if installed_installer.exists():
            verify_installer(args.payload)
    print(f"administrator/console contract verified: {args.mode}")


if __name__ == "__main__":
    main()
