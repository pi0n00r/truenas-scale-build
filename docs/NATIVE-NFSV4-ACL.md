# Native NFSv4 ACL source correction

The 26.2.10.2 source branch corrects the omission recorded in
[geNASis issue 20](https://github.com/pi0n00r/genasis/issues/20). It starts from
the delivered 26.2.10.1 recipe at `3ab1d7a4709b8d6dad04488452ad22084142f030`.
This branch produces no packages, update image, ISO, or release deliverables.
The build and release target incorporating this correction is 26.3.

The recipe selects `truenas/zfs` commit
`2cd526551707770b70004f3c96f011c24c532b21`, OpenZFS 2.4.5, instead of vanilla
`openzfs/zfs` commit `443d76f01410fe4e9365039b6950292a6a1d6119`.
The downstream source includes native `system.nfs4_acl_xdr` handling and VFS
permission enforcement. It also contains other downstream ZFS changes;
this is not an ACL-only source patch. Production and debug packages use
the deterministic Debian version `2.4.5-1genasis2` to distinguish them from
the previous `2.4.5-1` packages.

The prepared source changelog is `2.4.5-1genasis1`; the framework's single
`dch --no-conf -v` invocation explicitly selects the final `2.4.5-1genasis2`
revision for both variants. This avoids implicit revision increments and
operator-specific devscripts configuration. The explicit version is part of
the package cache identity, so prior source-only cache entries are rebuilt.
Before update or ISO assembly, archive control fields must match the locked
24-package inventory, source, revision, architecture, utilities aliases and
production/debug kernel ABI dependencies. Mixed or stale packages stop assembly.

The utilities package retains both virtual names: `openzfs` satisfies the
selected installer dependency, and `openzfsutils` satisfies the selected ZFS
module package recommendation. The downstream source supplies `openzfs`;
both package recipes add the compatibility alias to the copied control file.
The source gate executes only the reviewed metadata preparation in temporary
directories and checks the effective utilities stanza and library ABI names.

The selected Linux 6.12.113 source remains
`truenas/linux@d586e6d98d58c9f27f01b1cdf73c3bdb1d2c2e25`, with
`CONFIG_TRUENAS=y` checked after resolving both kernel configurations.
The native ACL tools remain at
`truenas/nfs4xdr-acl-tools@c03960eaa743354243cbdfc3da703e339afd2504`.
The source guard runs after checkout and before package, update, and ISO
targets. It can check the recipe alone without fetching or building sources:

```sh
python3 scripts/check-native-acl-contract.py --recipe-only
python3 -m unittest scale_build.tests.unit.test_native_acl_contract
```

## Qualification required before deployment

Source checks establish the selected integration, not runtime acceptance.
For the release incorporating this correction:

- Rebuild both ZFS module variants, userspace libraries, and dependent
  bindings/Samba/zectl packages. Verify module vermagic against the selected
  kernel, the distinct installed Debian revision, imports, VFS loading, and
  boot-environment operation; do not reuse the prior vanilla ZFS packages.
- Capture `zfs get -r -o name,property,value,source acltype,aclmode,aclinherit,xattr POOL`
  for the disposable upgrade pool. Cover
  explicit `off`, `posix`, and `nfsv4`, unset defaults, and inherited values,
  including representative imported, application, and boot datasets.
- Preserve the downstream default: Linux `acltype` defaults to `nfsv4`.
  Explicit `off`/`posix` and inheritance from those settings remain unchanged.
  Inheritance that resolves to the compiled default changes effective
  behavior; previously ineffective explicit `nfsv4` begins enforcing ACLs.
  Do not silently rewrite dataset properties to conceal this transition.
- Verify non-root allow/deny, inheritance, execute, delete/delete-child,
  chmod, ownership, ACL updates, and ACL stripping through local tools,
  middleware, SMB, and NFSv4. Exercise existing ACL integration tests and
  `nfs4xdr_torture -t basic_read_and_write` only on disposable paths.
- Verify ACL and property persistence across remount/reboot and
  snapshot/send/receive. Confirm unchanged explicit POSIX/off behavior.
- Qualify container/idmapped mounts separately: downstream ZTS explicitly
  skips its idmapped NFSv4 ACL cases. Preserve intended POSIX settings for
  affected workloads and do not claim idmapped NFSv4 ACL support from a
  successful package build.

No pool feature upgrade is required or invoked by this source correction.
