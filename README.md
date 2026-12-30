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

## 26.3.1 candidate

26.3.1 retains the 26.3 Backblaze B2 Cloud Backup integration and safer restic dry runs
with the Linux native NFSv4 ACL correction described in
[issue 20](https://github.com/pi0n00r/genasis/issues/20).
The ACL integration selects the reviewed TrueNAS OpenZFS 2.4.5 source and
distinct `2.4.5-1genasis2` packages. The parallel 26.2.10.2 branch contains only
the ACL source correction and produces no release deliverables.
Read [the 26.3.1 draft release notes](docs/RELEASE-NOTES-26.3.1.md) and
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

**26.3.1 minimum CPU: a 64-bit x86 processor with at least the instruction
features of the Intel Atom C3758.** A [TrueNAS Mini R](https://www.truenas.com/truenas-mini/)
with its C3758 is the reference machine. An 11th-generation Intel Core
i3-1115G4 (Tiger Lake) is another published-feature-set example; that model
is not an installed-test claim. Check the exact CPU or the features exposed to
a VM: a generic x86-64 or x86-64-v2 label alone does not establish this
release's compatibility. AVX2/x86-64-v3 is not required.

The release commands below explicitly set `GENASIS_CPU_PROFILE=goldmont` at
every build stage. This selects `-march=goldmont` for fork-built Debian packages
and the same target for SPDK/DPDK. The compiler target is named for the
reference CPU; it does not restrict installation to that product or CPU brand.
The framework default remains generic when no profile is specified; explicit
v2, v3, v4 and other compiler targets are passed through without redirection.
The existing 26.2.9 release remains usable on its supported hardware but lacks
this geNASis app-store integration.

The table shows documented profiles; an explicit GCC `-march` target is
passed to the compiler without a profile filter. You can also supply complete
compiler flags beginning with `-`; they pass through unchanged. The compiler
reports unsupported options.

The framework's unset profile uses Debian's `-O2` and generic x86-64 settings.
The selected Goldmont profile still uses Debian's `-O2`, with Goldmont code
generation for fork-built packages. Prebuilt Debian packages keep their own
published compilation flags; do not claim every binary was rebuilt. Other
profiles are source build options, not universal release binaries:

| Profile | Build flag | Intended hardware |
| --- | --- | --- |
| `generic` (framework default) | Debian defaults (`-O2`, x86-64) | Intel or AMD x86-64 |
| `goldmont` | `-march=goldmont` | Atom C3758 instruction features; see the 26.3.1 CPU minimum above |
| `x86-64-v2` | `-march=x86-64-v2` | CPUs supporting the v2 instruction level |
| `x86-64-v3` | `-march=x86-64-v3` | CPUs supporting the v3 instruction level |
| `x86-64-v4` | `-march=x86-64-v4` | CPUs supporting v4, including AVX-512 |

For a separately requested tuned build, pass the same explicit profile at each stage:

```sh
sudo env GENASIS_CPU_PROFILE=x86-64-v3 PARALLEL_BUILDS=1 make packages
sudo env GENASIS_CPU_PROFILE=x86-64-v3 \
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
`26.3.1-GoldenGate`. This source candidate is not an accepted binary release.

```sh
make checkout
make verify_fork_payload
make verify_source_revisions
sudo env GENASIS_CPU_PROFILE=goldmont PARALLEL_BUILDS=1 make packages
sudo env GENASIS_CPU_PROFILE=goldmont \
  GENASIS_NVIDIA_INPUT_DIR=/path/to/nvidia-inputs \
  make update
sudo env GENASIS_CPU_PROFILE=goldmont make iso
```

`make checkout` selects the package sources recorded in the build manifest.
Debian 13 supplies Python, OpenSSL, and util-linux in
place of the three older Debian 12 forks. The verification targets are also
prerequisites of the package build.
Package, update, and ISO targets require root; the pinned fork URLs are accepted
only when they match `conf/fork-source-lock.toml`. The single-package setting
limits memory use on a 20 GB builder.


### Nextcloud 34 catalog package

The geNASis image build contains the generic Apps catalog service. It does
not take an NC34 host bundle as an input or install app-specific host source.
An operator may separately review the current Nextcloud offering in the
`stable` Apps catalog. The catalog supplies its current identity and version. The installer's Optimize for
Nextcloud marker does not install, start, or upgrade an app. Its separate
one-time suggestion opens the current catalog listing for review, with the
eligible package version supplied by the catalog at selection time.
An existing custom `nextcloud` instance needs its own reviewed migration and
rollback before replacement; catalog selection alone does not replace it.
The NC34 host helper and Context Agent image are versioned and qualified in
the NC34 product lane, independently of geNASis ISO and updater builds.
Published 26.3 artifact bytes and their historical build receipts are unchanged.
