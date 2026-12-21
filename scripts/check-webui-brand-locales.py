#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Check the reviewed external-service brand keyset and installed locale bytes."""
import argparse, json, re, hashlib, sys
from pathlib import Path
MARK = re.compile(r"truenas|ixsystems|truecommand|truecloud", re.I)
# Vendor cloud and support translation keys are obsolete in this edition.
ALLOWED_KEYS = set()

p=argparse.ArgumentParser()
p.add_argument("source")
p.add_argument("installed", nargs="?")
a=p.parse_args()
src=Path(a.source); installed=Path(a.installed) if a.installed else None
files=sorted(src.glob("*.json")); errors=[]
if len(files)!=88:errors.append(f"expected 88 locale files, found {len(files)}")
for f in files:
 data=json.loads(f.read_text())
 marked={k for k in data if MARK.search(k)}
 if marked!=ALLOWED_KEYS:errors.append(f"{f.name}: brand keys missing={sorted(ALLOWED_KEYS-marked)} extra={sorted(marked-ALLOWED_KEYS)}")
 for k,v in data.items():
  if MARK.search(v) and k not in ALLOWED_KEYS:errors.append(f"{f.name}: unreviewed brand in translation of {k!r}")
 if installed:
  peer=installed/f.name
  if not peer.exists() or peer.read_bytes()!=f.read_bytes():errors.append(f"{f.name}: installed locale differs from source")
print(json.dumps({"locale_files":len(files),"approved_external_keys":len(ALLOWED_KEYS),"source_installed_byte_equal":bool(installed) and not errors,"errors":errors[:20]}))
if errors:sys.exit(1)
