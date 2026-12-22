<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=genasis
-->
# Release playbook: 26.2 and subsequent releases

This is the execution contract for a release. The Makefile, manifest, source
lock and scripts are the executable recipe. This document records their order,
required inputs, recovery rules and acceptance evidence. A successful build is
not a completed release.

## 1. Open one durable run record

Copy release-run.template.json to the private release evidence directory.
Record version, edition, recipe and component commits, builder identity,
snapshot, available memory/disk, source inputs and intended artifact paths.
Keep fleet identities, credentials and operational receipts out of public docs.
Update the record after each stage with command, exit status, log path and
input/output hashes. Keep one active process ID and log per stage.

On resumption, read this record and inspect that process and log first.
Do not repeat completed stages whose exact inputs and outputs still match.
Unknown status means inspect; it does not mean restart or clean.

## 2. Preflight before spending build time

- Verify the target release's manifest and source lock, edition and complete
  displayed patch version agree. Check every selected repository revision.
- Inspect host capacity, active jobs and maintenance window. Do not edit backup
  schedules to accommodate a build.
- Verify a recoverable snapshot before changes that can invalidate package output.
  Record its identifier and rollback procedure. A backup is not a snapshot.
- Read the manifest's exact `incus` and `incus-agent` versions. For downstream
  `+genasis` packages, verify both packages and the regenerated `Packages.gz`
  exist in the local package repository before update assembly. If missing,
  build from the exact Debian source with `scripts/incus/build.sh`, verify
  `scripts/incus/SHA256SUMS.upstream`, and retain the source archives, build
  log, `.changes` and `.buildinfo` for Corresponding Source. Inspect package
  controls and hashes. Do not substitute upstream Incus.
- Record `GENASIS_NVIDIA_INPUT_DIR` and its manifest hash. Run
  `sha256sum -c SHA256SUMS` there before update assembly and verify the
  selected driver and container-toolkit inputs. Missing or mismatched inputs
  stop the build; never silently omit the extension or change driver version.
- Preserve dependency inputs, package sources, licences, build scripts and
  submodules needed for corresponding-source delivery.
- Run the recipe's revision, payload, notice-boundary, retained-surface and
  branding preflight checks. Classify legal attribution and compatibility
  identifiers with specific evidence; do not globally replace product names.

Relevant existing targets/scripts:
`make verify_source_revisions`, `make verify_fork_payload`,
`make check_middleware_notice_boundary`, `make check_25_04_surface_parity`,
`scripts/preflight-iso-branding.sh` on the committed recipe and selected sources, followed by `scripts/audit-iso-branding.sh` on the exact assembled ISO.

These names describe existing checks, not proof that every requirement is
automated. Record manual evidence where no executable check exists.

Before a maintenance release, compare the selected recipe and component commits
with the latest accepted build of each maintained train. Inventory shared fixes
that differ, then carry over applicable fixes in the common source or record a
specific reason for a deliberate train difference. Compare package names,
versions, binary origins, patches, UI routes and build checks, not just commit
messages. Keep feature work outside a maintenance release. Capture this
comparison in the private run record before assembly.

When Incus is selected, require the exact geNASis-patched `incus` and
`incus-agent` package versions in the manifest and local APT index. After
installation, read the local Incus `/1.0` environment and compare its product
name and version with `/etc/version`; package presence alone is insufficient.

Check the installer menu and backend account contract together: the destructive
install path must say it erases the selected disk, upgrades must use the
`.update` path, and the offered administrator identity must be accepted by the
installed appliance. Do not infer these from source text alone; boot the exact
ISO on a disposable VM.

## 3. Build in stages; preserve useful output

1. Build only packages invalidated by source/dependency changes. Record the
   package manifest and hashes; inspect generated UI, translations and routes.
   Run the package-content contract gate before assembling an update or ISO;
   source revision checks alone do not establish what cached packages contain.
2. Snapshot known-good package output before assembly or risky probes.
   Before `make update`, verify the pinned Incus packages are installable from
   the local package index. Repair a missing input rather than rebuilding
   unrelated packages after an update failure.
3. Supply `GENASIS_NVIDIA_INPUT_DIR` explicitly in the privileged update
   invocation; sudo may remove inherited environment variables.
4. Run update assembly, then ISO assembly. Record each terminal exit status.
   Inspect immediately after launch and during progress; do not launch and forget.
5. An ISO command can create an image and then fail its audit. Distinguish
   assembly failure from classification failure. Preserve the image and completed
   inventories; resume the failed gate instead of rebuilding unchanged output.

Never run `make clean`, remove package directories, resize disks or discard
snapshots as an exploratory repair. Diagnose first; preserve a rollback point.

## 4. Inspect the exact artifact

Record ISO/update sizes and SHA256. Run the full artifact branding/provenance
scan over installer, update, root filesystem, generated UI, translations,
metadata, paths and binary strings. Every hit needs a documented classification;
unreadable files or unexplained hits fail this stage. Retain mandatory notices.

Check NVIDIA inside the actual extension: driver version, all required modules,
production-kernel vermagic, userspace/container tools and licences. Record the
extension hash and bind it to the exact ISO hash; an input-directory check
alone does not prove the image contains the extension. A no-GPU builder cannot
establish physical GPU operation. Debug kernels may coexist; match modules
to the production kernel rather than assuming one kernel exists.

Verify source-to-package provenance and corresponding source for the shipped
components, dependencies and submodules. Include actual notice texts, not just
an index of filenames. Bind all acceptance receipts to the exact artifact hash.
A policy-only classification correction may re-use unchanged inventories with
recorded hashes; any payload change requires a new artifact and its own checks.

For a logrotate repair, inspect the built `truenas-files` `.deb` and require
mode `0644` for each affected rule before accepting the image.

## 5. Installed acceptance and upgrade

Use a disposable install first, then the authorized upgrade target with a
verified rollback point. Never inherit production PCI passthrough into a clone.
Record the prior version/configuration and the exact installed update hash.

Exercise boot, sign-in, shell, complete configuration/backup downloads,
dashboard, Apps/image management, existing backup tasks, mail edition text,
certificate/SED controls and the edition's supported features. Capture the
successful-boot console screen and inspect the boot journal or kernel messages.
Inspect every post-boot menu label and exercise the setup path on a disposable
installation, including the account identity that the backend actually accepts.
Confirm API/UI agreement: absent services must not retain broken controls. On a fresh install,
check NVMe host NQN and target Base NQN after first boot, not only source text:
both must use the geNASis default. On an upgrade, existing NQNs must remain
unchanged because initiators refer to those exact identifiers.

For NVMe-oF, exercise UI creation of a TCP port/subsystem, target service start,
initiator discovery/connection and UI reload of the global setting while the
port is active. A failed save must not silently persist a new setting. For
NFS/RDMA and NVMe/RDMA, inspect the UI and API capability gate on a machine
without a supported NIC; leave the controls disabled and verify rejected writes
leave configuration unchanged. Physical data-path acceptance remains distinct.

For a logrotate repair, verify the installed rule modes are `0644`,
`logrotate -d` parses the configuration successfully, and the service succeeds
on the disposable install. Do not infer installed behavior from staging alone.

Compare pool features before and after. Verify the optional feature-upgrade UI
and backend path without enabling new flags. Verify hardware and performance
against the recorded baseline where the target requires those checks.

For systems requiring cleanup/TRIM: remove only identified task residue and
unused disks; retain snapshots only for an intended rollback. For ZFS, use
supported one-shot pool TRIM after checking discard support and pool health,
and read completion from pool status. Do not substitute fstrim or change autotrim
settings without a separate reason.

## 6. Publish and deliver once

- Freeze the artifact and release version; later bug fixes increment the patch.
- Stage final ISO/update/checksums at the designated ISO location.
- Verify source archive hashes, notices and build/install instructions.
- Publish the appropriate regular release and accurate notes; use the designated
  private delivery route for editions distributed that way.
- Verify GitHub/Gittoit component refs, recipe, umbrella and tags independently.
- Hand the delivery owner exact filename, size, SHA256, source archive/hash and
  acceptance receipt. Verify substantive uptake and actual catalog/download
  readback. Do not equate a handoff with completed delivery.
- Remove superseded authorized artifacts, temporary mounts, test guests,
  worktrees and build residue. Read back stopped/deleted guests and remaining
  disks. Do not alter backup jobs.
- Mark complete only when deployment, cleanup/TRIM, source delivery and release
  readbacks are recorded.

## Change discipline

Fix the shared implementation once and select it for each applicable release.
26.1 remains fixes-only under its final-release policy. New provider capabilities
belong to the feature release, not a corrective rebuild. No additional review
round is implied by this playbook.

Every newly discovered build failure must produce a recipe/preflight correction
or an explicit run-record recovery entry before retrying. Avoid making the next
operator rediscover the same missing input, ABI mismatch or stale artifact.

