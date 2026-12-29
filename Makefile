# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
#############################################################################
# Makefile for building: geNASis
#############################################################################
PYTHON?=/usr/bin/python3
export TRUENAS_VERSION ?= 26.2.10.2-GoldenGate
export TRUENAS_VENDOR ?= geNASis
COMMIT_HASH=$(shell git rev-parse --short HEAD)
PACKAGES?=""
REPO_CHANGED=$(shell if [ -f "./venv-$(COMMIT_HASH)/.ready" ]; then git status --porcelain | grep -c "scale_build/"; else echo "1"; fi)

.DEFAULT_GOAL := all

check:
ifneq ($(REPO_CHANGED),0)
	@echo "Setting up new virtual environment"
	@${PYTHON} -m venv venv-${COMMIT_HASH} || { echo "Failed to create virutal environment"; exit 1; }
	@rm -f venv-${COMMIT_HASH}/.ready
	@{ . ./venv-${COMMIT_HASH}/bin/activate && \
		python3 -m pip install -r requirements.txt >/dev/null 2>&1 && \
		python3 setup.py install >/dev/null 2>&1 && \
		touch venv-${COMMIT_HASH}/.ready; } || { echo "Failed to install scale-build"; exit 1; }
endif

all: checkout packages update iso

clean: check
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build clean
checkout: check
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build checkout
	@./venv-${COMMIT_HASH}/bin/python3 scripts/check-source-revisions.py --apply
	@./venv-${COMMIT_HASH}/bin/python3 scripts/verify-fork-payload.py
	@./venv-${COMMIT_HASH}/bin/python3 scripts/check-native-acl-contract.py
verify_source_revisions: check
	@./venv-${COMMIT_HASH}/bin/python3 scripts/check-source-revisions.py
check_upstream_package_updates: check
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build check_upstream_package_updates
check_vendor_payload:
	@${PYTHON} scripts/check-vendor-payload.py

check_middleware_notice_boundary:
	@${PYTHON} scripts/check-middleware-notice-boundary.py
check_25_04_surface_parity:
	@${PYTHON} scripts/check-25-04-surface-parity.py

preflight_branding:
	@./scripts/preflight-iso-branding.sh

check_version_package:
	@${PYTHON} scripts/check-version-package.py "${TRUENAS_VERSION}" tmp/pkgdir

check_admin_packages:
	@${PYTHON} scripts/check-admin-console-contract.py packages tmp/pkgdir

check_native_acl_contract: check
	@./venv-${COMMIT_HASH}/bin/python3 scripts/check-native-acl-contract.py

check_native_acl_packages: check_native_acl_contract
	@./venv-${COMMIT_HASH}/bin/python3 scripts/check-native-acl-contract.py --recipe-only --package-dir tmp/pkgdir

iso: check_vendor_payload check_middleware_notice_boundary check_25_04_surface_parity check verify_source_revisions check_native_acl_packages preflight_branding check_version_package check_admin_packages
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build iso
	@./scripts/audit-iso-branding.sh tmp/release/TrueNAS-SCALE-${TRUENAS_VERSION}-${TRUENAS_VENDOR}.iso
verify_fork_payload: check
	@./venv-${COMMIT_HASH}/bin/python3 scripts/verify-fork-payload.py

packages: check_vendor_payload check_middleware_notice_boundary check_25_04_surface_parity check verify_fork_payload verify_source_revisions check_native_acl_contract preflight_branding
ifeq ($(PACKAGES),"")
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build packages
else
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build packages --packages ${PACKAGES}
endif
update: check_vendor_payload check_middleware_notice_boundary check verify_source_revisions check_native_acl_packages preflight_branding check_version_package check_admin_packages
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build update
validate_manifest: check
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build validate --no-validate-system_state
validate: check
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build validate

branchout: checkout
	. ./venv-${COMMIT_HASH}/bin/activate && scale_build branchout $(args)
