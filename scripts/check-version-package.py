#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Require the selected appliance package to match the release version."""
import subprocess
import sys
import tempfile
from pathlib import Path

expected = sys.argv[1]
pkgdir = Path(sys.argv[2])
packages = sorted(pkgdir.glob("truenas_*_all.deb"))
if len(packages) != 1:
    raise SystemExit(f"expected one truenas package, found {len(packages)}: {packages}")
with tempfile.TemporaryDirectory(prefix="genasis-version-package-") as tmp:
    subprocess.run(["dpkg-deb", "-x", str(packages[0]), tmp], check=True)
    version_file = Path(tmp) / "etc/version"
    if not version_file.is_file():
        raise SystemExit(f"missing /etc/version in {packages[0]}")
    actual = version_file.read_text().strip()
if actual != expected:
    raise SystemExit(f"package version mismatch: expected {expected}, got {actual}; rebuild truenas package")
print(f"selected truenas package version {actual} verified")
