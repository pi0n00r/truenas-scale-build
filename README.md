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
identify the upstream source. Any inherited TrueNAS or iXsystems branding in
the source, installer, or interface is temporary and pending removal; it does
not indicate an association with either organization.

Golden Gate builds on TrueNAS Community Edition 25.04.2.6 source and Debian
13, with Linux 6.12.113 and OpenZFS 2.4.5 selected for Planet Forbidden.
Read [GOLDEN-GATE.md](GOLDEN-GATE.md) for the source and pool-compatibility
policy. The build uses Debian and selected upstream package repositories.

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

The standard installer uses Debian's `-O2` and generic x86-64 settings. This
keeps the broad hardware compatibility described in the [TrueNAS 25.10 hardware guide](https://www.truenas.com/docs/scale/25.10/gettingstarted/scalehardwareguide/). Other profiles are source build options, not universal
release binaries:

| Profile | Build flag | Intended hardware |
| --- | --- | --- |
| `generic` (default) | Debian defaults (`-O2`, x86-64) | Intel or AMD x86-64 |
| `goldmont` | `-mtune=goldmont` | Mini R Atom C3758 tuning; remains x86-64 compatible |
| `x86-64-v2` | `-march=x86-64-v2` | CPUs supporting the v2 instruction level |
| `x86-64-v3` | `-march=x86-64-v3` | CPUs supporting the v3 instruction level |
| `x86-64-v4` | `-march=x86-64-v4` | CPUs supporting v4, including AVX-512 |

For an optional profile, set `GENASIS_CPU_PROFILE` consistently for package,
update, and ISO creation. For example:

```sh
sudo env GENASIS_CPU_PROFILE=x86-64-v3 PARALLEL_BUILDS=1 make packages
sudo env GENASIS_CPU_PROFILE=x86-64-v3 GENASIS_NVIDIA_INPUT_DIR=/path/to/nvidia-inputs make update
sudo env GENASIS_CPU_PROFILE=x86-64-v3 make iso
```

The build checks that its CPU supports v2, v3, or v4 before creating packages
and refuses to mix cached packages from different profiles. Use a separate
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
`26.2.4-GoldenGate`.

```sh
make checkout
make verify_fork_payload
make verify_source_revisions
sudo env PARALLEL_BUILDS=1 make packages
sudo env GENASIS_NVIDIA_INPUT_DIR=/path/to/nvidia-inputs make update
sudo make iso
```

`make checkout` selects the package sources recorded in the build manifest.
Debian 13 supplies Python, OpenSSL, and util-linux in
place of the three older Debian 12 forks. The verification targets are also
prerequisites of the package build.
Package, update, and ISO targets require root; the pinned fork URLs are accepted
only when they match `conf/fork-source-lock.toml`. The single-package setting
limits memory use on a 20 GB builder.


### Nextcloud 34 host source candidate

The 26.2.10 candidate requires `GENASIS_NC34_HOST_BUNDLE` to point to the
exact `genasis-nextcloud34-host-1.2.7-source.tar` from private
`bajaj/genasis-nextcloud34` commit `67c8bc3aabfabc916a4c7027ed7b70f5c7e5e1de`.
The rootfs build checks SHA-256
`2df85326624ddcbe30de600be1d9863c89a5871746f6fa4a25ae3eb705a4ecde`,
every internal member checksum, and deployment lock SHA-256
`4834f27f8303b97c64676aa86b7d660b84291ae4c583ae6859f69ec13f2b3e6a`
before installing the inert source under
`/usr/share/genasis/nextcloud34/1.2.7`. No lifecycle hook is enabled by
this staging step. Installed catalog, OCR input validation and restart
qualification remain separate gates.
