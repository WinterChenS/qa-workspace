import tempfile,unittest,subprocess,json,re,sys,urllib.request,urllib.error,os,time
from pathlib import Path
from fixture_evidence import proof, approve_plan
BASE=Path(__file__).resolve().parents[1]
class EvidenceTest(unittest.TestCase):
 def test_arbitrary_text_rejected_and_screenshot_integrity(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(root)]
   def cli(*args):return json.loads(subprocess.check_output(base+list(args)))
   cli("init");cli("import-cases",str(BASE/"assets/templates/cases.json"))
   with subprocess.Popen(base+["serve","--port","0"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
    try:
     url=p.stdout.readline().strip();token=re.search('name="qa-token" content="([^"]+)"',urllib.request.urlopen(url).read().decode()).group(1)
     def call(path,data=None,binary=False):
      req=urllib.request.Request(url+path,headers={"Content-Type":"application/json","X-QA-Token":token},data=None if data is None else json.dumps(data).encode())
      with urllib.request.urlopen(req) as r:return r.read() if binary else json.load(r)
     call("/api/create",dict(id="E1",title="Evidence",requirement="AC-01",target="mock",environment="local"))
     call("/api/include",dict(cycle="E1",ids=["TC-CART-001"]));approve_plan(root,cli,"E1",["TC-CART-001"]);call("/api/status",dict(cycle="E1",case="TC-CART-001",status="running",attempt=0))
     bogus="cycles/E1/evidence/fake.png";(root/".qa"/bogus).write_text("not an image")
     a=[dict(step=i,observed="claimed pass",ok=True,evidence=[bogus]) for i in (1,2)]
     payload=dict(cycle="E1",case="TC-CART-001",status="passed",attempt=1,actual="claimed pass",evidence=[bogus],assertions=a)
     with self.assertRaises(urllib.error.HTTPError):call("/api/status",payload)
     paths,assertions=proof(root,"E1","real-fixture")
     payload.update(evidence=paths,assertions=assertions)
     call("/api/status",payload)
     v=call("/api/cycle?id=E1");self.assertEqual(v["entries"][0]["status"],"passed")
     self.assertEqual(len(v["entries"][0]["evidence_manifest"]),2)
     from urllib.parse import quote
     endpoint="/api/evidence-image?cycle=E1&path="+quote(paths[0])
     self.assertTrue(call(endpoint,binary=True).startswith(b"\x89PNG"))
     report=call("/api/report",{"cycle":"E1"});self.assertIn("data:image/png;base64,",Path(report["report_html"]).read_text())
     # Corrupt/replace the screenshot after recording; the viewer refuses changed bytes.
     (root/".qa"/paths[0]).write_bytes(b"tampered")
     with self.assertRaises(urllib.error.HTTPError):call(endpoint,binary=True)
     report=call("/api/report",{"cycle":"E1"});self.assertIn("Evidence missing/changed",Path(report["report_html"]).read_text())
     call("/api/status",dict(cycle="E1",case="TC-CART-001",status="retest",actual="repeat"));call("/api/status",dict(cycle="E1",case="TC-CART-001",status="running"))
     paths2,a2=proof(root,"E1","predated")
     os.utime(root/".qa"/paths2[0],(1,1))
     payload.update(attempt=2,evidence=paths2,assertions=a2)
     with self.assertRaises(urllib.error.HTTPError):call("/api/status",payload)
    finally:p.terminate();p.wait(timeout=5)
if __name__=="__main__":unittest.main()
