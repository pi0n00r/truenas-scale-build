#!/bin/bash
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=geNASis
# Copyright (c) 2026 Transcend Spectrum Inc.
set -euo pipefail
recipe_dir=$(cd -- "$(dirname -- "$0")" && pwd)
input_dir=$(realpath -- "${1:?Provide directory containing the exact Debian source archives}")
build_dir=${2:?Provide a new build directory; existing directories are never removed}
(cd "$input_dir" && sha256sum -c "$recipe_dir/SHA256SUMS.upstream")
test ! -e "$build_dir"
dpkg-source -x "$input_dir/incus_6.0.4-2+deb13u12.dsc" "$build_dir"
cp "$recipe_dir/170-genasis-os-identity.patch" "$build_dir/debian/patches/"
printf '\n170-genasis-os-identity.patch\n' >> "$build_dir/debian/patches/series"
dpkg-source --before-build "$build_dir"
python3 - "$build_dir/debian/changelog" <<'PYCHANGE'
from pathlib import Path
import sys
p=Path(sys.argv[1])
p.write_text("""incus (6.0.4-2+deb13u12+genasis1) trixie; urgency=medium

  * Report geNASis as the appliance OS while preserving compatibility paths.

 -- Transcend Spectrum Inc. <131018595+pi0n00r@users.noreply.github.com>  Sun, 20 Dec 2026 22:15:00 +0000

""" + p.read_text())
PYCHANGE
cd "$build_dir"
dpkg-checkbuilddeps
# Build Debian packages and preserve their source, notices and buildinfo.
dpkg-source -b .
dpkg-buildpackage -us -uc -b -j"$(nproc)"
