# Golden Gate 26.3.1 — source candidate

26.3.1 requires a 64-bit x86 CPU with at least the instruction features of
the Intel Atom C3758. Examples are the [TrueNAS Mini R with its C3758](https://www.truenas.com/truenas-mini/) and the
[11th-generation Intel Core i3-1115G4](https://www.intel.com/content/www/us/en/products/sku/208652/intel-core-i31115g4-processor-6m-cache-up-to-4-10-ghz/specifications.html) (Tiger Lake); the latter is an instruction
compatibility example, not an installed-test result. Check the exact CPU and
any VM-exposed features. A generic x86-64 or x86-64-v2 label alone is
insufficient; AVX2/x86-64-v3 is not required. The ISO and updater use a generic
catalog interface, so Nextcloud packages and helpers can be delivered and
qualified independently of appliance builds.

A fresh installation that chose Optimize for Nextcloud can show a one-time,
dismissible suggestion when its pool, network and catalog are ready. Selecting
Review opens the current geNASis Nextcloud offering in the stable app-store
train, where the operator can inspect its details and choose the next step.
The catalog supplies the offering and version at review time. Existing custom
Nextcloud installations continue to run under their existing configuration;
any migration has its own review and recovery procedure.

The 26.3 release remains usable. The 26.3.1 ISO and updater hashes, install
acceptance and download placement will be added after the independent build
and disposable validation pass. The published 26.3 binaries and historical
provenance are unchanged.
