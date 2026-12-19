import json,sys,tempfile,subprocess,unittest
from pathlib import Path
from fixture_evidence import approve_plan,proof_args
BASE=Path(__file__).resolve().parents[1]
class Gates(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(self.root)]
  self.cli("init");self.cli("import-cases",str(BASE/"assets/templates/cases.json"))
  req=self.root/"req.md";req.write_text("AC-01 and AC-02")
  self.cli("create","G1","--title","Gates","--requirement-file",str(req),"--target","mock","--environment","test")
  self.cli("include","G1","TC-CART-001")
 def cli(self,*args,ok=True):
  p=subprocess.run(self.base+list(args),capture_output=True,text=True,timeout=30)
  if ok:
   self.assertEqual(p.returncode,0,p.stderr)
   return json.loads(p.stdout)
  self.assertNotEqual(p.returncode,0);return p.stderr
 def test_readiness_and_uncovered_ac(self):
  self.cli("status","G1","TC-CART-001","running",ok=False)
  approve_plan(self.root,self.cli,"G1",["TC-CART-001"])
  p=self.root/"G1-plan.json";v=json.loads(p.read_text())
  v["criteria"].append(dict(v["criteria"][0],id="AC-02",description="Missing criterion"))
  p.write_text(json.dumps(v));self.cli("set-plan","G1",str(p))
  self.assertEqual(self.cli("coverage","G1")["coverage"]["coverage_percent"],50)
  self.cli("review-plan","G1","--notes","try approval",ok=False);self.cli("queue","G1","--mode","full",ok=False)
  self.cli("include","G1","TC-CART-002")
  v["entry_checks"][0]["ready"]=False;p.write_text(json.dumps(v));self.cli("set-plan","G1",str(p))
  self.cli("review-plan","G1","--notes","not ready",ok=False)
  v["entry_checks"][0]["ready"]=True;p.write_text(json.dumps(v));self.cli("set-plan","G1",str(p));self.cli("review-plan","G1","--notes","all AC mapped and fixture ready")
  self.assertTrue(self.cli("coverage","G1")["ready"])
 def test_integrity_closure_and_frozen_plan(self):
  approve_plan(self.root,self.cli,"G1",["TC-CART-001"])
  self.cli("status","G1","TC-CART-001","running")
  a=proof_args(self.root,"G1","a1");self.cli("status","G1","TC-CART-001","passed","--actual","fixture passed",*a)
  p=self.root/"G1-plan.json";v=json.loads(p.read_text());v["build"]="new build";p.write_text(json.dumps(v))
  self.cli("set-plan","G1",str(p),ok=False)
  self.assertEqual(self.cli("coverage","G1")["coverage"]["pass_percent"],100)
  (self.root/".qa/cycles/G1/evidence/a1-step-1.png").write_bytes(b"changed")
  self.assertTrue(any("evidence missing/changed" in x for x in self.cli("coverage","G1")["exit_issues"]))
  self.cli("close","G1",ok=False)
  self.cli("close","G1","--accept-risk","fixture owner explicitly accepts issue")
  self.assertEqual(self.cli("view","G1")["events"][-1]["data"]["outcome"],"residual-risk")
 def test_review_stale_when_scope_changes(self):
  approve_plan(self.root,self.cli,"G1",["TC-CART-001"])
  self.cli("include","G1","TC-CART-002")
  self.assertEqual(self.cli("coverage","G1")["state"],"stale")
  self.cli("status","G1","TC-CART-001","running",ok=False)
if __name__=="__main__":unittest.main()
