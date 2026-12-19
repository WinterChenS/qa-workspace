"""Synthetic PNGs for testing evidence validation only; not actual browser screenshots."""
import json,struct,zlib
from pathlib import Path
def png():
 def chunk(t,b):return struct.pack(">I",len(b))+t+b+struct.pack(">I",zlib.crc32(t+b)&0xffffffff)
 return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",32,32,8,2,0,0,0))+chunk(b"IDAT",zlib.compress((b"\0"+b"\x20\x60\x90"*32)*32))+chunk(b"IEND",b"")
def proof(root,cid,attempt,ok=True,n=2):
 paths=[];assertions=[]
 for i in range(1,n+1):
  rel=f"cycles/{cid}/evidence/{attempt}-step-{i}.png"
  p=Path(root)/".qa"/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(png())
  paths.append(rel);assertions.append({"step":i,"observed":"synthetic fixture observed","ok":ok,"evidence":[rel]})
 return paths,assertions
def proof_args(root,cid,attempt,ok=True,n=2):
 paths,assertions=proof(root,cid,attempt,ok,n)
 f=Path(root)/f"{attempt}.json";f.write_text(json.dumps(assertions))
 return ["--assertions-file",str(f)]+[k for p in paths for k in ("--evidence",p)]
def execution_script(status="passed"):
 return f"""import json,os
from pathlib import Path
c=json.loads(Path(os.environ['QA_CONTEXT_FILE']).read_text())
d=Path(c['evidence_dir'])
assertions=[];evidence=[]
for idx,step in enumerate(c['case']['steps'],1):
 print('QA_PROGRESS '+json.dumps({{'step':idx,'message':'Fixture executing step'}}),flush=True)
 p=d/('step-'+str(idx)+'.png');p.write_bytes({png()!r})
 ref=c['evidence_relative']+'/'+p.name;evidence.append(ref)
 assertions.append({{'step':idx,'observed':'synthetic fixture checked','ok':{status=='passed'},'evidence':[ref]}})
result={{'case_id':c['case']['id'],'status':{status!r},'actual':'fixture verified','failure_kind':'locator' if {status!='passed'} else 'unknown','assertions':assertions,'evidence':evidence}}
Path(c['result_file']).write_text(json.dumps(result))
"""

def approve_plan(root,cli,cid,case_ids):
    criteria=[]
    for case in case_ids:
        ref="AC-01" if case.endswith("001") else "AC-02"
        criteria.append({"id":ref,"description":"fixture criterion "+ref,"impact":3,"likelihood":2,"required":True,"risk_reason":"fixture contract"})
    dims={x:{"disposition":"not_applicable","cases":[],"reason":"scope of synthetic test fixture"} for x in ("positive","negative","boundary","state","permissions","recovery","nonfunctional")}
    dims["positive"]={"disposition":"covered","cases":case_ids,"reason":"fixture verification"}
    plan={"objective":"Fixture QA","scope":"Synthetic test only","build":"fixture-v1","strategy":"fixture","test_data":"synthetic","environment_notes":"local test","out_of_scope":["live application"],"criteria":criteria,"entry_checks":[{"name":"fixture ready","ready":True,"evidence":"fixture setup completed"}],"dimensions":dims}
    file=Path(root)/f"{cid}-plan.json";file.write_text(json.dumps(plan))
    cli("set-plan",cid,str(file));cli("review-plan",cid,"--notes","fixture design reviewed")
