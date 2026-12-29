# Golden Gate 26.3.1 — source candidate

26.3.1 is a corrective geNASis appliance build based on 26.3. The image
retains the generic CPU baseline and existing app-store service.

- The ISO and updater no longer take or embed a versioned Nextcloud host bundle.
  Nextcloud packages and helpers are delivered and qualified independently.
- A fresh installation that explicitly chose Optimize for Nextcloud may show a
  one-time, dismissible review notice after pool, network and catalog readiness.
  The notice resolves the current geNASis Nextcloud offering from the live
  stable catalog. Its action opens the stable app-store listing for operator
  review; it does not install, start, migrate or upgrade an app.
- A zero or ambiguous catalog match does not select a package automatically.
  Existing installations without the fresh-install offer marker do not receive
  the notice.
- An existing custom Nextcloud instance requires a separately reviewed
  migration and rollback. A catalog selection does not replace it.

The 26.3 release remains usable. The 26.3.1 ISO and updater hashes, install
acceptance and download placement will be recorded only after the independent
build and disposable validation pass. The published 26.3 binaries and historical
provenance are unchanged.
