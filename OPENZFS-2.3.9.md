<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=truenas-scale-build
AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
-->

# OpenZFS 2.3.9 integration candidate

The separate `custom/25.04-openzfs-2.3.9` branch staged this source update.
The `26.0.2` integration branch combines it with the selected 25.10.8 kernel
and the separately staged Kubernetes migration cleanup. The
pinned 25.04.2.6 build uses OpenZFS 2.3.0. The latest shipped 25.10.x release
as checked on 2026-12-11, 25.10.8, pairs kernel 6.12.113 with OpenZFS 2.3.9.
Debian 13 stable also packages OpenZFS 2.3.9. This candidate pins the TrueNAS
25.10.8 ZFS source at `592ca800dfcbd40b1f8e401fe1e76766110a4cb2` for
compatibility with its module packaging. The build operating system and other
package sources stay at the 25.04.2.6 baseline.

Source inspection compared the 25.04.2.6 ZFS commit
`bf2b1f1423be991daeb32612ce8fea05c1cf451d` with the 25.10.8 commit:
both register the same 45 pool feature IDs, with none added or removed, and
their `cmd/zpool/compatibility.d/openzfs-2.3` profiles are identical. The
[25.10 version notes](https://www.truenas.com/docs/scale/25.10/gettingstarted/versionnotes/)
also list no new pool feature flags since OpenZFS 2.3.0. This source comparison
does not replace pool-creation and import testing.

The candidate is **not qualified**. Before release, build both production
and debug ZFS modules against the selected kernel, produce and boot a disposable
installer, and exercise pool import and storage operations on a replica. Check
the new-pool feature list against the deployed 25.04.2.6 ceiling. Do not invoke
`pool.upgrade`; preserve the existing manual Upgrade Pool choice for a later
operator decision. Qualify the 25.10.8 kernel and the matching ZFS 2.3.9
modules together.
