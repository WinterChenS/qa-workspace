"""Project registry, requirement namespace, conversation binding."""
from __future__ import annotations
import contextlib,json,os,re,secrets,sqlite3,subprocess,sys,time,uuid
from pathlib import Path
from datetime import datetime,timezone

SCHEMA="""
CREATE TABLE IF NOT EXISTS requirements(id TEXT PRIMARY KEY,title TEXT NOT NULL,body TEXT NOT NULL,source TEXT NOT NULL DEFAULT '',created TEXT NOT NULL,updated TEXT NOT NULL,strict INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS requirement_revisions(requirement_id TEXT NOT NULL REFERENCES requirements(id),revision INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,source TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(requirement_id,revision));
CREATE TABLE IF NOT EXISTS cycle_revisions(cycle TEXT PRIMARY KEY REFERENCES cycles(id),revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cycle_requirements(cycle TEXT PRIMARY KEY REFERENCES cycles(id), requirement_id TEXT NOT NULL REFERENCES requirements(id));
CREATE TABLE IF NOT EXISTS requirement_cases(requirement_id TEXT NOT NULL REFERENCES requirements(id),case_id TEXT NOT NULL REFERENCES cases(id),criterion TEXT NOT NULL,PRIMARY KEY(requirement_id,case_id,criterion));
CREATE TABLE IF NOT EXISTS requirement_case_revisions(requirement_id TEXT NOT NULL REFERENCES requirements(id),revision INTEGER NOT NULL,case_id TEXT NOT NULL REFERENCES cases(id),criterion TEXT NOT NULL,PRIMARY KEY(requirement_id,revision,case_id,criterion));
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, requirement_id TEXT NOT NULL REFERENCES requirements(id), created TEXT NOT NULL, parent TEXT);
"""
REG_SCHEMA="""
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,path TEXT NOT NULL UNIQUE,name TEXT NOT NULL,updated TEXT NOT NULL,url TEXT);
CREATE TABLE IF NOT EXISTS session_registry(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,requirement_id TEXT NOT NULL,created TEXT NOT NULL);
"""
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def valid_id(v):
 if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",v):raise ValueError("Invalid project/requirement/cycle ID")
 return v
def resolve_project(explicit=None):
 if explicit or os.environ.get("QA_PROJECT_ROOT"):
  p=Path(explicit or os.environ["QA_PROJECT_ROOT"]).expanduser().resolve()
  if not p.is_dir():raise ValueError("Invalid project directory")
  return p
 cwd=Path.cwd().resolve()
 # Prefer nearest registered project boundary, but never swallow a separate nested Git repository.
 marker=next((p for p in (cwd,*cwd.parents) if (p/".qa/project.json").is_file()),None)
 try:
  p=subprocess.run(["git","-C",str(cwd),"rev-parse","--show-toplevel"],capture_output=True,text=True,check=True,timeout=5)
  root=Path(p.stdout.strip()).resolve()
  if root.is_dir():return marker if marker and marker.is_relative_to(root) else root
 except (OSError,subprocess.SubprocessError):pass
 if marker:return marker
 for p in (cwd,*cwd.parents):
  if p in (Path.home(),Path(p.anchor)):break
  if any((p/x).is_file() for x in ("package.json","Cargo.toml","pyproject.toml","pom.xml","go.mod","Gemfile","Makefile")):return p
 raise ValueError("Project root ambiguous. Pass --project or host QA_PROJECT_ROOT; do not initialize a random directory.")

def registry_path():
 d=Path(os.environ.get("QA_REGISTRY_DIR",str(Path.home()/".qa-workspace"))).expanduser().resolve();d.mkdir(parents=True,exist_ok=True)
 return d/"registry.sqlite3"
@contextlib.contextmanager
def registry(write=False):
 c=sqlite3.connect(registry_path(),timeout=15,isolation_level=None);c.row_factory=sqlite3.Row;c.executescript(REG_SCHEMA)
 try:
  if write:c.execute("BEGIN IMMEDIATE")
  yield c
  if write:c.commit()
 except BaseException:
  if write:c.rollback()
  raise
 finally:c.close()
def read_project(project,create=False):
 root=Path(project).resolve()/".qa";p=root/"project.json"
 if root.is_symlink() or p.is_symlink():raise ValueError("Unsafe project metadata path")
 if not p.exists() and create:
  root.mkdir(parents=True,exist_ok=True)
  data={"id":"P-"+uuid.uuid4().hex,"name":Path(project).name,"created":now()}
  try:
   with p.open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2)
  except FileExistsError:pass
 if not p.is_file():raise ValueError("Run init first: project metadata missing")
 data=json.loads(p.read_text(encoding="utf-8"));valid_id(data["id"]);return {**data,"path":str(Path(project).resolve())}
def register_project(project):
 v=read_project(project,True)
 with registry(True) as c:
  byid=c.execute("SELECT * FROM projects WHERE id=?",(v["id"],)).fetchone()
  bypath=c.execute("SELECT * FROM projects WHERE path=?",(v["path"],)).fetchone()
  if byid and byid["path"]!=v["path"]:
   if Path(byid["path"]).exists():raise ValueError("Duplicate project identity at another existing root. Explicitly choose distinct clone identity; never merge.")
  if bypath and bypath["id"]!=v["id"]:raise ValueError("This path was registered to a different project identity; use project registry repair explicitly.")
  c.execute("INSERT INTO projects(id,path,name,updated,url) VALUES(?,?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET path=excluded.path,name=excluded.name,updated=excluded.updated,url=CASE WHEN projects.path=excluded.path THEN projects.url ELSE NULL END",(v["id"],v["path"],v["name"],now()))
 return v
def rekey(project,confirm):
 if not confirm:raise ValueError("Explicit clone re-key confirmation required; existing local data stays cloned")
 p=Path(project).resolve()/".qa/project.json";old=read_project(project)
 with registry(True) as c:
  row=c.execute("SELECT * FROM projects WHERE id=?",(old["id"],)).fetchone()
  if not row or row["path"]==old["path"]:raise ValueError("Re-key only a duplicate clone, not the original registered root")
  if c.execute("SELECT 1 FROM projects WHERE path=?",(old["path"],)).fetchone():raise ValueError("Path already registered")
  data={"id":"P-"+uuid.uuid4().hex,"name":old["name"],"created":now(),"cloned_from":old["id"]}
  temp=p.with_name("project-"+secrets.token_hex(4)+".tmp");temp.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8");os.replace(temp,p)
 # Keep cloned test assets/history while remove copied conversation bindings from this clone.
 db=p.parent/"workspace.sqlite3"
 if db.exists():
  with sqlite3.connect(db) as local:
   if local.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'").fetchone():local.execute("DELETE FROM sessions")
 return register_project(project)
def list_projects():
 with registry() as c:rows=[dict(r) for r in c.execute("SELECT * FROM projects ORDER BY updated DESC")]
 for p in rows:
  p["exists"]=Path(p["path"]).is_dir()
  if p.get("url") and not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",p["url"]):p["url"]=None
 return rows
def server_url(project,url,clear=False):
 p=read_project(project)
 with registry(True) as c:
  if clear:c.execute("UPDATE projects SET url=NULL WHERE id=? AND url=?",(p["id"],url))
  else:
   if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",url):raise ValueError("Local dashboard URL only")
   c.execute("UPDATE projects SET url=?,updated=? WHERE id=?",(url,now(),p["id"]))
def scope(c,cid):
 row=c.execute("SELECT r.*, COALESCE(cr.revision,1) AS revision, x.requirement AS cycle_body FROM cycle_requirements m JOIN requirements r ON r.id=m.requirement_id JOIN cycles x ON x.id=m.cycle LEFT JOIN cycle_revisions cr ON cr.cycle=m.cycle WHERE m.cycle=?",(cid,)).fetchone()
 if not row:return None
 d=dict(row);hist=c.execute("SELECT * FROM requirement_revisions WHERE requirement_id=? AND revision=?",(d["id"],d["revision"])).fetchone()
 d["body"]=d.pop("cycle_body")
 if hist:d["title"]=hist["title"];d["source"]=hist["source"]
 return d
def migrate(c):
 c.executescript(SCHEMA)
 # Older cycles had implicit identity. Preserve each as its own non-strict requirement.
 c.execute("INSERT OR IGNORE INTO requirements(id,title,body,source,created,updated,strict) SELECT id,title,requirement,'legacy-cycle',created,created,0 FROM cycles WHERE id NOT IN (SELECT cycle FROM cycle_requirements)")
 c.execute("INSERT OR IGNORE INTO cycle_requirements SELECT id,id FROM cycles WHERE id NOT IN (SELECT cycle FROM cycle_requirements)")
 migrate_revisions(c)
def migrate_revisions(c):
 c.execute("INSERT OR IGNORE INTO requirement_revisions SELECT r.id,1,r.title,r.body,r.source,r.created FROM requirements r WHERE NOT EXISTS(SELECT 1 FROM requirement_revisions v WHERE v.requirement_id=r.id)")
 c.execute("INSERT OR IGNORE INTO cycle_revisions SELECT id,1 FROM cycles WHERE id NOT IN (SELECT cycle FROM cycle_revisions)")
 c.execute("INSERT OR IGNORE INTO requirement_case_revisions SELECT requirement_id,1,case_id,criterion FROM requirement_cases WHERE requirement_id IN (SELECT id FROM requirements WHERE NOT EXISTS (SELECT 1 FROM requirement_revisions v WHERE v.requirement_id=requirements.id AND v.revision>1))")
def create_requirement(store,rid,title,body,source=""):
 valid_id(rid)
 if not isinstance(title,str) or not title.strip() or not isinstance(body,str) or not body.strip():raise ValueError("Requirement title/body required")
 with store.tx() as c:
  existing=c.execute("SELECT * FROM requirements WHERE id=?",(rid,)).fetchone()
  if existing:
   if existing["title"]==title and existing["body"]==body and existing["source"]==source:return dict(existing)
   raise ValueError("Requirement ID already exists with different content; use a new revision/ID rather than overwrite history")
  c.execute("INSERT INTO requirements VALUES(?,?,?,?,?,?,1)",(rid,title,body,source,now(),now()))
  c.execute("INSERT INTO requirement_revisions VALUES(?,1,?,?,?,?)",(rid,title,body,source,now()))
 return requirement(store,rid)
def revise_requirement(store,rid,title,body,source=""):
 valid_id(rid)
 if not isinstance(title,str) or not title.strip() or not isinstance(body,str) or not body.strip():raise ValueError("Title/body required")
 with store.tx() as c:
  old=c.execute("SELECT * FROM requirements WHERE id=?",(rid,)).fetchone()
  if not old:raise ValueError("Unknown requirement")
  if not old["strict"]:raise ValueError("Legacy requirement revision unsupported; create modern requirement explicitly")
  if old["title"]==title and old["body"]==body and old["source"]==source:raise ValueError("No requirement changes")
  new=c.execute("SELECT COALESCE(MAX(revision),1)+1 FROM requirement_revisions WHERE requirement_id=?",(rid,)).fetchone()[0]
  c.execute("UPDATE requirements SET title=?,body=?,source=?,updated=? WHERE id=?",(title,body,source,now(),rid))
  c.execute("INSERT INTO requirement_revisions VALUES(?,?,?,?,?,?)",(rid,new,title,body,source,now()))
 return requirement(store,rid)
def revisions(store,rid):
 with store.conn() as c:return [dict(x) for x in c.execute("SELECT * FROM requirement_revisions WHERE requirement_id=? ORDER BY revision",(rid,))]
def requirement(store,rid):
 valid_id(rid)
 with store.conn() as c:r=c.execute("SELECT r.*,COALESCE((SELECT MAX(revision) FROM requirement_revisions WHERE requirement_id=r.id),1) AS revision FROM requirements r WHERE id=?",(rid,)).fetchone()
 if not r:raise ValueError("Unknown requirement "+rid)
 return dict(r)
def requirements(store,restricted=None):
 with store.conn() as c:
  rows=c.execute("""SELECT r.*,COALESCE((SELECT MAX(revision) FROM requirement_revisions WHERE requirement_id=r.id),1) AS revision, (SELECT count(*) FROM cycle_requirements m WHERE m.requirement_id=r.id) AS cycle_count,
  (SELECT count(DISTINCT case_id) FROM requirement_cases l WHERE l.requirement_id=r.id) AS linked_cases FROM requirements r WHERE (? IS NULL OR r.id=?) ORDER BY r.created DESC,r.id""",(restricted,restricted))
  return [dict(r) for r in rows]
def namespace(rid,criterion):
 if not isinstance(criterion,str) or not criterion.strip():raise ValueError("criterion required")
 s=criterion.strip()
 if "/" not in s:return rid+"/"+s
 if s.startswith(rid+"/") and len(s)>len(rid)+1:return s
 raise ValueError("Criterion belongs to a different requirement: "+s)
def links(store,rid,revision=None):
 if revision is None:revision=requirement(store,rid)["revision"]
 with store.conn() as c:return [dict(r) for r in c.execute("SELECT * FROM requirement_case_revisions WHERE requirement_id=? AND revision=? ORDER BY case_id,criterion",(rid,revision))]
def link_case(store,rid,case,criteria):
 req=requirement(store,rid)
 valid_id(case)
 if not isinstance(criteria,list) or not criteria:raise ValueError("Criterion references required")
 norm=list(dict.fromkeys(namespace(rid,x) for x in criteria))
 with store.tx() as c:
  if not c.execute("SELECT 1 FROM cases WHERE id=?",(case,)).fetchone():raise ValueError("Unknown case")
  for ac in norm:
   c.execute("INSERT OR IGNORE INTO requirement_cases VALUES(?,?,?)",(rid,case,ac))
   c.execute("INSERT OR IGNORE INTO requirement_case_revisions VALUES(?,?,?,?)",(rid,req["revision"],case,ac))
  return {"requirement":rid,"revision":req["revision"],"case":case,"criteria":norm}
def scoped_import(store,rid,objects):
 req=requirement(store,rid)
 if not req["strict"]:return store.put_cases(objects)
 if not isinstance(objects,list) or not objects:raise ValueError("Expected nonempty case array")
 # Validate first, preserve existing canonical requirements to avoid changing script verification simply due to an additional feature link.
 existing={x["id"]:x for x in store.library()}
 values=[];references=[]
 for raw in objects:
  if not isinstance(raw,dict):raise ValueError("Invalid case")
  item=dict(raw); criteria=item.get("requirements")
  if not isinstance(criteria,list) or not criteria:raise ValueError("Missing AC links")
  norm=list(dict.fromkeys(namespace(rid,r) for r in criteria))
  prior=existing.get(item.get("id"))
  if prior:
   item["requirements"]=prior["requirements"]
   candidate=store.validate_case(item);baseline={k:v for k,v in prior.items() if k!="version"}
   linked=any(x["case_id"]==item["id"] for x in links(store,rid))
   if candidate!=baseline and not linked:
    raise ValueError("Existing project case ID has a different definition. Link exact reusable case or create a new distinct ID: "+item["id"])
  else:item["requirements"]=norm
  store.validate_case(item);values.append(item);references.append((item["id"],norm))
 result=store.put_cases(values)
 for cid,refs in references:link_case(store,rid,cid,refs)
 return result
def bind(store,sid,rid,parent=None):
 if not isinstance(sid,str) or not sid.strip() or len(sid)>200 or any(ord(x)<32 for x in sid):raise ValueError("Invalid session identifier")
 requirement(store,rid);p=read_project(store.project)
 if parent:
  b=session(store,parent)
  if not b or b["requirement_id"]!=rid:raise ValueError("Parent session scope mismatch")
 with registry(True) as c:
  old=c.execute("SELECT * FROM session_registry WHERE id=?",(sid,)).fetchone()
  if old and (old["project_id"]!=p["id"] or old["requirement_id"]!=rid):raise ValueError("Session already bound to another project/requirement; use a new session")
  c.execute("INSERT OR IGNORE INTO session_registry VALUES(?,?,?,?)",(sid,p["id"],rid,now()))
 with store.tx() as c:
  old=c.execute("SELECT * FROM sessions WHERE id=?",(sid,)).fetchone()
  if old and old["requirement_id"]!=rid:raise ValueError("Local session already bound")
  c.execute("INSERT OR IGNORE INTO sessions VALUES(?,?,?,?)",(sid,rid,now(),parent))
 return session(store,sid)
def session(store,sid):
 if not sid:return None
 with store.conn() as c:r=c.execute("SELECT * FROM sessions WHERE id=?",(sid,)).fetchone()
 return dict(r) if r else None
def enforce(store,sid):
 if not sid:return None
 p=read_project(store.project)
 with registry() as c:row=c.execute("SELECT * FROM session_registry WHERE id=?",(sid,)).fetchone()
 if row and row["project_id"]!=p["id"]:raise ValueError("Current agent session belongs to another project")
 local=session(store,sid)
 if not local:raise ValueError("Bind this session to a requirement first")
 if not row or row["requirement_id"]!=local["requirement_id"]:raise ValueError("Session registry inconsistent; repair binding explicitly")
 return local["requirement_id"]
def cycle_allowed(store,cid,rid):
 if not rid:return
 with store.conn() as c:v=scope(c,cid)
 if not v or v["id"]!=rid:raise ValueError("Cycle belongs to another requirement")
def asset_allowed(store,case,rid):
 if not rid:return
 with store.conn() as c:
  if not c.execute("SELECT 1 FROM requirement_cases WHERE requirement_id=? AND case_id=?",(rid,case)).fetchone():
   raise ValueError("Asset case is not linked to this requirement")
