<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=truenas-scale-build
AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
-->

# Golden Gate 26.0.2 build record

Golden Gate 26.0.2 uses shipped TrueNAS Community Edition 25.04.2.6 source
as its primary baseline, with selected newer components and geNASis changes.
The manifest retains the upstream `Fangtooth` code name to identify that
source base. The project is independent of iXsystems and TrueNAS; inherited
branding is pending removal.

| Component | Golden Gate source revision |
| --- | --- |
| Middleware | `85eb2e89280df89d3138506a7e281394b3865e0e` |
| WebUI | `c9d704befca6c4aa93b24e67766e1002d772401f` |
| Installer | `502616cfe9273f0d7c0832c0992fb5a6895345c6` |
| Linux 6.12.113 | `d586e6d98d58c9f27f01b1cdf73c3bdb1d2c2e25` |
| OpenZFS 2.3.9 | `592ca800dfcbd40b1f8e401fe1e76766110a4cb2` |

`conf/fork-source-lock.toml` records the full fork lock. The shipped
`GITMANIFEST` is preserved in
`conf/upstream-source-revisions-25.04.2.6.txt`. `make checkout` resolves the
37 unmodified package sources and the three fork revisions. The two verification
targets check all 40 package revisions and the fork payload before building.

The middleware integrates independent NFS defaults, SSH StrictModes rendering,
Kubernetes migration cleanup, and the existing management APIs. The WebUI
retains Certificate Authority and SED management and exposes the directory
service authentication and NFS snapshot export controls. The installer offers
an explicit, default-No **Optimize for Nextcloud** choice and `--nextcloud`
command-line switch; only that choice sets `StrictModes no` for a fresh
installation. NFS defaults apply to every installation independently. Fixed
service ports make firewall configuration predictable; no NFS speed claim has
been established.

The NVIDIA extension builds the 580.173.02 open kernel modules for the selected
kernel. Hardware GPU operation remains unqualified by the disposable-system
checks.

## Pool feature policy

Building, installing, and upgrading do not invoke `pool.upgrade`. The normal
**Upgrade Pool** WebUI action and `pool.upgrade` API remain available for an
operator to choose later. The 26.0.2 disposable pool exposed only the 44
feature GUIDs supported by the shipped 25.04.2.6 reference. An upgrade from
25.04.2.6 did not invoke a pool upgrade; its post-upgrade feature GUIDs and
states match a 25.04.2.6 reference. A pool already at the supported feature set has no new-flag prompt
to display.

## Build and qualification

On an isolated Debian build host with the prerequisites in `README.md`:

```sh
make checkout
make verify_fork_payload
make verify_source_revisions
sudo env PARALLEL_BUILDS=1 make packages
sudo make update
sudo make iso
```

The package, update-image, and ISO stages completed from the pinned source.
The ISO SHA-256 is
`9163befa06618fb3c5a9b53f7d11dad144cd40fe4c3e22f4eed55552603dbeba`.
The update-image SHA-256 is
`8ca75071aa6b4cd9d8cb96cbc7f1a65d278a163e1109e0daa56e74bd4c8552ae`.

A fresh disposable installation booted Linux 6.12.113 with OpenZFS 2.3.9
userspace and kernel module. Its Apps catalog, a community application,
management API, CA operations, VM start and poweroff, and selected NFS and directory
service controls passed. An in-place 25.04.2.6 upgrade on an isolated system retained configuration
records, shares, tasks, pool access, and stopped application state. Physical
SED, GPU, IPMI, enclosure, and appliance model behavior remain hardware
qualification work.

The build still depends on upstream-hosted APT packages. Source pinning and a
successful build do not make the project independent of those package hosts.
The modified installer is not authenticated by an official TrueNAS signature;
verify the published geNASis checksum before use.
