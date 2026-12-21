#!/usr/bin/env bash
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
report=${1:-"$repo/tmp/preflight-iso-branding"}
mkdir -p "$report"
report=$(realpath "$report")
# Scan the exact committed recipe as well as every selected component.
if ! git -C "$repo" diff --quiet HEAD --; then
  echo "Recipe has uncommitted tracked changes; commit before image preflight" >&2
  exit 1
fi
recipe_input=$(mktemp -d)
trap 'rm -rf -- "$recipe_input"' EXIT
git -C "$repo" archive --prefix=recipe/ HEAD | tar -x -C "$recipe_input"
python3 "$repo/scripts/scan-brand-provenance.py" "$recipe_input" --out "$report/recipe.jsonl"
python3 "$repo/scripts/check-webui-brand-locales.py" "$repo/sources/truenas_webui/src/assets/i18n"
python3 "$repo/scripts/check-active-webui-branding.py" "$repo/sources/truenas_webui"
python3 "$repo/scripts/check-admin-console-contract.py" source "$repo/sources"
python3 "$repo/scripts/scan-brand-provenance.py" "$repo/sources" --exclude-git --out "$report/sources.jsonl"
python3 "$repo/scripts/classify-brand-provenance.py" "$report/sources.jsonl" "$report/recipe.jsonl" --rules "$repo/scripts/brand-provenance-rules.json" --out "$report/classified.jsonl"
sha256sum "$report"/*.jsonl > "$report/SHA256SUMS.txt"
