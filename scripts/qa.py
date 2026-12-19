#!/usr/bin/env python3
"""Local QA lifecycle. Python 3.10+, standard library only."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import threading
import time
from evidence import verify, render, image_type
import plan as testplan
import workspace as ws
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = Path(__file__).resolve().parents[1]
STATES = ("pending", "running", "passed", "failed", "blocked", "skipped", "retest")
TERMINAL = ("passed", "failed", "blocked", "skipped")
TRANSITIONS = {"pending": {"running", "blocked", "skipped"}, "running": set(TERMINAL),
               "passed": {"retest"}, "failed": {"retest"}, "blocked": {"retest"}, "skipped": {"retest"}, "retest": {"running", "blocked", "skipped"}}
PRIORITIES = ("P0", "P1", "P2", "P3")
PROGRESS_SCHEMA="""CREATE TABLE IF NOT EXISTS progress_events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, cycle TEXT, case_id TEXT, step INTEGER, phase TEXT NOT NULL, actor TEXT NOT NULL, message TEXT NOT NULL, requirement_id TEXT);"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, body TEXT NOT NULL, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cycles(id TEXT PRIMARY KEY, title TEXT NOT NULL, requirement TEXT NOT NULL,
  target TEXT NOT NULL, environment TEXT NOT NULL, phase TEXT NOT NULL, created TEXT NOT NULL, closed TEXT);
CREATE TABLE IF NOT EXISTS entries(cycle TEXT NOT NULL REFERENCES cycles(id), case_id TEXT NOT NULL REFERENCES cases(id),
  snapshot TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', attempt INTEGER NOT NULL DEFAULT 0,
  actual TEXT NOT NULL DEFAULT '', evidence TEXT NOT NULL DEFAULT '[]', updated TEXT NOT NULL, assertions TEXT NOT NULL DEFAULT '[]', evidence_manifest TEXT NOT NULL DEFAULT '[]',
  PRIMARY KEY(cycle,case_id));
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, cycle TEXT NOT NULL,
  case_id TEXT, at TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS defects(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle TEXT NOT NULL, case_id TEXT NOT NULL,
  title TEXT NOT NULL, detail TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open', created TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'untriaged', category TEXT NOT NULL DEFAULT 'unknown', triage_notes TEXT NOT NULL DEFAULT '');
"""
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
def dump(v): return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
def pretty(v): return json.dumps(v, ensure_ascii=False, indent=2)
def err(msg): raise ValueError(msg)
def ident(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",v) or v in (".",".."): err("Invalid ID")
    return v
def required(v,name,maxlen=20000):
    if not isinstance(v,str) or not v.strip() or len(v)>maxlen: err(f"{name} required (max {maxlen})")
    return v.strip()
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def atomic(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp=path.with_name(path.name+"."+secrets.token_hex(6)+".tmp")
    try:
        temp.write_text(body,encoding="utf-8"); os.replace(temp,path)
    finally: temp.unlink(missing_ok=True)

class Store:
    def __init__(self, project):
        self.project=Path(project).expanduser().resolve()
        if not self.project.is_dir(): err("Project directory does not exist")
        self.root=self.project/".qa"
        if self.root.is_symlink(): err(".qa must not be a symlink")
        self.db=self.root/"workspace.sqlite3"
    def init(self):
        for d in ("scripts","fixtures","cycles"):
            p=self.root/d
            if not p.resolve().is_relative_to(self.root.resolve()): err("Unsafe workspace path")
            p.mkdir(parents=True,exist_ok=True)
        with self.conn(True) as c: c.executescript(SCHEMA+testplan.SCHEMA+PROGRESS_SCHEMA+ws.SCHEMA)
        meta=ws.register_project(self.project)
        p=self.root/".gitignore"
        if not p.exists(): atomic(p,"workspace.sqlite3*\ncycles/*/evidence/\nfixtures/private/\n")
        return {"workspace":str(self.root),"database":str(self.db),"project":meta}
    @contextmanager
    def conn(self,init=False):
        if not init and not self.db.is_file(): err("Run init first")
        if self.db.is_symlink(): err("Database must not be a symlink")
        c=sqlite3.connect(self.db,timeout=15,isolation_level=None)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=15000")
        try:
            cols={r[1] for r in c.execute("PRAGMA table_info(entries)")}
            if cols:
                c.executescript(testplan.SCHEMA+PROGRESS_SCHEMA+ws.SCHEMA)
                if not "requirement_id" in {r[1] for r in c.execute("PRAGMA table_info(progress_events)")}:
                    try:c.execute("ALTER TABLE progress_events ADD COLUMN requirement_id TEXT")
                    except sqlite3.OperationalError as ex:
                        if "duplicate column" not in str(ex):raise
                if c.execute("SELECT 1 FROM cycles WHERE id NOT IN (SELECT cycle FROM cycle_requirements) LIMIT 1").fetchone():ws.migrate(c)
                if c.execute("SELECT 1 FROM requirements WHERE id NOT IN (SELECT requirement_id FROM requirement_revisions) LIMIT 1").fetchone() or c.execute("SELECT 1 FROM cycles WHERE id NOT IN (SELECT cycle FROM cycle_revisions) LIMIT 1").fetchone() or c.execute("SELECT 1 FROM requirement_cases WHERE NOT EXISTS (SELECT 1 FROM requirement_case_revisions rv WHERE rv.requirement_id=requirement_cases.requirement_id AND rv.case_id=requirement_cases.case_id AND rv.criterion=requirement_cases.criterion) LIMIT 1").fetchone():ws.migrate_revisions(c)
            if cols:
                for col in ("assertions","evidence_manifest"):
                    if col not in cols:
                        try:c.execute("ALTER TABLE entries ADD COLUMN "+col+" TEXT NOT NULL DEFAULT '[]'")
                        except sqlite3.OperationalError as ex:
                            if "duplicate column" not in str(ex):raise
            dc={r[1] for r in c.execute("PRAGMA table_info(defects)")}
            if dc:
                for col,default in (("severity","untriaged"),("category","unknown"),("triage_notes","")):
                    if col not in dc:
                        try:c.execute("ALTER TABLE defects ADD COLUMN "+col+" TEXT NOT NULL DEFAULT '"+default+"'")
                        except sqlite3.OperationalError as ex:
                            if "duplicate column" not in str(ex):raise
            yield c
        finally: c.close()
    @contextmanager
    def tx(self):
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try: yield c; c.commit()
            except BaseException: c.rollback(); raise
    def log(self,c,cycle,case,actor,event,data):
        c.execute("INSERT INTO events(cycle,case_id,at,actor,event,data) VALUES(?,?,?,?,?,?)",
                  (cycle,case,now(),actor,event,dump(data)))
        phase={"created":"intake","included":"design","plan-saved":"planning","plan-reviewed":"review","status":"execution","closed":"completion","defect":"triage","defect-triage":"triage","script-linked":"automation"}.get(event)
        if phase:
            msg=event+(" "+case if case else "")
            if event=="status":msg=case+" → "+data.get("to","")
            self._progress(c,phase,msg,actor,cycle,case,None)
    def _progress(self,c,phase,message,actor,cycle=None,case=None,step=None,rid=None):
        if cycle:
            binding=ws.scope(c,cycle)
            if binding:
                if rid and rid!=binding["id"]:err("Progress scope mismatch")
                rid=binding["id"]
        c.execute("INSERT INTO progress_events(at,cycle,case_id,step,phase,actor,message,requirement_id) VALUES(?,?,?,?,?,?,?,?)",
                  (now(),cycle,case,step,required(phase,"phase",80),required(actor,"actor",80),required(message,"message",1500),rid))
    def progress(self,phase,message,actor="agent",cycle=None,case=None,step=None,rid=None):
        if step is not None and (type(step) is not int or step<1):err("Step must be positive integer")
        with self.tx() as c:
            if cycle:self.cycle(c,cycle)
            self._progress(c,phase,message,actor,cycle,case,step,rid)
        return {"phase":phase,"message":message,"case":case,"step":step}
    def live(self,cid=None,rid=None):
        with self.conn() as c:
            if rid:
                rows=c.execute("SELECT * FROM progress_events WHERE (requirement_id=? OR cycle IN (SELECT cycle FROM cycle_requirements WHERE requirement_id=?)) AND (? IS NULL OR cycle=? OR cycle IS NULL) ORDER BY seq DESC LIMIT 80",(rid,rid,cid,cid))
            elif cid: rows=c.execute("SELECT * FROM progress_events WHERE cycle=? ORDER BY seq DESC LIMIT 80",(cid,))
            else:rows=c.execute("SELECT * FROM progress_events ORDER BY seq DESC LIMIT 80")
            return [dict(x) for x in rows]
    def cycle(self,c,cid,modifiable=False):
        row=c.execute("SELECT * FROM cycles WHERE id=?",(ident(cid),)).fetchone()
        if not row: err("Cycle not found")
        if modifiable and row["phase"]=="closed": err("Cycle is closed; create a new cycle")
        return row
    def path(self,relative,kind=None,exists=True):
        if not isinstance(relative,str) or not relative or "\\" in relative: err("Use a project .qa relative path with forward slashes")
        p=Path(relative)
        if p.is_absolute() or ".." in p.parts or (kind and (not p.parts or p.parts[0]!=kind)): err("Unsafe path")
        resolved=(self.root/p).resolve()
        if not resolved.is_relative_to(self.root.resolve()): err("Path escapes workspace")
        if exists and not resolved.is_file(): err(f"File not found: {relative}")
        return resolved
    def validate_case(self,obj):
        if not isinstance(obj,dict): err("Case must be an object")
        v={k:obj.get(k) for k in ("id","title","module","priority","requirements","preconditions","steps","tags","script")}
        v["id"]=ident(v["id"])
        for k in ("title","module"): v[k]=required(v[k],k,500)
        if v["priority"] not in PRIORITIES: err("Invalid priority")
        for k in ("requirements","preconditions","tags"):
            a=v[k] or []
            if not isinstance(a,list) or any(not isinstance(x,str) or not x.strip() for x in a): err(f"Invalid {k}")
            v[k]=a
        if not v["requirements"]: err("At least one requirement/AC reference is required")
        if not isinstance(v["steps"],list) or not v["steps"]: err("At least one test step is required")
        v["steps"]=[{"action":required(s.get("action"),"action"),"expected":required(s.get("expected"),"expected")} for s in v["steps"] if isinstance(s,dict)]
        if len(v["steps"])!=len(obj["steps"]): err("Invalid step")
        if v["script"]: self.path(v["script"],"scripts")
        else: v["script"]=None
        return v
    def put_cases(self,objects):
        if not isinstance(objects,list) or not objects: err("Expected a nonempty JSON array")
        vals=[self.validate_case(x) for x in objects]
        if len({v["id"] for v in vals}) != len(vals): err("Duplicate case IDs in input")
        result=[]
        with self.tx() as c:
            for v in vals:
                row=c.execute("SELECT * FROM cases WHERE id=?",(v["id"],)).fetchone()
                version=1 if row is None else row["version"]+(row["body"]!=dump(v))
                c.execute("INSERT INTO cases VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,version=excluded.version",(v["id"],dump(v),version))
                result.append({"id":v["id"],"version":version})
        return result
    def create(self,cid,title,requirement,target,environment,actor,rid=None):
        ident(cid); title=required(title,"title")
        if rid:
            req=ws.requirement(self,rid)
            if requirement and requirement.strip()!=req["body"].strip():err("Cycle requirement text differs from persisted requirement; create a separate requirement revision")
            requirement=req["body"]
        requirement=required(requirement,"requirement",100000)
        folder=self.root/"cycles"/cid
        if not (folder/"evidence").resolve().is_relative_to(self.root.resolve()): err("Unsafe cycle path")
        target=required(target,"target"); environment=required(environment,"environment")
        with self.tx() as c:
            c.execute("INSERT INTO cycles VALUES(?,?,?,?,?,?,?,NULL)",(cid,title,requirement,target,environment,"planning",now()))
            c.execute("INSERT INTO plans(cycle,state,updated) VALUES(?,'draft',?)",(cid,now()))
            if rid is None:
                rid=cid
                if c.execute("SELECT 1 FROM requirements WHERE id=?",(rid,)).fetchone():err("Requirement ID already exists; specify --requirement-id")
                c.execute("INSERT INTO requirements VALUES(?,?,?,'legacy-cycle',?,?,0)",(rid,title,requirement,now(),now()))
                c.execute("INSERT INTO requirement_revisions VALUES(?,1,?,?,?,?)",(rid,title,requirement,"legacy-cycle",now()))
            c.execute("INSERT INTO cycle_requirements VALUES(?,?)",(cid,rid))
            rev=c.execute("SELECT COALESCE(MAX(revision),1) FROM requirement_revisions WHERE requirement_id=?",(rid,)).fetchone()[0]
            c.execute("INSERT INTO cycle_revisions VALUES(?,?)",(cid,rev))
            self.log(c,cid,None,actor,"created",{"target":target,"environment":environment})
        (self.root/"cycles"/cid/"evidence").mkdir(parents=True,exist_ok=True)
        return {"id":cid,"requirement_id":rid}
    def include(self,cid,ids,actor):
        if not isinstance(ids,list) or not ids: err("Nonempty case ID array required")
        with self.tx() as c:
            self.cycle(c,cid,True)
            if testplan.active(c,cid): err("Wait for active execution before changing case scope")
            bound=ws.scope(c,cid)
            for case in ids:
                row=c.execute("SELECT * FROM cases WHERE id=?",(ident(case),)).fetchone()
                if not row: err(f"Unknown case {case}")
                snap=json.loads(row["body"])
                if bound and bound["strict"]:
                    refs=[r["criterion"] for r in c.execute("SELECT criterion FROM requirement_case_revisions WHERE requirement_id=? AND revision=? AND case_id=? ORDER BY criterion",(bound["id"],bound["revision"],case))]
                    if not refs:err("Case not linked to this requirement: "+case+"; use link-case or scoped import")
                    snap["requirements"]=refs
                cursor=c.execute("INSERT OR IGNORE INTO entries(cycle,case_id,snapshot,version,updated) VALUES(?,?,?,?,?)",(cid,case,dump(snap),row["version"],now()))
                if cursor.rowcount: self.log(c,cid,case,actor,"included",{"version":row["version"]})
        return self.view(cid)
    def link_script(self,cid,case,script,actor):
        self.path(script,"scripts")
        with self.tx() as c:
            self.cycle(c,cid,True)
            row=c.execute("SELECT * FROM entries WHERE cycle=? AND case_id=?",(cid,ident(case))).fetchone()
            if not row: err("Case not in cycle")
            if row["status"] not in ("pending","retest"): err("Link scripts before running or during retest")
            snap=json.loads(row["snapshot"]); snap["script"]=script
            lib=c.execute("SELECT * FROM cases WHERE id=?",(case,)).fetchone()
            body=json.loads(lib["body"])
            body["script"]=script
            version=lib["version"]+(lib["body"]!=dump(body))
            c.execute("UPDATE cases SET body=?,version=? WHERE id=?",(dump(body),version,case))
            # Only link the script to the original cycle definition, never replace its expectations.
            c.execute("UPDATE entries SET snapshot=?,updated=? WHERE cycle=? AND case_id=?",(dump(snap),now(),cid,case))
            self.log(c,cid,case,actor,"script-linked",{"script":script,"library_version":version})
        return self.view(cid)
    def change(self,cid,case,status,actual,evidence,actor,expected_attempt=None,assertions=None):
        if status not in STATES: err("Invalid result status")
        if not isinstance(actual,str) or len(actual)>50000: err("Invalid actual result")
        if not isinstance(evidence,list) or len(evidence)>30: err("Evidence must be an array of up to 30 paths")
        for p in evidence:
            if not isinstance(p,str) or not p.startswith(f"cycles/{cid}/evidence/"): err("Evidence must be inside this cycle's evidence folder")
            self.path(p,"cycles")
        if status in ("passed","failed") and (not actual.strip() or not evidence): err("Pass/fail requires actual result and existing evidence")
        if status in ("blocked","skipped","retest") and not actual.strip(): err("Reason required")
        with self.tx() as c:
            self.cycle(c,cid,True)
            row=c.execute("SELECT * FROM entries WHERE cycle=? AND case_id=?",(cid,ident(case))).fetchone()
            if not row: err("Case not in cycle")
            if expected_attempt is not None and row["attempt"]!=expected_attempt: err("Stale attempt; refresh")
            if status not in TRANSITIONS[row["status"]]: err(f"Invalid transition {row['status']} → {status}")
            if status=="running": testplan.gate(c,cid)
            attempt=row["attempt"]+(status=="running")
            checked,files=verify(self,cid,json.loads(row["snapshot"]),status,assertions or [],evidence)
            if status in ("passed","failed"):
                prior=set()
                for old in c.execute("SELECT data FROM events WHERE cycle=? AND case_id=? AND event='status'",(cid,case)):
                    v=json.loads(old["data"])
                    if v.get("attempt")!=attempt and v.get("to") in ("passed","failed"):prior.update(v.get("evidence",[]))
                if prior.intersection(evidence): err("Evidence path reused from a different attempt; capture fresh evidence")
                started=dt.datetime.fromisoformat(row["updated"])
                for f in files:
                    if f["mime"] in ("image/png","image/jpeg") and dt.datetime.fromisoformat(f["modified_at"]) < started-dt.timedelta(seconds=5):
                        err("Screenshot predates this attempt; capture fresh evidence: "+f["path"])
            c.execute("UPDATE entries SET status=?,attempt=?,actual=?,evidence=?,updated=?,assertions=?,evidence_manifest=? WHERE cycle=? AND case_id=?",
                      (status,attempt,actual,dump(evidence),now(),dump(checked),dump(files),cid,case))
            self.log(c,cid,case,actor,"status",{"from":row["status"],"to":status,"attempt":attempt,"actual":actual,"evidence":evidence,"assertions":checked,"evidence_manifest":files})
            if status=="running": c.execute("UPDATE cycles SET phase='executing' WHERE id=?",(cid,))
            if status=="failed":
                prior_defect=c.execute("SELECT id FROM defects WHERE cycle=? AND case_id=? AND detail=? AND state='open'",(cid,case,actual)).fetchone()
                if prior_defect:self.log(c,cid,case,actor,"defect-reproduced",{"id":prior_defect["id"],"attempt":attempt,"evidence":evidence})
                else:c.execute("INSERT INTO defects(cycle,case_id,title,detail,created) VALUES(?,?,?,?,?)",(cid,case,json.loads(row["snapshot"])["title"],actual,now()))
        return self.view(cid)
    def triage_defect(self,cid,did,severity,category,notes,actor):
        if severity not in ("critical","high","medium","low") or category not in ("product","automation","environment","requirements","unknown"):err("Invalid severity or category")
        notes=required(notes,"Triage/reproduction/root cause notes")
        with self.tx() as c:
            self.cycle(c,cid,True)
            row=c.execute("SELECT * FROM defects WHERE id=? AND cycle=?",(did,cid)).fetchone()
            if not row:err("Defect not found")
            c.execute("UPDATE defects SET severity=?,category=?,triage_notes=? WHERE id=?",(severity,category,notes,did))
            self.log(c,cid,row["case_id"],actor,"defect-triage",{"id":did,"severity":severity,"category":category,"notes":notes})
        return self.view(cid)
    def defect(self,cid,did,state,detail,actor):
        if state not in ("open","resolved","waived"): err("Bad defect state")
        detail=required(detail,"resolution reason")
        with self.tx() as c:
            self.cycle(c,cid,True)
            row=c.execute("SELECT * FROM defects WHERE id=? AND cycle=?",(did,cid)).fetchone()
            if not row: err("Defect not found")
            if state=="resolved":
                if row["severity"]=="untriaged":err("Triage severity and category before resolution")
                e=c.execute("SELECT status FROM entries WHERE cycle=? AND case_id=?",(cid,row["case_id"])).fetchone()
                if e["status"]!="passed": err("Resolve only after successful retest")
            c.execute("UPDATE defects SET state=? WHERE id=?",(state,did))
            self.log(c,cid,row["case_id"],actor,"defect",{"id":did,"state":state,"reason":detail})
        return self.view(cid)
    def list_cycles(self,rid=None):
        with self.conn() as c:return [dict(r) for r in c.execute("SELECT cycles.*,m.requirement_id,COALESCE(cr.revision,1) AS requirement_revision FROM cycles JOIN cycle_requirements m ON m.cycle=cycles.id LEFT JOIN cycle_revisions cr ON cr.cycle=cycles.id WHERE (? IS NULL OR m.requirement_id=?) ORDER BY created DESC,id",(rid,rid))]
    def library(self):
        with self.conn() as c: return [dict(json.loads(r["body"]),version=r["version"]) for r in c.execute("SELECT * FROM cases ORDER BY id")]
    def view(self,cid):
        with self.conn() as c:
            c.execute("BEGIN")
            cycle=dict(self.cycle(c,cid));binding=ws.scope(c,cid);cycle["requirement_id"]=binding["id"] if binding else cid;cycle["requirement_revision"]=binding.get("revision",1) if binding else 1
            entries=[]
            for r in c.execute("SELECT * FROM entries WHERE cycle=? ORDER BY case_id",(cid,)):
                d=dict(r); d["case"]=json.loads(d.pop("snapshot")); d["evidence"]=json.loads(d["evidence"]); d["assertions"]=json.loads(d["assertions"]);d["evidence_manifest"]=json.loads(d["evidence_manifest"]); entries.append(d)
            events=[]
            for r in c.execute("SELECT * FROM events WHERE cycle=? ORDER BY seq",(cid,)):
                d=dict(r); d["data"]=json.loads(d["data"]); events.append(d)
            defects=[dict(r) for r in c.execute("SELECT * FROM defects WHERE cycle=? ORDER BY id",(cid,))]
            plan_view=testplan.read(c,cid,entries)
        counts={s:sum(e["status"]==s for e in entries) for s in STATES}
        return {"cycle":cycle,"project":ws.read_project(self.project),"requirement":binding,"entries":entries,"counts":counts,"defects":defects,"events":events,"plan":plan_view}
    def close(self,cid,actor,reason=None):
        with self.tx() as c:
            self.cycle(c,cid,True)
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone() and c.execute("SELECT 1 FROM jobs WHERE cycle=? AND state IN ('queued','running')",(cid,)).fetchone(): err("Automated jobs are still active")
            rows=c.execute("SELECT * FROM entries WHERE cycle=?",(cid,)).fetchall()
            if not rows or any(r["status"] not in TERMINAL for r in rows): err("All cases must reach terminal states before closing")
            issues=testplan.exit_issues(self,c,cid)
            if issues and not reason: err("Closure gate not satisfied: "+ "; ".join(issues)+"; obtain explicit accepted-risk reason or resolve")
            if reason:required(reason,"risk acceptance")
            c.execute("UPDATE cycles SET phase='closed',closed=? WHERE id=?",(now(),cid))
            self.log(c,cid,None,actor,"closed",{"risk_acceptance":reason or None,"outcome":"passed" if not issues else "residual-risk","exit_issues":issues})
        return self.report(cid)
    def report(self,cid):
        v=self.view(cid)
        with self.conn() as c:v["exit_issues"]=testplan.exit_issues(self,c,cid)
        folder=self.root/"cycles"/cid
        if not folder.resolve().is_relative_to(self.root.resolve()): err("Unsafe cycle folder")
        atomic(folder/"report.json",pretty(v)+"\n")
        lines=[f"# {v['cycle']['title']} — {cid}","",f"Project: {v['project']['name']} ({v['project']['id']}) | Requirement: {v['cycle']['requirement_id']} v{v['cycle']['requirement_revision']}",f"Phase: {v['cycle']['phase']}",f"Target: {v['cycle']['target']} ({v['cycle']['environment']})","", "## Status totals"]
        lines += [f"- {k}: {n}" for k,n in v["counts"].items()]
        p=v["plan"];cov=p["coverage"]
        lines += ["","## Test plan and coverage",f"Plan: {p['state']}; reviewer: {p['reviewer']}",f"Required criteria: {cov['required_total']}; covered: {cov['covered']} ({cov['coverage_percent']}%); passed: {cov['passed']} ({cov['pass_percent']}%)"]
        if p["plan"]:
            lines += [f"Build: {p['plan']['build']}",f"Strategy: {p['plan']['strategy']}"]
            for a in cov["matrix"]:lines += [f"- {a['id']} risk {a['risk_score']}: {a['description']} → {', '.join(a['case_ids']) or 'UNTESTED'} → {'PASS' if a['passed'] else 'NOT PASS'}"]
        lines+=["","## Exit gate"]+[f"- {x}" for x in v["exit_issues"]]
        if not v["exit_issues"]:lines.append("- All defined gates satisfied (not production release authorization)")
        lines += ["","## Traceability"]
        for e in v["entries"]:
            lines += [f"### {e['case_id']} v{e['version']} — {e['status']}",f"Requirements: {', '.join(e['case']['requirements'])}",f"Script: {e['case']['script'] or 'none (agent/manual)'}",f"Actual: {e['actual'] or 'not recorded'}",f"Evidence: {', '.join(e['evidence']) or 'none'}",""]
        lines += ["## Defects"]+[f"- #{d['id']} {d['case_id']} [{d['state']}; {d['severity']}; {d['category']}]: {d['detail']} | triage: {d['triage_notes'] or 'not triaged'}" for d in v["defects"]]
        lines += ["","## Closure and exceptions"]+[f"- {e['at']} {e['actor']}: {dump(e['data'])}" for e in v["events"] if e["event"] in ("closed","defect")]
        for e in v["entries"]:
            lines+=["","## Step evidence: "+e["case_id"]]
            for a in e["assertions"]:
                lines+=["- Step "+str(a["step"])+" ("+("PASS" if a["ok"] else "FAIL")+") expected: "+a["expected"]+" | observed: "+a["observed"]]
                lines+=["  - "+x for x in a["evidence"]]
        atomic(folder/"report.md","\n".join(lines)+"\n")
        import html
        atomic(folder/"report.html",'<!doctype html><meta charset="utf-8"><title>QA evidence report</title><style>body{font:15px system-ui;margin:32px;color:#182333}pre{white-space:pre-wrap}section{border-top:1px solid #ddd;padding:12px}</style><h1>'+html.escape(v["cycle"]["title"])+'</h1><pre>'+html.escape("\n".join(lines))+'</pre>'+render(self,v["entries"],folder))
        return {"report_json":str(folder/"report.json"),"report_md":str(folder/"report.md"),"report_html":str(folder/"report.html"),"counts":v["counts"],"phase":v["cycle"]["phase"]}
    def export_cases(self):
        data=self.library()
        p=self.root/"cases.json"
        atomic(p,pretty([{k:v for k,v in x.items() if k!="version"} for x in data])+"\n")
        return {"file":str(p),"count":len(data)}

def serve(store,port,restricted=None,session_id=None):
    from runner import Runner
    runner=Runner(store,restricted,session_id); stop=threading.Event()
    worker=threading.Thread(target=runner.worker,args=(stop,),daemon=True)
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def valid(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}": err("Loopback Host required")
        def respond(self,status,body,ctype="application/json; charset=utf-8"):
            self.send_response(status); self.send_header("Content-Type",ctype)
            self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        def output(self,body,status=200): self.respond(status,dump(body).encode("utf-8"))
        def auth(self):
            self.valid()
            if not secrets.compare_digest(self.headers.get("X-QA-Token",""),token): err("Invalid local session token")
        def do_GET(self):
            from urllib.parse import urlparse,parse_qs
            try:
                self.valid(); u=urlparse(self.path); params=parse_qs(u.query)
                if u.path in ("/i18n.js","/theme.css"):
                    fname=u.path[1:];s=(BASE/"assets"/"shared"/fname).read_bytes()
                    self.respond(200,s,("application/javascript" if fname.endswith(".js") else "text/css")+"; charset=utf-8");return
                if u.path in ("/","/index.html","/app.js","/style.css"):
                    fname="index.html" if u.path in ("/","/index.html") else u.path[1:]
                    s=(BASE/"assets"/"dashboard"/fname).read_text(encoding="utf-8")
                    if fname=="index.html": s=s.replace("__QA_TOKEN__",token)
                    ctype={"index.html":"text/html","app.js":"application/javascript","style.css":"text/css"}[fname]
                    self.respond(200,s.encode("utf-8"),ctype+"; charset=utf-8"); return
                if u.path=="/health":
                    self.output({"project_id":ws.read_project(store.project)["id"],"requirement_id":restricted});return
                self.auth()
                requested=params.get("requirement",[None])[0]
                if restricted and requested and requested!=restricted:err("Dashboard is scoped to another requirement")
                req=restricted or requested
                if req:ws.requirement(store,req)
                if u.path=="/api/events":
                    # SQLite data_version detects commits by CLI, dashboard, or worker.
                    self.send_response(200);self.send_header("Content-Type","text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control","no-cache, no-transform");self.send_header("X-Accel-Buffering","no");self.send_header("Connection","close");self.end_headers()
                    with store.conn() as c:
                        last=None;deadline=time.monotonic()+55;beat=0
                        while time.monotonic()<deadline and not stop.is_set():
                            version=c.execute("PRAGMA data_version").fetchone()[0]
                            if version!=last:
                                self.wfile.write(b"event: update\ndata: {}\n\n");self.wfile.flush();last=version;beat=time.monotonic()
                            elif time.monotonic()-beat>10:
                                self.wfile.write(b": heartbeat\n\n");self.wfile.flush();beat=time.monotonic()
                            time.sleep(.25)
                    return
                if u.path=="/api/context":self.output({"project":ws.read_project(store.project),"restricted_requirement":restricted})
                elif u.path=="/api/projects":
                    self.output(ws.list_projects() if not restricted else [ws.read_project(store.project)])
                elif u.path=="/api/requirements":self.output(ws.requirements(store,restricted))
                elif u.path=="/api/progress":
                    cid=params.get("cycle",[None])[0]
                    if cid:ws.cycle_allowed(store,cid,req)
                    self.output(store.live(cid,req))
                elif u.path=="/api/cycles": self.output(store.list_cycles(req))
                elif u.path=="/api/cases":
                    values=store.library()
                    if req and ws.requirement(store,req)["strict"]:
                        linked={x["case_id"] for x in ws.links(store,req)};values=[x for x in values if x["id"] in linked]
                    self.output(values)
                elif u.path=="/api/cycle":
                    cid=params.get("id",[""])[0];ws.cycle_allowed(store,cid,req);v=store.view(cid)
                    v["assets"]=[a for a in runner.assets() if a["case_id"] in {e["case_id"] for e in v["entries"]}];v["jobs"]=runner.jobs(cid);v["batches"]=runner.batches(cid)
                    cfg=runner.config();v["adapter"]=cfg["adapter"] if cfg else None
                    self.output(v)
                elif u.path=="/api/assets":
                    av=runner.assets()
                    if req and ws.requirement(store,req)["strict"]:
                        ids={x["case_id"] for x in ws.links(store,req)};av=[x for x in av if x["case_id"] in ids]
                    self.output(av)
                elif u.path=="/api/asset-history":
                    case=params.get("case",[""])[0]
                    if req and ws.requirement(store,req)["strict"]:ws.asset_allowed(store,case,req)
                    self.output(runner.asset_history(case))
                elif u.path=="/api/batch-report":
                    bid=params.get("id",[""])[0]
                    with store.conn() as c:b=c.execute("SELECT cycle FROM batches WHERE id=?",(bid,)).fetchone()
                    if not b:err("Unknown batch")
                    ws.cycle_allowed(store,b["cycle"],req);self.output(runner.report_data(bid))
                elif u.path=="/api/job-log":
                    jid=params.get("id",[""])[0];ws.cycle_allowed(store,runner.job(jid)["cycle"],req);self.output(runner.job_log(jid))
                elif u.path=="/api/evidence-image":
                    import hashlib
                    cid=params.get("cycle",[""])[0]; ref=params.get("path",[""])[0];ws.cycle_allowed(store,cid,req);v=store.view(cid)
                    recorded=[m for e in v["events"] for m in e["data"].get("evidence_manifest",[]) if m["path"]==ref]
                    if not recorded:err("Evidence not recorded")
                    p=store.path(ref,"cycles");mime=image_type(p)
                    if not mime or p.stat().st_size>12*1024*1024:err("Not a supported screenshot")
                    b=p.read_bytes()
                    if not any(m["sha256"]==hashlib.sha256(b).hexdigest() for m in recorded):err("Evidence changed")
                    self.respond(200,b,mime)
                else: self.output({"error":"Not found"},404)
            except (BrokenPipeError,ConnectionResetError): return
            except (ValueError,sqlite3.Error,KeyError) as e: self.output({"error":str(e)},400)
        def do_POST(self):
            try:
                self.auth()
                if self.headers.get("Origin") not in (None,f"http://127.0.0.1:{self.server.server_port}"): err("Invalid origin")
                if self.headers.get_content_type()!="application/json": err("JSON required")
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=1_000_000: err("Invalid request size")
                d=json.loads(self.rfile.read(size)); p=self.path; actor="dashboard"
                req=d.get("requirement_id") or restricted
                if restricted and req!=restricted:err("Dashboard requirement scope mismatch")
                if d.get("cycle"):ws.cycle_allowed(store,d["cycle"],req)
                if p=="/api/open-project":
                    if restricted:err("Open multi-project hub in a separate admin session")
                    from hub import open_project
                    result=open_project(d["id"])
                elif p=="/api/requirement":
                    if restricted:err("Scoped dashboard cannot create another requirement")
                    result=ws.create_requirement(store,d["id"],d["title"],d["body"],d.get("source",""))
                elif p=="/api/create": result=store.create(d["id"],d["title"],d.get("requirement"),d["target"],d["environment"],actor,req)
                elif p=="/api/include": result=store.include(d["cycle"],d["ids"],actor)
                elif p=="/api/status":
                    if any(j["case_id"]==d["case"] and j["state"] in ("queued","running") for j in runner.jobs(d["cycle"])): err("An automated job owns this case; cancel or wait first")
                    result=store.change(d["cycle"],d["case"],d["status"],d.get("actual",""),d.get("evidence",[]),actor,d.get("attempt"),d.get("assertions",[]))
                elif p=="/api/review-plan": result=testplan.review(store,d["cycle"],d["notes"],actor)
                elif p=="/api/queue": result=runner.enqueue(d["cycle"],d.get("ids",[]),d["mode"])
                elif p=="/api/cancel":
                    ws.cycle_allowed(store,runner.job(d["id"])["cycle"],req);result=runner.cancel(d["id"])
                elif p=="/api/triage": result=store.triage_defect(d["cycle"],int(d["id"]),d["severity"],d["category"],d["notes"],actor)
                elif p=="/api/defect": result=store.defect(d["cycle"],int(d["id"]),d["state"],d["detail"],actor)
                elif p=="/api/report": result=store.report(d["cycle"])
                elif p=="/api/close": result=store.close(d["cycle"],actor,d.get("reason"))
                else: self.output({"error":"Not found"},404); return
                self.output(result)
            except (ValueError,KeyError,TypeError,sqlite3.Error) as e: self.output({"error":str(e)},400)
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        url=f"http://127.0.0.1:{server.server_port}"
        if not restricted:ws.server_url(store.project,url)
        print(url,flush=True)
        store.progress("ready","Local dashboard ready; waiting for agent or queued jobs","server",rid=restricted);worker.start()
        try: server.serve_forever()
        finally:
            stop.set()
            if runner.current_job:runner.cancel(runner.current_job)
            worker.join(timeout=8)
            if not restricted:ws.server_url(store.project,url,clear=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project"); p.add_argument("--actor",default="agent");p.add_argument("--session");p.add_argument("--requirement-id",dest="scope_requirement")
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("init","cases","cycles","export-cases","projects","requirements","project-info","session-info"): sub.add_parser(name)
    q=sub.add_parser("requirement-add");q.add_argument("id");q.add_argument("--title",required=True);q.add_argument("--file",required=True);q.add_argument("--source",default="")
    q=sub.add_parser("requirement-view");q.add_argument("id")
    q=sub.add_parser("requirement-revise");q.add_argument("id");q.add_argument("--title",required=True);q.add_argument("--file",required=True);q.add_argument("--source",default="")
    q=sub.add_parser("bind-session");q.add_argument("requirement");q.add_argument("--id");q.add_argument("--parent")
    q=sub.add_parser("link-case");q.add_argument("case");q.add_argument("--criteria",action="append",required=True)
    q=sub.add_parser("project-rekey");q.add_argument("--confirm-duplicate-clone",action="store_true")
    q=sub.add_parser("desktop-check");q.add_argument("--skill-dir",action="append",default=[])
    q=sub.add_parser("hub");q.add_argument("--port",type=int,default=0)
    q=sub.add_parser("import-cases"); q.add_argument("file")
    q=sub.add_parser("create"); q.add_argument("id"); q.add_argument("--title",required=True); q.add_argument("--requirement-file"); q.add_argument("--target",required=True); q.add_argument("--environment",required=True)
    q=sub.add_parser("include"); q.add_argument("cycle"); q.add_argument("ids",nargs="+")
    q=sub.add_parser("set-plan");q.add_argument("cycle");q.add_argument("file")
    q=sub.add_parser("review-plan");q.add_argument("cycle");q.add_argument("--notes",required=True)
    q=sub.add_parser("coverage");q.add_argument("cycle")
    q=sub.add_parser("progress");q.add_argument("--phase",required=True);q.add_argument("--message",required=True);q.add_argument("--cycle");q.add_argument("--case");q.add_argument("--step",type=int)
    q=sub.add_parser("live");q.add_argument("--cycle")
    for name in ("view","report","next"):
        q=sub.add_parser(name); q.add_argument("cycle")
    q=sub.add_parser("link-script"); q.add_argument("cycle"); q.add_argument("case"); q.add_argument("script")
    q=sub.add_parser("status"); q.add_argument("cycle"); q.add_argument("case"); q.add_argument("status",choices=STATES); q.add_argument("--actual",default=""); q.add_argument("--evidence",action="append",default=[]); q.add_argument("--attempt",type=int);q.add_argument("--assertions-file")
    q=sub.add_parser("triage-defect");q.add_argument("cycle");q.add_argument("id",type=int);q.add_argument("--severity",required=True);q.add_argument("--category",required=True);q.add_argument("--notes",required=True)
    q=sub.add_parser("defect"); q.add_argument("cycle"); q.add_argument("id",type=int); q.add_argument("state",choices=("open","resolved","waived")); q.add_argument("--reason",required=True)
    q=sub.add_parser("close"); q.add_argument("cycle"); q.add_argument("--accept-risk")
    q=sub.add_parser("serve"); q.add_argument("--port",type=int,default=8765)
    q=sub.add_parser("register-script");q.add_argument("case");q.add_argument("engine",choices=("python","node","ego","desktop"));q.add_argument("path");q.add_argument("--dependency",action="append",default=[])
    q=sub.add_parser("retire-script");q.add_argument("case");q.add_argument("--reason",required=True)
    sub.add_parser("assets");sub.add_parser("export-assets")
    q=sub.add_parser("import-assets");q.add_argument("file")
    q=sub.add_parser("asset-history");q.add_argument("case")
    q=sub.add_parser("configure-agent");q.add_argument("adapter",choices=("pi","claude","codex","opencode","custom","none"));q.add_argument("--argv-json",default="[]");q.add_argument("--allow-generated",action="store_true");q.add_argument("--timeout",type=int,default=300)
    q=sub.add_parser("queue");q.add_argument("cycle");q.add_argument("--mode",choices=("fast","full","verify","agent"),default="full");q.add_argument("--case",action="append",default=[])
    q=sub.add_parser("jobs");q.add_argument("--cycle")
    q=sub.add_parser("cancel");q.add_argument("job")
    q=sub.add_parser("work");q.add_argument("--once",action="store_true")
    q=sub.add_parser("recover-interrupted");q.add_argument("--previous-worker-stopped",action="store_true")
    q=sub.add_parser("batches");q.add_argument("cycle")
    a=p.parse_args();cmd=a.cmd
    if cmd=="desktop-check":
        from desktop import detect
        print(pretty(detect(a.project or Path.cwd(),a.skill_dir)));return
    if cmd=="projects":
        sid=a.session or os.environ.get("QA_AGENT_SESSION_ID")
        if sid:
            with ws.registry() as c:r=c.execute("SELECT project_id FROM session_registry WHERE id=?",(sid,)).fetchone()
            if not r:err("Unbound session; initialize and bind project first")
            print(pretty([x for x in ws.list_projects() if x["id"]==r["project_id"]]));return
        print(pretty(ws.list_projects()));return
    if cmd=="hub":
        if a.session or os.environ.get("QA_AGENT_SESSION_ID"):err("Launch global hub from an unscoped owner terminal")
        from hub import serve_hub
        serve_hub(a.port);return
    s=Store(ws.resolve_project(a.project));sid=a.session or os.environ.get("QA_AGENT_SESSION_ID");requested_rid=a.scope_requirement or os.environ.get("QA_REQUIREMENT_ID")
    if cmd=="project-rekey":
        if sid:err("Project re-key is an explicit admin operation, not a scoped session action")
        print(pretty(ws.rekey(s.project,a.confirm_duplicate_clone)));return
    if cmd=="init":
        if sid:
            with ws.registry() as c:prior=c.execute("SELECT project_id FROM session_registry WHERE id=?",(sid,)).fetchone()
            if prior:
                if not (s.root/"project.json").is_file() or ws.read_project(s.project)["id"]!=prior["project_id"]:err("Session belongs to another project; cannot initialize it in this conversation")
        r=s.init()
        if sid and ws.session(s,sid):ws.enforce(s,sid)
        print(pretty(r));return
    if not s.db.is_file():err("Run init first")
    ws.register_project(s.project)
    if cmd=="bind-session":
        sid=a.id or sid or "qa-"+secrets.token_hex(16)
        print(pretty(ws.bind(s,sid,a.requirement,a.parent)));return
    # A new requirement may be declared before binding a not-yet-bound conversation.
    if cmd=="requirement-add":
        if sid and ws.session(s,sid):
            if ws.enforce(s,sid)!=a.id:err("Start a new session for a different requirement")
        elif sid:
            with ws.registry() as c:
                if c.execute("SELECT 1 FROM session_registry WHERE id=?",(sid,)).fetchone():err("Session is already bound elsewhere")
        print(pretty(ws.create_requirement(s,a.id,a.title,Path(a.file).read_text(encoding="utf-8-sig"),a.source)));return
    bound=ws.enforce(s,sid) if sid else None
    if bound and requested_rid and bound!=requested_rid:err("Session is fixed to a different requirement")
    rid=bound or requested_rid
    if rid:ws.requirement(s,rid)
    if getattr(a,"cycle",None):ws.cycle_allowed(s,a.cycle,rid)
    if rid and cmd in ("configure-agent","import-assets","recover-interrupted"):err("Project-wide administration requires an unscoped command")
    if rid and getattr(a,"case",None) and isinstance(a.case,str) and cmd in ("register-script","retire-script","asset-history"):ws.asset_allowed(s,a.case,rid)
    if cmd=="serve": serve(s,a.port,rid,sid); return
    if cmd=="project-info":r=ws.read_project(s.project)
    elif cmd=="requirements":r=ws.requirements(s,rid)
    elif cmd=="requirement-view":
        if rid and rid!=a.id:err("Session requirement mismatch")
        r={"requirement":ws.requirement(s,a.id),"revisions":ws.revisions(s,a.id),"cycles":s.list_cycles(a.id),"case_links":ws.links(s,a.id)}
    elif cmd=="requirement-revise":
        if rid and rid!=a.id:err("Session requirement mismatch")
        r=ws.revise_requirement(s,a.id,a.title,Path(a.file).read_text(encoding="utf-8-sig"),a.source)
    elif cmd=="session-info":r={"session":sid,"bound_requirement":bound,"project":ws.read_project(s.project)}
    elif cmd=="link-case":
        if not rid:err("Pass --requirement-id or a bound session")
        r=ws.link_case(s,rid,a.case,a.criteria)
    elif cmd=="cases": r=s.library()
    elif cmd=="cycles": r=s.list_cycles(rid)
    elif cmd=="export-cases": r=s.export_cases()
    elif cmd=="import-cases": r=ws.scoped_import(s,rid,read_json(a.file)) if rid else s.put_cases(read_json(a.file))
    elif cmd=="create":
        if not a.requirement_file and not rid:err("Pass --requirement-file for legacy flow or --requirement-id for scoped flow")
        r=s.create(a.id,a.title,Path(a.requirement_file).read_text(encoding="utf-8-sig") if a.requirement_file else None,a.target,a.environment,a.actor,rid)
    elif cmd=="include": r=s.include(a.cycle,a.ids,a.actor)
    elif cmd=="progress":r=s.progress(a.phase,a.message,a.actor,a.cycle,a.case,a.step,rid)
    elif cmd=="live":r=s.live(a.cycle,rid)
    elif cmd=="set-plan":r=testplan.set_plan(s,a.cycle,read_json(a.file),a.actor)
    elif cmd=="review-plan":r=testplan.review(s,a.cycle,a.notes,a.actor)
    elif cmd=="coverage":
        r=s.view(a.cycle)["plan"]
        with s.conn() as c:r["exit_issues"]=testplan.exit_issues(s,c,a.cycle)
    elif cmd=="view": r=s.view(a.cycle)
    elif cmd=="next": r=next((e for e in sorted(s.view(a.cycle)["entries"],key=lambda e:(e["case"]["priority"],e["case_id"])) if e["status"] in ("pending","retest")),None)
    elif cmd=="link-script": r=s.link_script(a.cycle,a.case,a.script,a.actor)
    elif cmd=="status": r=s.change(a.cycle,a.case,a.status,a.actual,a.evidence,a.actor,a.attempt,read_json(a.assertions_file) if a.assertions_file else [])
    elif cmd=="triage-defect":r=s.triage_defect(a.cycle,a.id,a.severity,a.category,a.notes,a.actor)
    elif cmd=="defect": r=s.defect(a.cycle,a.id,a.state,a.reason,a.actor)
    elif cmd=="close": r=s.close(a.cycle,a.actor,a.accept_risk)
    elif cmd=="report": r=s.report(a.cycle)
    else:
        from runner import Runner
        runner=Runner(s,rid,sid)
        if cmd=="register-script":r=runner.register(a.case,a.engine,a.path,a.dependency,a.actor);runner.export_assets()
        elif cmd=="retire-script":r=runner.retire(a.case,a.reason)
        elif cmd=="assets":r=runner.assets()
        elif cmd=="export-assets":r=runner.export_assets()
        elif cmd=="import-assets":r=runner.import_assets(a.file)
        elif cmd=="asset-history":r=runner.asset_history(a.case)
        elif cmd=="configure-agent":r=runner.configure(a.adapter,json.loads(a.argv_json),a.allow_generated,a.timeout)
        elif cmd=="queue":r=runner.enqueue(a.cycle,a.case,a.mode)
        elif cmd=="jobs":r=runner.jobs(a.cycle)
        elif cmd=="cancel":
            ws.cycle_allowed(s,runner.job(a.job)["cycle"],rid);r=runner.cancel(a.job)
        elif cmd=="batches":r=runner.batches(a.cycle)
        elif cmd=="recover-interrupted":
            if not a.previous_worker_stopped: err("Stop previous worker before recovery")
            r=runner.interrupted()
        elif cmd=="work":
            if a.once:r={"executed":runner.run_one()}
            else:runner.worker();return
        else:err("Unknown command")
    print(pretty(r))
if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError) as exc:
        print(pretty({"error":str(exc)}),file=sys.stderr); sys.exit(1)
