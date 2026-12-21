#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Block an image whose installer, console, API, or first-login UI disagree."""
import argparse
import subprocess
import tempfile
from pathlib import Path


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


def verify_payload(root):
    midcli = root / "usr/lib/python3/dist-packages/midcli/menu/items.py"
    data = require(midcli, '"Open geNASis CLI Shell"',
                   '"1) Administrative user"', 'os.path.isdir("/home/genasis_admin")')
    if '"Open TrueNAS CLI Shell"' in data or '"1) Administrative user (admin)"' in data:
        raise SystemExit(f"obsolete console item remains in {midcli}")

    api = root / "usr/lib/python3/dist-packages/middlewared/api/v25_04_2/user.py"
    require(api, "'genasis_admin'", "'truenas_admin'")
    home = root / "home/genasis_admin"
    if not home.is_dir():
        raise SystemExit(f"missing administrator home: {home}")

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
            subprocess.run(["dpkg-deb", "-x", str(packages[0]), str(root)], check=True)
        verify_installer(root)
        verify_payload(root)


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
