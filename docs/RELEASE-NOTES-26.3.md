# Golden Gate 26.3 — Planet Forbidden

## Changes

- **Native NFSv4 permissions:** restores native NFSv4 ACL support with the integrated OpenZFS 2.4.5 build, correcting the issue described in the [26.2-series ACL erratum](https://github.com/pi0n00r/genasis/issues/20).
- **Backblaze B2 Cloud Backups:** adds B2 as the first provider choice for restic backups, with an explicit bucket, regional S3 endpoint and repository folder. Storj remains available as the second provider.
- **Backup and recovery controls:** supports scoped B2 application keys, snapshot browsing, restore and keep-last retention. Dry runs preserve repository snapshots and retention state.
- **Reliable service startup:** corrects pseudo-service handling so configured system services can be enabled during boot.
- **Administrator access:** preserves the intended ownership and private permissions of administrator home directories in installed packages.

The release retains the generic x86-64 CPU baseline and the `stable/genasis-nextcloud34` app-catalog package, chart 1.2.8 for Nextcloud 34.0.7.

## Installer and updater

For the installer and updater, use [Transcend Spectrum](https://www.transcendspectrum.com/genasis-golden-gate/). Verify the delivered files against these identities:

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `geNASis-26.3-GoldenGate.iso` | 2,269,290,496 | `ca41abdbfe8868acb2cc587dc17f55fdff387858e3a97410c6756283f448ee88` |
| `geNASis-26.3-GoldenGate.update` | 1,927,909,376 | `387cb3eeed181be73526a33a29898c69d35a676dbccb777a14ca7aa991973443` |

Use the updater for an existing installation and the ISO for a fresh installation. The installer erases the selected installation disk.

## Upgrade guidance

Record existing dataset ACL types, inheritance and effective permissions before upgrading. Explicit POSIX and ACL-disabled settings are retained; NFSv4 ACLs become effective with the restored native support. Datasets relying on the ZFS default require a permission review because the integrated implementation defaults to NFSv4 ACLs. Keep a recoverable configuration and data backup, then verify access using the intended non-administrator SMB and NFS identities after upgrading.

For B2 Cloud Backup, use an application key restricted to the intended bucket and repository prefix with `listBuckets`, `listFiles`, `readFiles`, `writeFiles` and `deleteFiles` capabilities. Enter the bucket's regional `s3.<region>.backblazeb2.com` endpoint, existing bucket name and non-empty repository folder.

## Source

The [versioned 26.3 source](https://github.com/pi0n00r/genasis/tree/26.3) records the selected build-recipe commit. The [image build recipe](https://github.com/pi0n00r/truenas-scale-build/tree/f15853a65bb568d7d7462c5f5a246acb7afb3b79) pins component revisions and the retained Nextcloud host bundle; the release source also includes the final documentation and exact-image provenance records. Component licences and required upstream attribution remain preserved. geNASis is independent of iXsystems and the official TrueNAS project.

## Recent versions

- **26.2.10.1:** Added the geNASis catalog and the separately named Nextcloud 34 package. [Release and source](https://github.com/pi0n00r/genasis/releases/tag/26.2.10.1).
- **26.2.9:** Corrected access to installed package notices and retained installer documentation. [Release and source](https://github.com/pi0n00r/genasis/releases/tag/26.2.9).
- **26.2.8.1:** Corrected permissions on three logrotate rules. [Corresponding Source](https://licensing.transcendspectrum.com/source/b9cbf09bae0ae10c1c234d20e883752e636242848cc672f7dc6a19604d86a6f6/genasis-26.2.8.1-corresponding-source-buyer.tar.zst); installer delivered separately.
