# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build

import os


CPU_PROFILE = os.environ.get('GENASIS_CPU_PROFILE', 'generic')


def profile_flags(profile):
    if profile == 'generic':
        return ''
    if profile == 'goldmont':
        return '-mtune=goldmont'
    if profile.startswith('-'):
        return profile
    return f'-march={profile} -mtune=generic'


CPU_CFLAGS = profile_flags(CPU_PROFILE)
