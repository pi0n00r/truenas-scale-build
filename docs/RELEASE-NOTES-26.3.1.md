# Golden Gate 26.3.1 — source candidate

26.3.1 targets the Intel Atom C3758 Goldmont CPU across the fork-built appliance packages,
including SPDK/DPDK. The ISO and updater use a generic catalog interface,
so Nextcloud packages and helpers can be delivered and qualified independently
of appliance builds.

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
