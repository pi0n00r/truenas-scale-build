# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

"""Exercise the actual rsync-to-squashfs extension packaging path."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from scale_build.extensions import Extension


def test_extension_contains_changed_usr_files():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        baseline = root / "baseline"
        installed = root / "installed"
        for directory in (baseline, installed):
            (directory / "usr/lib").mkdir(parents=True)
            (directory / "usr/lib/unchanged.so").write_bytes(b"same")

        (baseline / "usr/lib/driver.so").write_bytes(b"old!")
        (installed / "usr/lib/driver.so").write_bytes(b"new!")
        (installed / "usr/lib/driver-link.so").symlink_to("driver.so")

        output = root / "nvidia.raw"
        Extension("", str(baseline), str(installed)).build_extension("nvidia", str(output))
        listing = subprocess.check_output(["unsquashfs", "-ll", str(output)], text=True)

        assert "usr/lib/driver.so" in listing
        assert "usr/lib/driver-link.so" in listing
        assert "usr/lib/unchanged.so" not in listing
