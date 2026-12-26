# geNASis Golden Gate 26.2.10.1 — release notes draft

Status: source candidate. Publish these notes only after the exact ISO/update and
disposable installation gates pass.

## CPU requirement

This release is tuned for **Goldmont-class CPUs, including Atom C3758**.
The build recipe has no CPU override: a plain build stays generic. The
Atom C3758-class release artifact requires explicit `GENASIS_CPU_PROFILE=goldmont`
at package, update and ISO stages. Other explicit profiles require separately
identified, reviewed artifacts. Fork-built Debian C/C++
packages that honor dpkg-buildflags receive `-mtune=goldmont` with a generic x86-64 instruction
baseline; prebuilt Debian packages and build paths with their own flags retain
their original code. Intel Atom C3000 lacks AVX2 and BMI2, so an x86-64-v3
image can fail with illegal instructions on this hardware. The build system
retains four tuned profiles from Goldmont through x86-64-v4; v2/v3/v4 artifacts require
separate reviewed builds and compatible target CPUs. Other explicit GCC
`-march` targets and complete flag strings pass through without a recipe filter; unsupported targets are reported by the compiler.

geNASis 26.2.9 remains usable on its supported hardware. It does not carry
this release's geNASis Nextcloud 34 catalog integration.

## Nextcloud 34 catalog

The geNASis Git catalog at apps.genasis.ca offers the distinct
`stable/genasis-nextcloud34` package, chart 1.2.8 and Nextcloud 34.0.7.
The train/package identity does not silently replace Nextcloud 34 with 35.
The host source bundle is pinned in this recipe by its archive and lock SHA256.

On a **fresh** installation that selects Optimize for Nextcloud, once a pool
and network are ready and the package is available, a separate dismissible
notice can open Applications > Discover for review. It follows the existing
ZFS feature-upgrade notice when both are pending. The notice does not
register, install, start, upgrade or migrate an app. Existing systems require
explicit catalog selection. The Optimize for Nextcloud SSH and rsync behavior
is unchanged.

A running custom Nextcloud installation requires its own stateful migration
and rollback qualification. The catalog package does not convert it on
installation or through this notice.
