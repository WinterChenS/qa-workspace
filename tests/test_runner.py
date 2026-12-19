import json, tempfile, subprocess, sys, unittest, time
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
from fixture_evidence import execution_script, approve_plan
SCRIPT=execution_script()
BROKEN=execution_script("failed")
class RunnerTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.project=Path(self.temp.name)
  self.base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(self.project)]
  self.qa("init");self.qa("import-cases",str(BASE/"assets/templates/cases.json"))
  req=self.project/"req.md";req.write_text("AC-01 subtotal; AC-02 validation")
  self.qa("create","C1","--title","Cart","--requirement-file",str(req),"--target","http://localhost","--environment","local")
  self.qa("include","C1","TC-CART-001","TC-CART-002")
  approve_plan(self.project,self.qa,"C1",["TC-CART-001","TC-CART-002"])
  self.dep=self.project/"app.py";self.dep.write_text("version=1")
  self.script=self.project/".qa/scripts/cart.py";self.script.write_text(SCRIPT)
 def qa(self,*args,ok=True):
  p=subprocess.run(self.base+list(args),capture_output=True,text=True,timeout=30)
  if ok:
   self.assertEqual(p.returncode,0,p.stderr)
   return json.loads(p.stdout)
  self.assertNotEqual(p.returncode,0);return p.stderr
 def reg(self):return self.qa("register-script","TC-CART-001","python","scripts/cart.py","--dependency","app.py")
 def run_job(self,mode="full",case="TC-CART-001"):
  self.qa("queue","C1","--mode",mode,"--case",case)
  self.assertTrue(self.qa("work","--once")["executed"])
  return self.qa("batches","C1")
 def state(self):return self.qa("assets")[0]["state"]
 def test_verified_fast_and_diff(self):
  self.reg();self.assertEqual(self.state(),"generated")
  self.run_job("fast")
  self.assertEqual(self.qa("jobs","--cycle","C1")[0]["state"],"skipped")
  self.run_job("verify")
  self.assertEqual(self.state(),"verified")
  self.run_job("fast")
  self.assertEqual(self.qa("view","C1")["entries"][0]["status"],"passed")
  self.dep.write_text("version=2")
  self.assertEqual(self.state(),"stale")
  self.run_job("fast");self.assertEqual(self.state(),"verified")
  self.assertTrue(all(Path(x["report"]).is_file() for x in self.qa("batches","C1")))
  self.script.write_text(SCRIPT+"\n# changed")
  self.assertEqual(self.state(),"needs_review")
  self.run_job("fast");self.assertEqual(self.state(),"needs_review")
 def test_missing_agent_and_cancel(self):
  v=self.qa("queue","C1","--case","TC-CART-002")
  jobs=self.qa("jobs","--cycle","C1");self.qa("cancel",jobs[0]["id"])
  self.assertEqual(self.qa("jobs","--cycle","C1")[0]["state"],"cancelled")
  self.assertTrue(Path(self.qa("batches","C1")[0]["report"]).is_file())
  self.run_job("full","TC-CART-002")
  self.assertEqual(self.qa("view","C1")["entries"][1]["status"],"blocked")
 def test_agent_candidate_and_heal(self):
  # A fake agent adapter deterministic fixture, not a real LLM: mimics result/candidate protocol.
  a=self.project/"agent.py"
  a.write_text(SCRIPT+"\nscript=Path(c['project'])/'.qa/scripts'/('candidate-'+c['job_id']+'.py');script.write_text("+repr(SCRIPT)+")\nresult['candidate']={'engine':'python','path':'scripts/'+script.name,'dependencies':['app.py']}\nPath(c['result_file']).write_text(json.dumps(result))")

  self.qa("configure-agent","custom","--argv-json",json.dumps([sys.executable,str(a)]),"--allow-generated","--timeout","30")
  self.run_job("full")
  self.assertEqual(self.state(),"verified")
  old=self.qa("assets")[0]["path"]
  self.script.write_text(BROKEN);self.reg()
  self.run_job("full")
  self.assertEqual(self.state(),"verified")
  self.assertNotEqual(self.qa("assets")[0]["path"],old)
  self.assertTrue(any(x["event"]=="healing" for x in self.qa("asset-history","TC-CART-001")))
 def test_no_false_green(self):
  self.script.write_text("print('I pass')\n");self.reg();self.run_job("verify")
  self.assertEqual(self.qa("view","C1")["entries"][0]["status"],"blocked")
  self.assertNotEqual(self.state(),"verified")
if __name__=="__main__":unittest.main()
