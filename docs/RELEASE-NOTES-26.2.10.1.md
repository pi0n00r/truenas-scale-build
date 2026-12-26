# geNASis Golden Gate 26.2.10.1 — release notes draft

Status: source candidate. Publish these notes only after the exact ISO/update and
disposable installation gates pass.

## CPU build policy

The release artifact uses the build framework's generic x86-64 default for
portability. The recipe does not override it. Explicit compiler targets and
complete flag strings pass through without remapping or filtering; unsupported
flags are reported by the compiler. Fork-built Debian packages that honor
`dpkg-buildflags` receive those flags. Prebuilt packages and build paths with
their own compiler settings retain their original code. Separate optimized
artifacts require separate builds and a clear CPU requirement. In particular,
Atom C3000 lacks the AVX2/BMI2 instructions required by x86-64-v3.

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
