import tempfile,unittest,subprocess,re,json,time,sys,urllib.request
from pathlib import Path
from fixture_evidence import execution_script, approve_plan
BASE=Path(__file__).resolve().parents[1]
class DispatchHTTP(unittest.TestCase):
 def test_click_dispatch_and_report(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(root)]
   def cli(*args):return json.loads(subprocess.check_output(base+list(args)))
   cli("init");cli("import-cases",str(BASE/"assets/templates/cases.json"))
   src=root/".qa/scripts/fixture.py";src.write_text(execution_script())
   dep=root/"app.txt";dep.write_text("v1");cli("register-script","TC-CART-001","python","scripts/fixture.py","--dependency","app.txt")
   with subprocess.Popen(base+["serve","--port","0"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
    try:
     url=p.stdout.readline().strip();html=urllib.request.urlopen(url).read().decode()
     token=re.search(r'name="qa-token" content="([^"]+)"',html).group(1)
     def call(path,data=None):
      req=urllib.request.Request(url+path,headers={"Content-Type":"application/json","X-QA-Token":token},data=None if data is None else json.dumps(data).encode())
      return json.load(urllib.request.urlopen(req))
     call("/api/create",dict(id="UI",title="Fixture",requirement="AC-01",target="mock",environment="local"))
     call("/api/include",dict(cycle="UI",ids=["TC-CART-001"]))
     approve_plan(root,cli,"UI",["TC-CART-001"])
     batch=call("/api/queue",dict(cycle="UI",mode="verify",ids=["TC-CART-001"]))["batch"]
     def wait_report(batch):
      for i in range(50):
       v=call("/api/cycle?id=UI")
       found=next((b for b in v["batches"] if b["id"]==batch and b["report"]),None)
       if found:return v
       time.sleep(.15)
      self.fail("Batch report not generated")
     v=wait_report(batch); self.assertEqual(v["entries"][0]["status"],"passed");self.assertEqual(v["assets"][0]["state"],"verified")
     report=call("/api/batch-report?id="+batch);self.assertIn("fixture verified",report["markdown"]);self.assertIn("<table>",report["html"]);self.assertIn("data:image/png;base64,",report["html"])
     job=v["jobs"][0]["id"];self.assertEqual(call("/api/job-log?id="+job)["state"],"passed")
     new=call("/api/queue",dict(cycle="UI",mode="fast",ids=[]))["batch"]
     v=wait_report(new);self.assertEqual(v["entries"][0]["attempt"],2)
     self.assertTrue(all(b["report"] for b in v["batches"]));self.assertTrue(any(x["actor"]=="script" and x["step"] for x in call("/api/progress?cycle=UI")))
    finally:p.terminate();p.wait(timeout=5)
if __name__=="__main__":unittest.main()
