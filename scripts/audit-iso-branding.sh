#!/usr/bin/env bash
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
iso=${1:?Usage: audit-iso-branding.sh EXACT_ISO [REPORT_DIR]}
iso=$(realpath "$iso")
report=${2:-"$repo/tmp/brand-audit-$(basename "$iso" .iso)"}
mkdir -p "$report"
report=$(realpath "$report")
scan="$repo/scripts/scan-brand-provenance.py"
policy="$repo/scripts/brand-provenance-rules.json"
work=$(mktemp -d /tmp/genasis-brand-audit.XXXXXXXX)
cleanup() {
  for part in payload update installer disc; do
    sudo -n umount "$work/$part" 2>/dev/null || true
  done
  rmdir "$work"/{payload,update,installer,disc} 2>/dev/null || true
  rmdir "$work" 2>/dev/null || true
}
trap cleanup EXIT
for part in disc installer update payload; do mkdir "$work/$part"; done
sha256sum "$iso" > "$report/ISO-SHA256SUMS.txt"
mkdir -p "$report/metadata"
isoinfo -d -i "$iso" > "$report/metadata/iso-volume.txt"
python3 "$scan" "$report/metadata" --out "$report/metadata.jsonl"
sudo -n mount -t iso9660 -o loop,ro "$iso" "$work/disc"
sudo -n mount -t squashfs -o loop,ro "$work/disc/live/filesystem.squashfs" "$work/installer"
sudo -n mount -t squashfs -o loop,ro "$work/disc/TrueNAS-SCALE.update" "$work/update"
sudo -n mount -t squashfs -o loop,ro "$work/update/rootfs.squashfs" "$work/payload"
python3 "$repo/scripts/check-webui-brand-locales.py" "$repo/sources/truenas_webui/src/assets/i18n" "$work/payload/usr/share/truenas/webui/assets/i18n"
python3 "$repo/scripts/check-active-webui-branding.py" "$repo/sources/truenas_webui" "$work/payload"
python3 "$scan" "$repo/sources" --exclude-git --out "$report/sources.jsonl"
sudo -n python3 "$scan" "$work/disc" --out "$report/disc.jsonl"
sudo -n python3 "$scan" "$work/update" --out "$report/update.jsonl"
sudo -n python3 "$scan" "$work/installer" --out "$report/installer.jsonl"
sudo -n python3 "$scan" "$work/update/truenas_install" --out "$report/update-installer.jsonl"
sudo -n python3 "$scan" "$work/payload" --out "$report/payload.jsonl"
python3 "$repo/scripts/classify-brand-provenance.py" \
  "$report/sources.jsonl" "$report/installer.jsonl" "$report/disc.jsonl" "$report/update.jsonl" "$report/metadata.jsonl" \
  "$report/update-installer.jsonl" "$report/payload.jsonl" \
  --rules "$policy" --derive-source-bytes --out "$report/classified.jsonl"
sha256sum "$report"/*.jsonl > "$report/INVENTORY-SHA256SUMS.txt"
