"""Structured ISTQB-inspired test plan, coverage and closure gates."""
from __future__ import annotations
import hashlib,json
from pathlib import Path

SCHEMA="""
CREATE TABLE IF NOT EXISTS plans(
 cycle TEXT PRIMARY KEY REFERENCES cycles(id), body TEXT, state TEXT NOT NULL DEFAULT 'draft',
 review_signature TEXT, reviewer TEXT, review_notes TEXT, reviewed_at TEXT, updated TEXT NOT NULL
);
"""
DIMENSIONS=("positive","negative","boundary","state","permissions","recovery","nonfunctional")
def compact(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def signature(entries):return hashlib.sha256(compact(sorted([(x["case_id"],x["version"],{k:v for k,v in x["case"].items() if k!="script"}) for x in entries],key=lambda x:x[0])).encode()).hexdigest()
def require(v,label):
 if not isinstance(v,str) or not v.strip():raise ValueError(label+" required")
 return v.strip()
def ids(v):
 if not isinstance(v,list) or any(not isinstance(x,str) or not x.strip() for x in v) or len(set(v))!=len(v):raise ValueError("Expected unique string IDs")
 return v
def plan_body(v):
 if not isinstance(v,dict):raise ValueError("Plan object required")
 out={k:require(v.get(k),k) for k in ("objective","scope","build","strategy","test_data","environment_notes")}
 out["out_of_scope"]=v.get("out_of_scope",[])
 if not isinstance(out["out_of_scope"],list) or any(not isinstance(x,str) or not x.strip() for x in out["out_of_scope"]):raise ValueError("out_of_scope must be a string array")
 acs=v.get("criteria")
 if not isinstance(acs,list) or not acs:raise ValueError("Plan needs actual acceptance criteria")
 result=[]
 for a in acs:
  if not isinstance(a,dict):raise ValueError("Criterion must be object")
  id=require(a.get("id"),"criterion id");desc=require(a.get("description"),"criterion description")
  impact=a.get("impact");likelihood=a.get("likelihood");required=a.get("required",True)
  if type(impact) is not int or not 1<=impact<=5 or type(likelihood) is not int or not 1<=likelihood<=5 or type(required) is not bool:raise ValueError("Risk impact/likelihood integers 1–5 and required boolean needed")
  item={"id":id,"description":desc,"impact":impact,"likelihood":likelihood,"risk_score":impact*likelihood,"required":required,"risk_reason":require(a.get("risk_reason"),"risk reason")}
  if not required:item["exclusion_reason"]=require(a.get("exclusion_reason"),"exclusion reason")
  result.append(item)
 if len({a["id"] for a in result})!=len(result) or not any(a["required"] for a in result):raise ValueError("Unique criteria and at least one required criterion needed")
 out["criteria"]=result
 checks=v.get("entry_checks")
 if not isinstance(checks,list) or not checks:raise ValueError("Entry checks required")
 out["entry_checks"]=[]
 for x in checks:
  if not isinstance(x,dict) or type(x.get("ready")) is not bool:raise ValueError("Entry check has invalid readiness")
  out["entry_checks"].append({"name":require(x.get("name"),"entry check"),"ready":x["ready"],"evidence":require(x.get("evidence"),"entry check evidence")})
 dims=v.get("dimensions")
 if not isinstance(dims,dict) or any(k not in dims for k in DIMENSIONS):raise ValueError("All core design dimensions require an explicit decision")
 out["dimensions"]={}
 for k,d in dims.items():
  if not isinstance(d,dict) or d.get("disposition") not in ("covered","not_applicable","deferred"):raise ValueError("Invalid dimension: "+k)
  cs=ids(d.get("cases",[]));reason=require(d.get("reason"),"dimension rationale")
  if d["disposition"]=="covered" and not cs:raise ValueError("Covered dimension needs linked case IDs: "+k)
  out["dimensions"][k]={"disposition":d["disposition"],"cases":cs,"reason":reason}
 out["exit_criteria"]={"required_ac_coverage_percent":100,"required_ac_pass_percent":100,"p0_p1_all_pass":True,"all_in_scope_cases_terminal":True,"open_defects":0,"evidence_integrity":True,"manual_risk_acceptance_for_exceptions":True}
 return out

def entries_rows(c,cid):
 result=[]
 for e in c.execute("SELECT * FROM entries WHERE cycle=? ORDER BY case_id",(cid,)):
  d=dict(e);d["case"]=json.loads(d["snapshot"]);d["assertions"]=json.loads(d["assertions"]);d["evidence_manifest"]=json.loads(d["evidence_manifest"]);result.append(d)
 return result

def coverage(plan,entries):
 if not plan:return {"required_total":0,"covered":0,"passed":0,"coverage_percent":None,"pass_percent":None,"matrix":[],"unknown_refs":[],"design_issues":["No structured test plan"]}
 ids={x["id"] for x in plan["criteria"]};allcases={x["case_id"]:x for x in entries}; matrix=[];issues=[];unknown=[]
 for a in plan["criteria"]:
  related=[e for e in entries if a["id"] in e["case"]["requirements"]]
  matrix.append({**a,"case_ids":[e["case_id"] for e in related],"statuses":{e["case_id"]:e["status"] for e in related},"covered":bool(related),"passed":bool(related) and all(e["status"]=="passed" and bool(e.get("assertions")) for e in related)})
 for e in entries:
  for r in e["case"]["requirements"]:
   if r not in ids:unknown.append({"case":e["case_id"],"criterion":r})
  if not set(t.lower() for t in e["case"].get("tags",[])) & {"ui","browser","desktop","mobile","e2e","visual","gui","web-ui","desktop-gui","agent-desktop","native","api","unit","integration","contract","cli","performance","security","accessibility","manual","system"}:
   issues.append("Case "+e["case_id"]+" needs a test surface/level tag")
 for k,d in plan["dimensions"].items():
  if any(x not in allcases for x in d["cases"]):issues.append("Dimension "+k+" references cases not included")
  if d["disposition"]=="covered" and not d["cases"]:issues.append("Missing case for dimension "+k)
 required=[x for x in matrix if x["required"]];cov=sum(x["covered"] for x in required);passed=sum(x["passed"] for x in required);n=len(required)
 for a in required:
  if not a["covered"]:issues.append("Uncovered required criterion "+a["id"])
 return {"required_total":n,"covered":cov,"passed":passed,"coverage_percent":round(100*cov/n,1) if n else None,"pass_percent":round(100*passed/n,1) if n else None,"matrix":matrix,"unknown_refs":unknown,"design_issues":issues}

def read(c,cid,entries=None):
 row=c.execute("SELECT * FROM plans WHERE cycle=?",(cid,)).fetchone()
 if not row:return {"required":False,"state":"legacy","plan":None,"ready":False,"coverage":coverage(None,[]),"reviewer":None,"review_notes":None}
 d=dict(row);body=json.loads(d["body"]) if d["body"] else None
 entries=entries if entries is not None else entries_rows(c,cid)
 cov=coverage(body,entries);ready=bool(body and d["state"]=="approved" and d["review_signature"]==signature(entries) and not cov["design_issues"] and not cov["unknown_refs"] and all(x["ready"] for x in body["entry_checks"]))
 return {"required":True,"state":("stale" if d["state"]=="approved" and not ready else d["state"]),"plan":body,"ready":ready,"coverage":cov,"reviewer":d["reviewer"],"review_notes":d["review_notes"],"reviewed_at":d["reviewed_at"]}
def gate(c,cid):
 v=read(c,cid)
 if v["required"] and not v["ready"]:raise ValueError("Planning/design gate not approved or changed: set-plan, include cases, review-plan after checking coverage and readiness")
 return v
def set_plan(store,cid,body,actor):
 from qa import now,dump
 import workspace as ws
 # Namespace requirements for explicit modern requirement records.
 with store.conn() as c:bound=ws.scope(c,cid)
 if bound and bound["strict"] and isinstance(body,dict):
  body=dict(body);body["criteria"]=[dict(a,id=ws.namespace(bound["id"],a.get("id"))) for a in body.get("criteria",[])]
 v=plan_body(body)
 with store.tx() as c:
  store.cycle(c,cid,True)
  if active(c,cid):raise ValueError("Wait for active execution before changing plan")
  existing=read(c,cid).get("plan")
  if existing and c.execute("SELECT 1 FROM entries WHERE cycle=? AND attempt>0",(cid,)).fetchone():
   old={x["id"]:x["description"] for x in existing["criteria"]};new={x["id"]:x["description"] for x in v["criteria"]}
   if existing["build"]!=v["build"] or any(k not in new or new[k]!=desc for k,desc in old.items()):
    raise ValueError("Build/accepted criterion changed after execution; start a new cycle, preserve historical evidence")
  c.execute("INSERT OR REPLACE INTO plans(cycle,body,state,updated) VALUES(?,?,'draft',?)",(cid,dump(v),now()))
  store.log(c,cid,None,actor,"plan-saved",{"plan":v})
 return store.view(cid)
def active(c,cid):
 if c.execute("SELECT 1 FROM entries WHERE cycle=? AND status='running'",(cid,)).fetchone():return True
 return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone() and c.execute("SELECT 1 FROM jobs WHERE cycle=? AND state IN ('queued','running')",(cid,)).fetchone())
def review(store,cid,notes,actor):
 from qa import now
 require(notes,"Review evidence and rationale")
 with store.tx() as c:
  store.cycle(c,cid,True)
  if active(c,cid):raise ValueError("Cannot approve during active execution")
  e=entries_rows(c,cid);v=read(c,cid,e);p=v["plan"]
  if not p:raise ValueError("Create plan first")
  cv=v["coverage"]
  if cv["design_issues"] or cv["unknown_refs"]:raise ValueError("Coverage/design gaps: "+compact({"issues":cv["design_issues"],"unknown":cv["unknown_refs"]}))
  if not all(x["ready"] for x in p["entry_checks"]):raise ValueError("Entry criteria not all ready")
  c.execute("UPDATE plans SET state='approved',review_signature=?,reviewer=?,review_notes=?,reviewed_at=?,updated=? WHERE cycle=?",(signature(e),actor,notes,now(),now(),cid))
  store.log(c,cid,None,actor,"plan-reviewed",{"notes":notes,"criteria":cv["required_total"],"covered":cv["covered"]})
 return store.view(cid)
def clone(store,old,new):
 """Closed-cycle regression inherits approved plan only if definitions still match."""
 from qa import now,dump
 with store.tx() as c:
  oldv=read(c,old);new_entries=entries_rows(c,new)
  if not oldv["plan"]:return False
  import workspace as ws
  p=oldv["plan"];oldscope=ws.scope(c,old);newscope=ws.scope(c,new);same=oldv["ready"] and oldscope and newscope and oldscope["revision"]==newscope["revision"] and signature(entries_rows(c,old))==signature(new_entries)
  c.execute("INSERT OR REPLACE INTO plans(cycle,body,state,review_signature,reviewer,review_notes,reviewed_at,updated) VALUES(?,?,?,?,?,?,?,?)",
            (new,dump(p),"approved" if same else "draft",signature(new_entries) if same else None,"inherited" if same else None,"Inherited unchanged reviewed design from "+old if same else None,now() if same else None,now()))
  store.log(c,new,None,"runner","plan-inherited",{"source":old,"unchanged":same})
 return same
def exit_issues(store,c,cid):
 from evidence import image_type
 e=entries_rows(c,cid);v=read(c,cid,e);issues=[]
 if not v["ready"]:issues.append("No approved current structured plan")
 if v["coverage"]["pass_percent"]!=100:issues.append("Required acceptance criteria not all passed")
 if v["coverage"]["unknown_refs"]:issues.append("Unmapped requirement references")
 p=v.get("plan")
 if p:
  for k,d in p["dimensions"].items():
   if d["disposition"]=="deferred":issues.append("Deferred coverage dimension: "+k+" — "+d["reason"])
 for item in e:
  if item["status"]!="passed":issues.append(item["case_id"]+" not passed ("+item["status"]+")")
  elif not item["assertions"] or not item["evidence_manifest"]:issues.append(item["case_id"]+" lacks verified evidence (legacy or incomplete)")
  else:
   for m in item["evidence_manifest"]:
    try:
     path=store.path(m["path"],"cycles")
     if hashlib.sha256(path.read_bytes()).hexdigest()!=m["sha256"]:raise ValueError("hash mismatch")
    except (OSError,ValueError):issues.append(item["case_id"]+" evidence missing/changed: "+m["path"])
 for d in c.execute("SELECT id,state FROM defects WHERE cycle=?",(cid,)):
  if d["state"]!="resolved":issues.append("Defect #"+str(d["id"])+" is "+d["state"])
 return issues
