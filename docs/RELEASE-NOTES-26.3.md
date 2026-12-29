# geNASis Golden Gate 26.3 — release notes draft

Status: source candidate. Build, artifact, installed, upgrade, and live-backup
acceptance are pending. Do not present these notes as a completed release or
claim the checks below have passed from source tests alone.

## Backblaze B2 Cloud Backup

The Cloud Backup form offers Backblaze B2 credentials first and retains the
Storj workflow. B2 backup repositories use restic's S3 backend with the
bucket's explicit `s3.<region>.backblazeb2.com` endpoint, an existing
S3-compatible bucket, and a non-empty repository folder. Endpoint, bucket,
and folder validation reject invalid inputs before invoking restic.

B2 credentials use the application key ID and application key. The B2 path
checks access to the chosen bucket and repository prefix without listing all
account buckets or creating a bucket. Use a key scoped to the intended bucket
and prefix with the capabilities needed for backup, restore, locking, and
retention; no production credential or live-backup qualification is implied.
Cloud Sync keeps its existing B2/rclone path; this change applies to restic
Cloud Backup. Existing non-B2 providers retain their configured backend.

Dry runs skip repository initialization and retention `forget --prune`.
They still need access to an existing repository for restic's dry-run check;
they are not offline simulations or permission to skip failure handling.
Real backups retain the configured keep-last policy. Restic failures preserve
the current invocation's diagnostic output instead of reusing stale messages.

Before release, verify the final B2-first form, provider switching, endpoint
validation, saved-task editing, and Storj regression coverage in the selected
WebUI, plus non-B2 backend regression checks. In disposable repositories, verify scoped-key backup,
snapshot listing, restore and checksum readback, retention, rejected inputs,
and that dry runs do not initialize a repository or prune snapshots.

## Native NFSv4 ACL restoration

This release incorporates the correction documented in
[issue 20](https://github.com/pi0n00r/genasis/issues/20): the delivered vanilla
Linux OpenZFS source did not implement the intended native NFSv4 ACL path.
The candidate selects `truenas/zfs` commit
`2cd526551707770b70004f3c96f011c24c532b21` at OpenZFS 2.4.5, with distinct
production/debug Debian packages `2.4.5-1genasis2`. It retains Linux 6.12.113
and verifies `CONFIG_TRUENAS=y` after resolving each kernel configuration.
This is a downstream ZFS integration, not an ACL-only source patch.

The downstream Linux `acltype` default is `nfsv4`. Explicit `off` and `posix`
settings, including descendants inheriting those settings, remain unchanged.
Defaults and inheritance resolving to that default change effective behavior;
previously ineffective explicit `nfsv4` becomes enforced. Record each dataset's
property values and sources before a disposable upgrade and verify non-root
permissions afterward. Do not rewrite dataset properties silently.

Follow the [ACL qualification requirements](NATIVE-NFSV4-ACL.md), including
local, middleware, SMB and NFSv4 permission checks, persistence, and separate
container/idmapped-mount qualification. Source guards and successful builds
do not establish these installed behaviors. No pool feature upgrade is
required or invoked by this correction.

The parallel 26.2.10.2 branch is an ACL-only source correction; it has no
packages, update image, ISO, or other release deliverables.

## Preserved release inputs

- CPU profile remains unset in the recipe; the release target uses the
  framework's generic x86-64 default. Optimized profiles need separate,
  explicitly identified builds.
- Nextcloud 34 retains chart/host source bundle 1.2.8 and Nextcloud 34.0.7.
  Archive SHA-256 remains
  `adb844b119bd0e826ff3930785eae46c68b85045cc8ca06455a338a79c679d09`;
  deployment-lock SHA-256 remains
  `e7b4f441e766527d973f48b52ff91c29336d66d12383db9ec3f641511b6aaad2`.
  Staging is inert. Catalog selection, existing-instance migration, rollback,
  OCR validation, and installed runtime acceptance remain separate gates.
- Required upstream licenses and attribution remain preserved. Source and
  installed-image branding/provenance audits remain release-blocking.
