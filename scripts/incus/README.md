<!-- AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=GPL-3.0-only
AI-NOTICE:Project=geNASis
AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
-->
# Incus appliance identity package

The upstream OS detector identifies the retained `/usr/share/truenas` compatibility directory as TrueNAS Scale. The downstream patch changes only its reported OS name to geNASis. Version detection, filesystem layout and Debian fixes remain intact.

## Build

Use a disposable Debian 13 builder with a verified recovery snapshot. Fetch the exact source with `apt-get source --download-only incus=6.0.4-2+deb13u12`. Install its build dependencies with `apt-get build-dep incus=6.0.4-2+deb13u12`. Run `scripts/incus/build.sh INPUT_DIRECTORY NEW_BUILD_DIRECTORY` as the ordinary build user. The script refuses an existing output directory and verifies all three upstream source hashes before extraction.

The result is `6.0.4-2+deb13u12+genasis1`. Preserve the `.dsc`, original archive, Debian archive, `.buildinfo`, `.changes`, and build log for Corresponding Source. Debian package tests run during the build. Copy the matching binary packages into the normal local package repository and regenerate `Packages.gz` with `dpkg-scanpackages --multiversion`. The image manifest requires this exact downstream version, so a missing package fails assembly rather than silently installing the upstream identity.

## Acceptance

Inspect the assembled image package versions, then query `/1.0` on an installed disposable appliance's local Incus socket. Require `environment.os_name` to be `geNASis` and `os_version` to match the appliance version. Confirm instance listing still succeeds. Retain upstream copyright and package notices. This document does not itself certify an image.
