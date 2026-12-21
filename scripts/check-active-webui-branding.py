#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Fail if inherited vendor controls remain in reachable geNASis UI surfaces."""
import sys
from pathlib import Path

source = Path(sys.argv[1])
installed = Path(sys.argv[2]) if len(sys.argv) > 2 else None
checks = {
    "src/app/modules/layout/topbar/topbar.component.html": ("ix-truecommand-button", "ix-truenas-connect-button",),
    "src/app/modules/layout/topbar/topbar.component.ts": ("TruecommandButtonComponent", "TruenasConnectButtonComponent",),
    "src/assets/ui-searchable-elements.json": ("Status of TrueCommand",),
    "src/app/helptext/global-helptext.ts": ("external source like TrueCommand",),
}
errors = []
for relative, forbidden in checks.items():
    file = source / relative
    if not file.is_file():
        errors.append(f"missing selected source: {relative}")
        continue
    body = file.read_text(errors="replace")
    for marker in forbidden:
        if marker in body:
            errors.append(f"reachable vendor UI marker: {relative}: {marker}")
if installed is not None:
    webui = installed / "usr/share/truenas/webui"
    if not webui.is_dir():
        errors.append(f"missing installed WebUI: {webui}")
    else:
        for file in webui.rglob("*"):
            if not file.is_file() or file.suffix not in {".js", ".json", ".html"}:
                continue
            if file.suffix == ".json" and file.name != "ui-searchable-elements.json":
                continue
            body = file.read_text(errors="replace")
            if "Status of TrueCommand" in body or "Status of Truenas Connect" in body or "external source like TrueCommand" in body:
                errors.append(f"installed vendor UI marker: {file.relative_to(installed)}")
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("active WebUI branding gate passed")
