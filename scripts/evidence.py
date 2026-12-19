"""Step-linked evidence validation and report rendering (stdlib only)."""
import base64, datetime, hashlib, html, os, struct, zlib
from pathlib import Path
UI_TAGS={"ui","browser","desktop","mobile","e2e","visual","gui","web-ui","desktop-gui","agent-desktop","native"}
MAX_IMAGE=12*1024*1024
def ui_case(case):
 return bool({str(t).lower().strip() for t in case.get("tags",[])} & UI_TAGS)
def image_type(path):
 # Check bytes, not file extension. Do not allow executable SVG/HTML.
 size=path.stat().st_size
 if size<20 or size>MAX_IMAGE:return None
 b=path.read_bytes()
 if b.startswith(b"\x89PNG\r\n\x1a\n"):
  pos=8;w=h=0;data=False;end=False
  while pos+12<=len(b):
   n=struct.unpack(">I",b[pos:pos+4])[0];t=b[pos+4:pos+8];stop=pos+12+n
   if stop>len(b):return None
   chunk=b[pos+8:pos+8+n]
   if zlib.crc32(t+chunk)&0xffffffff!=struct.unpack(">I",b[pos+8+n:stop])[0]:return None
   if t==b"IHDR" and n==13:w,h=struct.unpack(">II",chunk[:8])
   if t==b"IDAT":data=True
   if t==b"IEND":end=True;break
   pos=stop
  if w>=16 and h>=16 and data and end:return "image/png"
 if b[:3]==b"\xff\xd8\xff" and b[-2:]==b"\xff\xd9":
  # Read JPEG Start Of Frame dimensions; enough for format sanity, not full decode.
  i=2
  while i+4<len(b):
   if b[i]!=0xff:break
   while i<len(b) and b[i]==0xff:i+=1
   if i>=len(b):break
   marker=b[i];i+=1
   if marker in (0xd8,0xd9) or 0xd0<=marker<=0xd7:continue
   if i+2>len(b):break
   n=struct.unpack(">H",b[i:i+2])[0]
   if n<2 or i+n>len(b):break
   if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf) and n>=8:
    h,w=struct.unpack(">HH",b[i+3:i+7])
    if w>=16 and h>=16:return "image/jpeg"
   if marker==0xda:break
   i+=n
 return None

def manifest(store,cid,paths):
 items=[]
 for x in dict.fromkeys(paths):
  if not isinstance(x,str) or not x.startswith(f"cycles/{cid}/evidence/"):raise ValueError("Evidence must be inside this cycle")
  p=store.path(x,"cycles")
  if not p.stat().st_size:raise ValueError("Evidence file is empty: "+x)
  if p.stat().st_size>25*1024*1024:raise ValueError("Evidence exceeds 25 MiB; save a focused excerpt")
  items.append({"path":x,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"size":p.stat().st_size,"modified_at":datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat(),"mime":image_type(p) or "application/octet-stream"})
 return items

def verify(store,cid,case,status,assertions,paths,require_structure=True):
 if status not in ("passed","failed"):return [],manifest(store,cid,paths)
 if not paths:raise ValueError("Evidence files required")
 items=manifest(store,cid,paths);by={m["path"]:m for m in items}
 if not isinstance(assertions,list) or not assertions:
  raise ValueError("Pass/fail requires structured step assertions")
 expected=set(range(1,len(case["steps"])+1));seen=set();clean=[]
 for a in assertions:
  if not isinstance(a,dict) or type(a.get("step")) is not int or type(a.get("ok")) is not bool or not isinstance(a.get("observed"),str) or not a["observed"].strip():raise ValueError("Invalid assertion")
  step=a["step"]
  if step not in expected or step in seen:raise ValueError("Duplicate or invalid step")
  seen.add(step);refs=a.get("evidence",[])
  if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in by for x in refs):raise ValueError(f"Step {step}: link existing evidence")
  if ui_case(case) and not any(by[x]["mime"] in ("image/png","image/jpeg") for x in refs):raise ValueError(f"Step {step}: valid PNG/JPEG screenshot required for UI tests")
  clean.append({"step":step,"expected":case["steps"][step-1]["expected"],"observed":a["observed"],"ok":a["ok"],"evidence":refs})
 if status=="passed" and (seen!=expected or not all(x["ok"] for x in clean)):raise ValueError("Pass requires evidence for all steps and all assertions true")
 if status=="failed" and not any(not x["ok"] for x in clean):raise ValueError("Fail requires a false assertion")
 return clean,items

def render(store,rows,report_dir,limit=16*1024*1024):
 # Images are self-contained when practical; fallback links are local relative paths.
 esc=lambda x:html.escape(str(x))
 remain=limit; blocks=[]; all_rows=[]
 for row in rows:
  res=row.get("result") or row
  for k in ("initial_failure","candidate_replay"):
   if isinstance(res.get(k),dict):all_rows.append({"case_id":str(row.get("case_id",""))+" ["+k+"]","result":res[k]})
  all_rows.append(row)
 for row in all_rows:
  title=row.get("case_id") or row.get("case",{}).get("id","")
  result=row.get("result") or row
  blocks.append("<section><h3>"+esc(title)+" — "+esc(result.get("status",row.get("state","")))+"</h3>")
  items={x["path"]:x for x in result.get("evidence_manifest",[])}
  for a in result.get("assertions",[]):
   blocks.append("<h4>Step "+esc(a["step"])+(" · PASS" if a["ok"] else " · FAIL")+"</h4><p>Expected: "+esc(a.get("expected",""))+"<br>Observed: "+esc(a["observed"])+"</p>")
   for ref in a.get("evidence",[]):
    item=items.get(ref)
    if not item:blocks.append("<p>Unverified evidence: "+esc(ref)+"</p>");continue
    try:
     p=store.path(ref,"cycles");raw=p.read_bytes()
     if hashlib.sha256(raw).hexdigest()!=item["sha256"]:raise ValueError("Evidence bytes changed")
     if item["mime"] in ("image/png","image/jpeg") and len(raw)*4//3<=remain:
      enc=base64.b64encode(raw).decode();remain-=len(enc);blocks.append('<img loading="lazy" style="max-width:100%;max-height:520px;border:1px solid #ddd" src="data:'+item["mime"]+';base64,'+enc+'" alt="Step evidence screenshot">')
     else:
      from urllib.parse import quote
      rel=quote(os.path.relpath(p,report_dir).replace(os.sep,"/"),safe="/")
      blocks.append('<p><a href="'+esc(rel)+'">Open local evidence file</a></p>')
     blocks.append("<p><small>"+esc(ref)+" · SHA256 "+esc(item["sha256"][:16])+"…</small></p>")
    except (ValueError,OSError) as ex:blocks.append("<p>Evidence missing/changed: "+esc(ref)+" — "+esc(ex)+"</p>")
  if not result.get("assertions"):blocks.append("<p>No verified step assertions recorded for this result.</p>")
  blocks.append("</section>")
 return "".join(blocks)
