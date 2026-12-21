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
p.add_argument("--derive-source-bytes",action="store_true",help="Classify installed hits only when exact SHA256, match, and offset equal a classified selected-source hit")
a=p.parse_args()
rules=json.loads(Path(a.rules).read_text())["rules"]
for rule in rules:
 if not rule.get("rationale") or not rule.get("classification") or not rule.get("id"):
  raise SystemExit("Every allowlist rule needs id, classification, and rationale")
 if rule["classification"] not in ("mandatory_attribution","upstream_dependency"):
  raise SystemExit("Unsupported allowlist classification: "+rule["classification"])
compiled=[(r,{k:re.compile(v,re.I) for k,v in r.items() if k in ("path","match","context","kind","segment","token","line_text","syntax_kind","sha256")}) for r in rules]
counts=collections.Counter();unresolved=collections.Counter();source_hits={}
def explicit(hit):
 for rule,patterns in compiled:
  if all(pattern.search(str(hit.get(field,""))) for field,pattern in patterns.items()):
   return rule["classification"],rule["id"]
 return "UNRESOLVED",None
# A bytecode hit is derived only when its corresponding shipped .py source exists
# in the same extracted image and every brand hit in that source is classified.
python_sources={}
if a.derive_source_bytes:
 for inv in a.inventory:
  if Path(inv).name=="sources.jsonl":
   for line in open(inv):
    hit=json.loads(line)
    if hit.get("kind")!="content" or not hit.get("sha256"):continue
    classification,rule_id=explicit(hit)
    if classification!="UNRESOLVED":source_hits[(hit["sha256"],hit.get("match"),hit.get("offset"))]=(classification,rule_id)
 for inv in a.inventory:
  if Path(inv).name=="payload.jsonl":
   for line in open(inv):
    hit=json.loads(line);path=hit.get("path","")
    if not path.endswith(".py") or hit.get("kind")!="content":continue
    classification,_=explicit(hit)
    key=(hit.get("sha256"),hit.get("match"),hit.get("offset"))
    if classification=="UNRESOLVED" and key in source_hits:classification=source_hits[key][0]
    python_sources[path]=python_sources.get(path,True) and classification!="UNRESOLVED"
with open(a.out,"w") as out:
 for inv in a.inventory:
  for line in open(inv):
   hit=json.loads(line)
   classification,rule_id=explicit(hit)
   key=(hit.get("sha256"),hit.get("match"),hit.get("offset"))
   if a.derive_source_bytes and classification=="UNRESOLVED" and hit.get("kind")=="content" and key in source_hits and Path(inv).name!="sources.jsonl":
    classification,source_rule=source_hits[key]
    rule_id="byte-identical-selected-source:"+source_rule
   if a.derive_source_bytes and Path(inv).name=="payload.jsonl" and classification=="UNRESOLVED" and hit.get("kind")=="content" and hit.get("path","").endswith(".pyc"):
    source_path=re.sub(r"/__pycache__/([^/]+)\.cpython-\d+(?:\.opt-\d+)?\.pyc$",r"/\1.py",hit["path"])
    if python_sources.get(source_path):
     classification="upstream_dependency";rule_id="generated-bytecode-of-classified-installed-python-source"
   hit["classification"]=classification
   hit["rule_id"]=rule_id
   out.write(json.dumps(hit,ensure_ascii=False)+"\n")
   counts[classification]+=1
   if classification=="UNRESOLVED":unresolved[hit["path"]]+=1
print(json.dumps({"hits_by_class":counts,"unresolved_files":len(unresolved),"top_unresolved_files":unresolved.most_common(20)},default=dict,ensure_ascii=False))
if unresolved:sys.exit(1)
