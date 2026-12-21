#!/usr/bin/env python3
# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
"""Inventory case-insensitive inherited brands in names and bytes, including binary strings."""
import argparse, bisect, hashlib, io, json, os, re, sys, tokenize
from pathlib import Path
RX = re.compile(rb"truenas|ixsystems|truecommand|truecloud", re.I)
NAME = re.compile(r"truenas|ixsystems|truecommand|truecloud", re.I)
P = argparse.ArgumentParser()
P.add_argument("root")
P.add_argument("--out", required=True)
P.add_argument("--exclude-git", action="store_true")
P.add_argument("--opaque", action="append", default=[], metavar="RELATIVE_PATH",
               help="Skip bytes of an exact nested container only after its contents are extracted and scanned separately")
a=P.parse_args()
root=Path(a.root)
opaque=set(a.opaque)
seen_opaque=set()
counts={"files":0,"hit_files":0,"content_hits":0,"name_hits":0,"unreadable":0,"symlinks":0,"opaque_containers":0}
with open(a.out,"w") as out:
 def walk_error(error):
  out.write(json.dumps({"path":os.path.relpath(error.filename,root),"kind":"error","error":str(error)})+"\n")
  counts["unreadable"]+=1
 for base, dirs, files in os.walk(root,followlinks=False,onerror=walk_error):
  if a.exclude_git: dirs[:]=[d for d in dirs if d not in {".git", "__pycache__"}]
  links=[d for d in dirs if (Path(base)/d).is_symlink()]
  for name in files+links:
   path=Path(base)/name
   is_link=path.is_symlink()
   if not is_link and not path.is_file(): continue
   rel=str(path.relative_to(root)); counts["files"]+=1; found=False
   for nm in NAME.finditer(rel):
    out.write(json.dumps({"path":rel,"kind":"path","match":nm.group(),"offset":nm.start(),"segment":rel[nm.start():].split("/",1)[0]})+"\n")
    counts["name_hits"]+=1;found=True
   if rel in opaque:
    if is_link: raise SystemExit("Nested container must be a regular file: "+rel)
    seen_opaque.add(rel)
    counts["opaque_containers"]+=1
    if found: counts["hit_files"]+=1
    continue
   if is_link:
    counts["symlinks"]+=1
    try: target=os.readlink(path)
    except OSError as e:
     out.write(json.dumps({"path":rel,"kind":"error","error":str(e)})+"\n")
     counts["unreadable"]+=1;continue
    for m in NAME.finditer(target):
     out.write(json.dumps({"path":rel,"kind":"symlink_target","match":m.group(),"context":target,"sha256":hashlib.sha256(os.fsencode(target)).hexdigest()})+"\n")
     counts["content_hits"]+=1;found=True
    if found: counts["hit_files"]+=1
    continue
   try:
    with path.open("rb") as f:
     data=f.read()
   except (OSError,PermissionError) as e:
    out.write(json.dumps({"path":rel,"kind":"error","error":str(e)})+"\n")
    counts["unreadable"]+=1;continue
   file_sha256=hashlib.sha256(data).hexdigest()
   identifiers=[]
   if path.suffix==".py" and RX.search(data):
    lines=data.splitlines(keepends=True); starts=[0]
    for rawline in lines: starts.append(starts[-1]+len(rawline))
    try:
     for tok in tokenize.tokenize(io.BytesIO(data).readline):
      if tok.type==tokenize.NAME and NAME.search(tok.string):
       row,col=tok.start; endrow,endcol=tok.end
       begin=starts[row-1]+len(lines[row-1].decode("utf-8").rstrip("\r\n")[:col].encode("utf-8"))
       finish=starts[endrow-1]+len(lines[endrow-1].decode("utf-8").rstrip("\r\n")[:endcol].encode("utf-8"))
       identifiers.append((begin,finish))
    except (tokenize.TokenError,SyntaxError,UnicodeError,IndexError): identifiers=[]
   identifier_starts=[span[0] for span in identifiers]
   for m in RX.finditer(data):
    idx=bisect.bisect_right(identifier_starts,m.start())-1
    syntax_kind="python_identifier" if idx>=0 and m.end()<=identifiers[idx][1] else "unclassified"
    before=data.rfind(b"\n",0,m.start())+1
    line=data.count(b"\n",0,m.start())+1
    after=data.find(b"\n",m.end())
    if after < 0: after=len(data)
    line_text=data[before:min(after,before+512)].decode("utf-8","replace")
    left=m.start(); right=m.end()
    while left>0 and re.match(rb"[A-Za-z0-9_.-]",data[left-1:left]): left-=1
    while right<len(data) and re.match(rb"[A-Za-z0-9_.-]",data[right:right+1]): right+=1
    token=data[left:right].decode("ascii","replace")
    snippet=data[max(before,m.start()-72):m.end()+72]
    snippet=re.sub(rb"[\x00-\x08\x0b-\x1f\x7f]",b" ",snippet)
    out.write(json.dumps({"path":rel,"kind":"content","line":line,"offset":m.start(),"match":m.group().decode("ascii"),"sha256":file_sha256,"syntax_kind":syntax_kind,"token":token,"line_text":line_text,"context":snippet.decode("utf-8","replace")})+"\n")
    counts["content_hits"]+=1;found=True
   # UTF-16LE/BE, including binary strings where ASCII-byte search misses the mark.
   for encoding,marker in (("utf16le",b"t\x00r\x00u\x00e\x00n\x00a\x00s\x00"),("utf16be",b"\x00t\x00r\x00u\x00e\x00n\x00a\x00s")):
    codec="utf-16-le" if encoding=="utf16le" else "utf-16-be"
    if not any(brand.encode(codec) in data.lower() for brand in ("truenas","ixsystems","truecommand","truecloud")): continue
    try: decoded=data.decode("utf-16-le" if encoding=="utf16le" else "utf-16-be","ignore")
    except Exception: continue
    for m in re.finditer(r"truenas|ixsystems|truecommand|truecloud",decoded,re.I):
     out.write(json.dumps({"path":rel,"kind":encoding,"sha256":file_sha256,"match":m.group(),"context":decoded[max(0,m.start()-72):m.end()+72]})+"\n")
     counts["content_hits"]+=1;found=True
   if found: counts["hit_files"]+=1
print(json.dumps(counts,sort_keys=True))
if opaque-seen_opaque: raise SystemExit("Nested containers missing from scan: "+", ".join(sorted(opaque-seen_opaque)))
if counts["unreadable"]:sys.exit(2)
