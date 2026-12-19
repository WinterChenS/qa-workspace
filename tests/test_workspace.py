import json,os,re,sys,tempfile,subprocess,unittest,urllib.request,urllib.error
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
class WorkspaceScopeTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.env=dict(os.environ,QA_REGISTRY_DIR=str(self.root/"registry"));self.env.pop("QA_AGENT_SESSION_ID",None);self.env.pop("QA_REQUIREMENT_ID",None);self.env.pop("QA_PROJECT_ROOT",None)
  self.a=self.root/"A";self.b=self.root/"B";self.a.mkdir();self.b.mkdir()
  self.a_id=self.cli(self.a,"init")["project"]["id"];self.b_id=self.cli(self.b,"init")["project"]["id"]
  self.req=self.root/"req.md";self.req.write_text("AC-01: expected actual display")
  for proj,rid,sid in ((self.a,"R1","session-A1"),(self.a,"R2","session-A2"),(self.b,"R1","session-B1")):
   self.cli(proj,"requirement-add",rid,"--title",rid,"--file",str(self.req))
   self.cli(proj,"bind-session",rid,"--id",sid)
 def cli(self,project,*args,sid=None,ok=True):
  cmd=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(project)]
  if sid:cmd+=["--session",sid]
  p=subprocess.run(cmd+list(args),env=self.env,capture_output=True,text=True,timeout=20)
  if ok:self.assertEqual(p.returncode,0,p.stderr);return json.loads(p.stdout)
  self.assertNotEqual(p.returncode,0);return p.stderr
 def setup_cycles(self):
  raw=json.loads((BASE/"assets/templates/cases.json").read_text())[:1]
  f=self.root/"case.json";f.write_text(json.dumps(raw))
  self.cli(self.a,"import-cases",str(f),sid="session-A1")
  self.cli(self.a,"link-case","TC-CART-001","--criteria","AC-01",sid="session-A2")
  self.cli(self.a,"create","C1","--title","Run 1","--target","mock","--environment","local",sid="session-A1")
  self.cli(self.a,"create","C2","--title","Run 2","--target","mock","--environment","local",sid="session-A2")
  self.cli(self.a,"include","C1","TC-CART-001",sid="session-A1")
  self.cli(self.a,"include","C2","TC-CART-001",sid="session-A2")
 def test_project_and_session_isolation(self):
  self.assertNotEqual(self.a_id,self.b_id)
  self.assertEqual(len(self.cli(self.a,"projects")),2)
  self.cli(self.b,"session-info",sid="session-A1",ok=False)
  self.cli(self.a,"bind-session","R2","--id","session-A1",ok=False)
  self.cli(self.a,"bind-session","R1","--id","job-child","--parent","session-A1")
  self.cli(self.a,"bind-session","R2","--id","incorrect-child","--parent","session-A1",ok=False)
  self.setup_cycles()
  self.assertEqual(self.cli(self.a,"cycles",sid="session-A1")[0]["id"],"C1")
  self.cli(self.a,"view","C2",sid="session-A1",ok=False)
  self.cli(self.a,"progress","--phase","design","--message","A1 only",sid="session-A1")
  self.cli(self.a,"progress","--phase","design","--message","A2 only",sid="session-A2")
  feed=self.cli(self.a,"live",sid="session-A1");self.assertTrue(any(e["message"]=="A1 only" for e in feed));self.assertFalse(any(e["message"]=="A2 only" for e in feed))
  a=self.cli(self.a,"view","C1",sid="session-A1");b=self.cli(self.a,"view","C2",sid="session-A2")
  self.assertEqual(a["entries"][0]["case"]["requirements"],["R1/AC-01"]);self.assertEqual(b["entries"][0]["case"]["requirements"],["R2/AC-01"])
  self.assertEqual(a["entries"][0]["version"],b["entries"][0]["version"])
  self.assertEqual(self.cli(self.b,"cases",sid="session-B1"),[])
  # Another cycle for same persisted requirement, not another requirement.
  self.cli(self.a,"create","C3","--title","Regression","--target","mock","--environment","local",sid="session-A1")
  self.assertEqual({c["id"] for c in self.cli(self.a,"cycles",sid="session-A1")},{"C1","C3"})
 def test_requirement_revision_preserves_cycle(self):
  self.setup_cycles()
  f=self.root/"rev2.md";f.write_text("AC-01 changed value")
  v=self.cli(self.a,"requirement-revise","R1","--title","R1 updated","--file",str(f),sid="session-A1")
  self.assertEqual(v["revision"],2)
  self.assertEqual(self.cli(self.a,"view","C1",sid="session-A1")["cycle"]["requirement_revision"],1)
  self.assertEqual(self.cli(self.a,"view","C1",sid="session-A1")["requirement"]["body"],"AC-01: expected actual display")
  self.cli(self.a,"create","C3","--title","new revision","--target","mock","--environment","local",sid="session-A1")
  self.cli(self.a,"include","C3","TC-CART-001",sid="session-A1",ok=False)
  self.cli(self.a,"link-case","TC-CART-001","--criteria","AC-01",sid="session-A1")
  self.cli(self.a,"include","C3","TC-CART-001",sid="session-A1")
  self.assertEqual(self.cli(self.a,"view","C3",sid="session-A1")["cycle"]["requirement_revision"],2)
  self.assertEqual(len(self.cli(self.a,"requirement-view","R1",sid="session-A1")["revisions"]),2)
 def test_namespace_plan_and_reused_verified_script(self):
  from fixture_evidence import approve_plan,execution_script
  self.setup_cycles()
  a1=lambda *args:self.cli(self.a,*args,sid="session-A1")
  a2=lambda *args:self.cli(self.a,*args,sid="session-A2")
  approve_plan(self.a,a1,"C1",["TC-CART-001"]);approve_plan(self.a,a2,"C2",["TC-CART-001"])
  self.assertEqual(a1("coverage","C1")["coverage"]["matrix"][0]["id"],"R1/AC-01")
  self.assertEqual(a2("coverage","C2")["coverage"]["matrix"][0]["id"],"R2/AC-01")
  dep=self.a/"app.py";dep.write_text("mock fixture")
  script=self.a/".qa/scripts/cart.py";script.write_text(execution_script())
  a1("register-script","TC-CART-001","python","scripts/cart.py","--dependency","app.py")
  a1("queue","C1","--mode","verify");a1("work","--once")
  a2("queue","C2","--mode","fast");a2("work","--once")
  self.assertEqual(a1("view","C1")["entries"][0]["status"],"passed")
  self.assertEqual(a2("view","C2")["entries"][0]["status"],"passed")
  self.assertEqual(a2("jobs","--cycle","C2")[0]["parent_session"],"session-A2")
  self.assertNotEqual(a1("view","C1")["entries"][0]["evidence"][0],a2("view","C2")["entries"][0]["evidence"][0])
 def test_scoped_http_and_project_home(self):
  self.setup_cycles()
  self.cli(self.a,"progress","--phase","design","--message","private B",sid="session-A2")
  cmd=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(self.a),"--session","session-A1","serve","--port","0"]
  with subprocess.Popen(cmd,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
   try:
    url=p.stdout.readline().strip();self.assertTrue(url.startswith("http://127.0.0.1:"))
    token=re.search('name="qa-token" content="([^"]+)"',urllib.request.urlopen(url,timeout=4).read().decode()).group(1)
    def get(path):
     with urllib.request.urlopen(urllib.request.Request(url+path,headers={"X-QA-Token":token}),timeout=4) as r:return json.load(r)
    self.assertEqual(get("/api/context")["restricted_requirement"],"R1")
    self.assertEqual([r["id"] for r in get("/api/requirements")],["R1"])
    self.assertEqual([c["id"] for c in get("/api/cycles")],["C1"])
    self.assertFalse(any(x["message"]=="private B" for x in get("/api/progress")))
    for path in ("/api/cycle?id=C2","/api/cycles?requirement=R2","/api/progress?requirement=R2"):
     with self.assertRaises(urllib.error.HTTPError):get(path)
   finally:p.terminate();p.wait(timeout=5)
  # Global hub only contains registry metadata, not test results.
  with subprocess.Popen([sys.executable,str(BASE/"scripts/qa.py"),"hub","--port","0"],env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
   try:
    url=p.stdout.readline().strip();token=re.search('name="qa-token" content="([^"]+)"',urllib.request.urlopen(url,timeout=4).read().decode()).group(1)
    with urllib.request.urlopen(urllib.request.Request(url+"/api/projects",headers={"X-QA-Token":token}),timeout=4) as r:rows=json.load(r)
    self.assertEqual({x["id"] for x in rows},{self.a_id,self.b_id})
   finally:p.terminate();p.wait(timeout=5)
 def test_duplicate_root_detection_and_auto_discovery(self):
  import shutil
  clone=self.root/"clone";shutil.copytree(self.a,clone)
  self.cli(clone,"init",ok=False)
  rekey=self.cli(clone,"project-rekey","--confirm-duplicate-clone")
  self.assertNotEqual(rekey["id"],self.a_id)
  sub=self.a/"nested";sub.mkdir()
  cmd=[sys.executable,str(BASE/"scripts/qa.py"),"project-info"]
  p=subprocess.run(cmd,cwd=sub,env=self.env,capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(json.loads(p.stdout)["id"],self.a_id)
if __name__=="__main__":unittest.main()
