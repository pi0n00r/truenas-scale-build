# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os

from .cpu_profile import CPU_FLAGS, CPU_PROFILE


APT_ENV = {
    # When logging in as 'su root' the /sbin dirs get dropped out of PATH
    'PATH': f'{os.environ["PATH"]}:/sbin:/usr/sbin:/usr/local/sbin',
    'LC_ALL': 'C',  # Makes some perl scripts happy during package builds
    'LANG': 'C',
    'DEB_BUILD_OPTIONS': f'parallel={os.cpu_count()}',  # Passed along to WAF for parallel build,
    'DEBIAN_FRONTEND': 'noninteractive',  # Never go full interactive on any packages
}

# Debian already supplies -O2. The chosen profile replaces ambient append flags.
APT_ENV['DEB_CFLAGS_APPEND'] = CPU_FLAGS[CPU_PROFILE]
APT_ENV['DEB_CXXFLAGS_APPEND'] = CPU_FLAGS[CPU_PROFILE]
