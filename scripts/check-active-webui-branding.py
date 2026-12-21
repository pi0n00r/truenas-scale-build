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
    "src/app/pages/signin/signin.component.html": ("ix-true-command-status",),
    "src/app/modules/layout/topbar/topbar.component.ts": ("FeedbackDialogComponent",),
    "src/app/modules/layout/topbar/topbar.component.html": ("onFeedbackIndicatorPressed",),
    "src/app/modules/page-header/header-badge/header-badge.component.ts": ("FeedbackDialogComponent",),
    "src/app/pages/system/general-settings/support/support-card/support-card.component.ts": (
        "FeedbackDialogComponent", "ProactiveComponent",
    ),
    "src/app/pages/system/general-settings/support/support-card/support-card.component.html": (
        "feedbackDialog()", "openProactive()",
    ),
    "src/app/enums/role.enum.ts": (
        "T('TrueNAS Connect Read')", "T('TrueNAS Connect Write')",
        "T('TrueCommand Read')", "T('TrueCommand Write')",
    ),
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
        source_maps = sorted(webui.glob("*.map"))
        if source_maps:
            errors.append(f"generated WebUI source maps shipped: {len(source_maps)}")
        for file in webui.rglob("*"):
            if not file.is_file() or file.suffix not in {".js", ".json", ".html"}:
                continue
            if file.suffix == ".json" and file.name != "ui-searchable-elements.json":
                continue
            body = file.read_text(errors="replace")
            forbidden = (
                "Status of TrueCommand", "Status of Truenas Connect",
                "external source like TrueCommand", "Managed by TrueCommand",
                "Send Feedback to Upstream TrueNAS", "feedback.ui.truenas.com",
                "support-proxy.ixsystems.com", "Enable upstream iXsystems Proactive Support",
                "Customers with an existing iXsystems support contract",
                "TrueNAS Connect Read", "TrueNAS Connect Write",
                "TrueCommand Read", "TrueCommand Write",
            )
            for marker in forbidden:
                if marker in body:
                    errors.append(f"installed vendor UI marker: {file.relative_to(installed)}: {marker}")
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("active WebUI branding gate passed")
