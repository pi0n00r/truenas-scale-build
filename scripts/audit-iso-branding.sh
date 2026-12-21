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
  sudo -n rm -rf -- "$work/initrd" 2>/dev/null || true
  for part in payload update installer disc; do
    sudo -n umount "$work/$part" 2>/dev/null || true
  done
  rmdir "$work"/{payload,update,installer,disc} 2>/dev/null || true
  rmdir "$work" 2>/dev/null || true
}
trap cleanup EXIT
for part in disc installer update payload initrd; do mkdir "$work/$part"; done
sha256sum "$iso" > "$report/ISO-SHA256SUMS.txt"
mkdir -p "$report/metadata"
isoinfo -d -i "$iso" > "$report/metadata/iso-volume.txt"
python3 "$scan" "$report/metadata" --out "$report/metadata.jsonl"
sudo -n mount -t iso9660 -o loop,ro "$iso" "$work/disc"
sudo -n mount -t squashfs -o loop,ro "$work/disc/live/filesystem.squashfs" "$work/installer"
sudo -n mount -t squashfs -o loop,ro "$work/disc/TrueNAS-SCALE.update" "$work/update"
sudo -n mount -t squashfs -o loop,ro "$work/update/rootfs.squashfs" "$work/payload"
python3 "$repo/scripts/check-admin-console-contract.py" image "$work/payload" "$work/installer"
# The update manifest may name only the historical installer module and kernel
# ABI. A newly added vendor-facing field is a release failure.
python3 - "$work/update/manifest.json" <<'MANIFEST_PY'
import json, re, sys
manifest=json.load(open(sys.argv[1]))
assert set(manifest)=={"date","version","size","checksums","kernel_version"}
brand=re.compile(r"truenas|ixsystems|truecommand|truecloud", re.I)
for name in manifest["checksums"]:
    if brand.search(name):
        assert re.fullmatch(r"truenas_install/[A-Za-z0-9_./-]+",name),name
assert not brand.search(str(manifest["version"]))
assert re.fullmatch(r"[0-9.]+-[A-Za-z0-9_-]+\+truenas",manifest["kernel_version"])
MANIFEST_PY
# Nested containers are hashed here and scanned through their mounted contents
# below. Counting compressed bytes twice creates misleading text matches.
printf 'layer\tsha256\tbytes\tmember\n' > "$report/NESTED-LAYERS.tsv"
for spec in "installer|$work/disc/live/filesystem.squashfs|live/filesystem.squashfs" \
            "update|$work/disc/TrueNAS-SCALE.update|TrueNAS-SCALE.update" \
            "payload|$work/update/rootfs.squashfs|rootfs.squashfs"; do
  IFS='|' read -r layer member_path member_name <<< "$spec"
  printf '%s\t%s\t%s\t%s\n' "$layer" "$(sha256sum "$member_path" | cut -d' ' -f1)" \
    "$(stat -c%s "$member_path")" "$member_name" >> "$report/NESTED-LAYERS.tsv"
done
# Inspect every extracted initramfs cpio section and retain its input hash.
initrd_reports=()
payload_opaque=()
for initrd_file in "$work/payload"/boot/initrd.img-*; do
  [[ -f "$initrd_file" ]] || continue
  name=$(basename "$initrd_file")
  extracted="$work/initrd/$name"
  sudo -n mkdir -p "$extracted"
  sudo -n unmkinitramfs "$initrd_file" "$extracted"
  printf '%s\t%s\t%s\t%s\n' "initrd" "$(sha256sum "$initrd_file" | cut -d' ' -f1)" \
    "$(stat -c%s "$initrd_file")" "boot/$name" >> "$report/NESTED-LAYERS.tsv"
  payload_opaque+=(--opaque "boot/$name")
  for section in early early2 main; do
    [[ -d "$extracted/$section" ]] || continue
    inventory="$report/initrd-$name-$section.jsonl"
    sudo -n python3 "$scan" "$extracted/$section" --out "$inventory"
    initrd_reports+=("$inventory")
  done
done
python3 "$repo/scripts/check-webui-brand-locales.py" "$repo/sources/truenas_webui/src/assets/i18n" "$work/payload/usr/share/truenas/webui/assets/i18n"
python3 "$repo/scripts/check-active-webui-branding.py" "$repo/sources/truenas_webui" "$work/payload"
python3 "$scan" "$repo/sources" --exclude-git --out "$report/sources.jsonl"
sudo -n python3 "$scan" "$work/disc" --opaque live/filesystem.squashfs --opaque TrueNAS-SCALE.update --out "$report/disc.jsonl"
sudo -n python3 "$scan" "$work/update" --opaque rootfs.squashfs --out "$report/update.jsonl"
sudo -n python3 "$scan" "$work/installer" --out "$report/installer.jsonl"
sudo -n python3 "$scan" "$work/update/truenas_install" --out "$report/update-installer.jsonl"
sudo -n python3 "$scan" "$work/payload" "${payload_opaque[@]}" --out "$report/payload.jsonl"
python3 "$repo/scripts/classify-brand-provenance.py" \
  "$report/sources.jsonl" "$report/installer.jsonl" "$report/disc.jsonl" "$report/update.jsonl" "$report/metadata.jsonl" \
  "$report/update-installer.jsonl" "$report/payload.jsonl" "${initrd_reports[@]}" \
  --rules "$policy" --derive-source-bytes --out "$report/classified.jsonl"
sha256sum "$report"/*.jsonl > "$report/INVENTORY-SHA256SUMS.txt"
