#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Fail closed on an unclassified inherited brand in an exact source/image scan."""
import argparse, collections, json, re, sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("inventory",nargs="+")
p.add_argument("--rules",required=True)
p.add_argument("--out",required=True)
a=p.parse_args()
rules=json.loads(Path(a.rules).read_text())["rules"]
for rule in rules:
 if not rule.get("rationale") or not rule.get("classification") or not rule.get("id"):
  raise SystemExit("Every allowlist rule needs id, classification, and rationale")
 if rule["classification"] not in ("mandatory_attribution","upstream_dependency"):
  raise SystemExit("Unsupported allowlist classification: "+rule["classification"])
compiled=[(r,{k:re.compile(v,re.I) for k,v in r.items() if k in ("path","match","context","kind","segment","token","line_text","syntax_kind","sha256")}) for r in rules]
counts=collections.Counter();unresolved=collections.Counter()
with open(a.out,"w") as out:
 for inv in a.inventory:
  for line in open(inv):
   hit=json.loads(line); selected=None
   for rule,patterns in compiled:
    if all(pattern.search(str(hit.get(field,""))) for field,pattern in patterns.items()):
     selected=rule;break
   hit["classification"]=selected["classification"] if selected else "UNRESOLVED"
   hit["rule_id"]=selected["id"] if selected else None
   out.write(json.dumps(hit,ensure_ascii=False)+"\n")
   counts[hit["classification"]]+=1
   if selected is None:unresolved[hit["path"]]+=1
print(json.dumps({"hits_by_class":counts,"unresolved_files":len(unresolved),"top_unresolved_files":unresolved.most_common(20)},default=dict,ensure_ascii=False))
if unresolved:sys.exit(1)
