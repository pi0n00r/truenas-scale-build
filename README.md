<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=truenas-scale-build
AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
-->

# Golden Gate build recipe

Golden Gate is an independent project. It is not affiliated with, endorsed by,
or supported by iXsystems or the official TrueNAS project. References to them
identify upstream source, required attribution, and retained technical
compatibility names. Product-facing presentation is reviewed separately from
licence notices, package origins, and identifiers needed for interoperability.

Golden Gate builds on TrueNAS Community Edition 25.04.2.6 source and Debian
13, with Linux 6.12.113 and OpenZFS 2.4.5 selected for Planet Forbidden.
Read [GOLDEN-GATE.md](GOLDEN-GATE.md) for the source and pool-compatibility
policy. The build uses Debian and selected upstream package repositories.

## 26.3 candidate

26.3 combines Backblaze B2 Cloud Backup integration and safer restic dry runs
with the Linux native NFSv4 ACL correction described in
[issue 20](https://github.com/pi0n00r/genasis/issues/20).
The ACL integration selects the reviewed TrueNAS OpenZFS 2.4.5 source and
distinct `2.4.5-1genasis2` packages. The parallel 26.2.10.2 branch contains only
the ACL source correction and produces no release deliverables.
Read [the draft release notes](docs/RELEASE-NOTES-26.3.md) and
[ACL qualification requirements](docs/NATIVE-NFSV4-ACL.md) before building or
upgrading. Source selection does not claim installed or upgrade acceptance.

The NVIDIA extension uses the 580.173.02 driver and open kernel modules.
Set GENASIS_NVIDIA_INPUT_DIR to the archived, checksum-verified input
directory when building an update. Keep the distributor's license and notices
with the extension.

## Nextcloud integration

[Bridgette](https://github.com/pi0n00r/bridgette-app) lets an AI assistant
work with your Nextcloud files, contacts, calendars, tasks, notes, and Deck
boards. It can preserve a contact's photo, complete one recurring task without
changing the series, and check a complete folder or board.

- **[Bridgette App](https://apps.nextcloud.com/apps/bridgette)** suits most
  people who already use Nextcloud Assistant. It runs inside Nextcloud, so a
  separate MCP server is usually more than they need.
- **[Bridgette 1.12.x](https://github.com/pi0n00r/nextcloud-mcp-server/releases)**
  is the stable standalone line for an assistant connecting from outside
  Nextcloud.
- **[Bridgette 2.x](https://github.com/pi0n00r/nextcloud-mcp-server/releases/latest)**
  is the current standalone line with newer capabilities.

The standalone lines offer **Personal Edition (PE)** for one person's account
and **Multi-user Edition (MU)** for a household or team whose members use
separate accounts. MU in the current 2.x line is community supported. Golden
Gate does not install Nextcloud or Bridgette.

On a fresh Golden Gate installation, **Optimize for Nextcloud** is an optional
choice that defaults to **No**. If Nextcloud owns a user's home folder, SSH
can reject keys under its normal ownership checks. Choosing this option sets
`StrictModes no` so key sign-in can work in that arrangement; it relaxes SSH's
ownership checks and should be selected deliberately. Scripted installs can
use `--nextcloud`. Golden Gate's NFS defaults are independent of this choice
and apply to every installation.

## CPU build profiles

**26.3 uses the generic x86-64 baseline for portability.** Keep
`GENASIS_CPU_PROFILE` unset in the build environment; the generic commands
below enforce this with `env -u GENASIS_CPU_PROFILE`.
Goldmont tuning is available only when explicitly requested; it adds
`-mtune=goldmont` without raising the instruction baseline. The existing
26.2.9 release remains usable on its supported hardware but lacks this geNASis
Nextcloud 34 catalog integration. x86-64-v2, v3 and v4 artifacts may be built
separately on request with an explicit profile and their own artifact identity.

The table shows documented profiles; an explicit GCC `-march` target is
passed to the compiler without a profile filter. You can also supply complete
compiler flags beginning with `-`; they pass through unchanged. The compiler
reports unsupported options.

Other profile builds use Debian's `-O2` and generic x86-64 settings by default. This
keeps the broad hardware compatibility described in the [TrueNAS 25.10 hardware guide](https://www.truenas.com/docs/scale/25.10/gettingstarted/scalehardwareguide/). Other profiles are source build options, not universal
release binaries:

| Profile | Build flag | Intended hardware |
| --- | --- | --- |
| `generic` (framework default) | Debian defaults (`-O2`, x86-64) | Intel or AMD x86-64 |
| `goldmont` | `-mtune=goldmont` | Mini R Atom C3758 tuning; remains x86-64 compatible |
| `x86-64-v2` | `-march=x86-64-v2` | CPUs supporting the v2 instruction level |
| `x86-64-v3` | `-march=x86-64-v3` | CPUs supporting the v3 instruction level |
| `x86-64-v4` | `-march=x86-64-v4` | CPUs supporting v4, including AVX-512 |

For a separately requested tuned build, pass the same explicit profile at each stage:

```sh
sudo env GENASIS_CPU_PROFILE=x86-64-v3 PARALLEL_BUILDS=1 make packages
sudo env -u GENASIS_NC34_HOST_BUNDLE GENASIS_CPU_PROFILE=x86-64-v3 \
  GENASIS_NVIDIA_INPUT_DIR=/path/to/nvidia-inputs \
  make update
sudo env GENASIS_CPU_PROFILE=x86-64-v3 make iso
```

An explicit `GENASIS_CPU_PROFILE=x86-64-v3` request builds v3 artifacts; it
never silently becomes Goldmont. Use a separate build directory and distinct
artifact identity for another profile. The build refuses to mix cached packages from different profiles. Use a separate
clean build directory per profile and install an optimized image only on a
target whose CPU supports that level. These flags apply to fork-built Debian
packages that honor `dpkg-buildflags`; prebuilt Debian packages and build
paths with their own compiler settings retain their own flags.

## Build environment

The build framework specifies a Debian 13 host with at least 20 GB RAM and
100 GB free disk, with these prerequisites:

```sh
sudo apt install build-essential debootstrap git gnupg python3-pip python3-venv \
  squashfs-tools unzip libjson-perl rsync libarchive-tools
```

Build on an isolated host with enough additional space for the source checkouts
and package cache. The current build version defaults to
`26.3-GoldenGate`. This source candidate is not an accepted binary release.

```sh
make checkout
make verify_fork_payload
make verify_source_revisions
sudo env -u GENASIS_CPU_PROFILE PARALLEL_BUILDS=1 make packages
sudo env -u GENASIS_CPU_PROFILE -u GENASIS_NC34_HOST_BUNDLE \
  GENASIS_NVIDIA_INPUT_DIR=/path/to/nvidia-inputs \
  make update
sudo env -u GENASIS_CPU_PROFILE make iso
```

`make checkout` selects the package sources recorded in the build manifest.
Debian 13 supplies Python, OpenSSL, and util-linux in
place of the three older Debian 12 forks. The verification targets are also
prerequisites of the package build.
Package, update, and ISO targets require root; the pinned fork URLs are accepted
only when they match `conf/fork-source-lock.toml`. The single-package setting
limits memory use on a 20 GB builder.


### Nextcloud 34 host source for 26.3

This successor source permits an ordinary geNASis update/ISO build with
`GENASIS_NC34_HOST_BUNDLE` unset. NC34 is a separately selected catalog
package. Its ExApp image can change independently; host source needs a
separately qualified delivery path. An explicitly supplied bundle still
passes the exact historical hash and member checks below, and a bad value
fails the build. The published
26.3 artifacts and their original input receipts are unchanged.

The 26.3 recipe retains `GENASIS_NC34_HOST_BUNDLE` pointing to the
exact `genasis-nextcloud34-host-1.2.8-source.tar` from private
`bajaj/genasis-nextcloud34` commit `8c76d6423c133a3a7266fd4140a9fd4d2b1f7b5e`.
The rootfs build checks SHA-256
`adb844b119bd0e826ff3930785eae46c68b85045cc8ca06455a338a79c679d09`,
every internal member checksum, and deployment lock SHA-256
`e7b4f441e766527d973f48b52ff91c29336d66d12383db9ec3f641511b6aaad2`
before installing the inert source under
`/usr/share/genasis/nextcloud34/1.2.8`. No lifecycle hook is enabled by
this staging step. The operator can select the published `stable` train and its distinct
`genasis-nextcloud34` package (chart 1.2.8, Nextcloud 34.0.7) in the geNASis
Apps catalog. This is an explicit selection; the installer's Optimize for
Nextcloud marker stays passive and does not install, start, or upgrade an app.
An existing custom `nextcloud` instance must be migrated under a separate
backup and disposable-rollback contract before an operator invokes catalog
installation with that same name. Catalog selection alone never replaces it.
This bundle staging does not enable an automatic lifecycle hook or direct
upgrade apply. Installed catalog, OCR input validation, runtime reconciliation,
and same-name migration remain separate acceptance gates.
