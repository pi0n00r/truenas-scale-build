<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=truenas-scale-build
AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
-->

# Archived TrueNAS 24.10.2.4 fork baseline

This document describes the archived 24.10.2.4 candidate, not the current Golden Gate build.

The archived build recipe starts from the final shipped Electric Eel release. The upstream
release commit is retained as `baseline/24.10.2.4` and
`upstream-24.10.2.4`. The original ISO and update signatures should be verified
against the iX Security Team key before using them as reference artifacts.

The installer recipe selects two fork release branches in `conf/build.manifest`:

| Package | Source | Locked branch |
| --- | --- | --- |
| `truenas` | `pi0n00r/truenas-middleware` | `release/24.10.2.4-fork-1` |
| `truenas_webui` | `pi0n00r/truenas-webui` | `release/24.10.2.4-fork-1` |

The middleware fork keeps separate branches for SSH's saved `StrictModes no`
default, its configuration-render persistence, and NFS service defaults. The
WebUI fork keeps an independent branch for NFS logging controls. Both fork
`main` branches contain merge commits for those changes. The source lock records
the exact commits used by this candidate build and rejects branch drift.

The 24.10 source retains the Certificate Authority create, import, edit,
revoke, sign, and delete UI and its middleware API. It also retains the SED
controls and the service, share, app, VM, cloud sync, and certificate screens
used by the reference installation. The fork adds the missing NFS logging
controls. `make verify_fork_payload` checks source presence and wiring. This
is a source-level compatibility inventory; restored configuration, app data,
and pool import still require a booted test installation.

On a Debian Bookworm build host with sufficient RAM and disk:

```sh
make checkout
make verify_fork_payload
make packages
make update
make iso
```

`make packages` performs the source and factory-seed preflight automatically.
The resulting ISO is a new fork artifact and needs its own build, boot,
configuration UI, and replica-pool import qualification. An upstream signature
does not authenticate a modified ISO. Source checks alone do not establish a
working installer or pool compatibility.
