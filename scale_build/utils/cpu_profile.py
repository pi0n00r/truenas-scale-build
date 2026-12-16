# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os
import re
import subprocess

from scale_build.exceptions import CallError


CPU_FLAGS = {
    'generic': '',
    'goldmont': '-mtune=goldmont',
    'x86-64-v2': '-march=x86-64-v2 -mtune=generic',
    'x86-64-v3': '-march=x86-64-v3 -mtune=generic',
    'x86-64-v4': '-march=x86-64-v4 -mtune=generic',
}

CPU_PROFILE = os.environ.get('GENASIS_CPU_PROFILE', 'generic').strip().lower()
if CPU_PROFILE not in CPU_FLAGS:
    raise CallError(
        f'Unsupported GENASIS_CPU_PROFILE={CPU_PROFILE!r}; choose one of {", ".join(CPU_FLAGS)}'
    )


def require_compatible_build_cpu():
    """Package builds can execute newly built binaries, so check the build CPU."""
    if not CPU_PROFILE.startswith('x86-64-v'):
        return

    try:
        loader_help = subprocess.check_output(
            ['/lib64/ld-linux-x86-64.so.2', '--help'], text=True, stderr=subprocess.STDOUT
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise CallError('Cannot verify build CPU instruction level with the glibc loader') from exc

    supported = rf'^\s+{re.escape(CPU_PROFILE)}\s+\(supported, searched\)\s*$'
    if re.search(supported, loader_help, re.MULTILINE) is None:
        raise CallError(
            f'Build CPU does not support {CPU_PROFILE}; use a compatible builder or generic profile'
        )
