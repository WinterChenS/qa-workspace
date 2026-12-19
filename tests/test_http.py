import json, re, subprocess, sys, tempfile, unittest, urllib.request, urllib.error
from pathlib import Path
from fixture_evidence import proof, proof_args, approve_plan
BASE=Path(__file__).resolve().parents[1]
class HTTPTest(unittest.TestCase):
    def test_dashboard_shared_store(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); cmd=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(root)]
            subprocess.run(cmd+["init"],check=True,capture_output=True)
            subprocess.run(cmd+["import-cases",str(BASE/"assets/templates/cases.json")],check=True,capture_output=True)
            with subprocess.Popen(cmd+["serve","--port","0"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
                try:
                    url=p.stdout.readline().strip()
                    self.assertTrue(url.startswith("http://127.0.0.1:"))
                    html=urllib.request.urlopen(url).read().decode()
                    token=re.search(r'name="qa-token" content="([^"]+)"',html).group(1)
                    self.assertIn("QA Workspace",html)
                    self.assertIn("function render",urllib.request.urlopen(url+"/app.js").read().decode())
                    self.assertIn(".metrics",urllib.request.urlopen(url+"/style.css").read().decode())
                    def call(path,data=None,auth=True):
                        headers={"Content-Type":"application/json"}
                        if auth:headers["X-QA-Token"]=token
                        req=urllib.request.Request(url+path,headers=headers,data=None if data is None else json.dumps(data).encode())
                        with urllib.request.urlopen(req) as r:return json.load(r)
                    with self.assertRaises(urllib.error.HTTPError):call("/api/cycles",auth=False)
                    call("/api/create",dict(id="WEB",title="Cart",requirement="AC-01",target="mock",environment="local"))
                    call("/api/include",dict(cycle="WEB",ids=["TC-CART-001"]))
                    approve_plan(root,lambda *args:json.loads(subprocess.check_output(cmd+list(args))),"WEB",["TC-CART-001"])
                    call("/api/status",dict(cycle="WEB",case="TC-CART-001",status="running",attempt=0))
                    with self.assertRaises(urllib.error.HTTPError):call("/api/status",dict(cycle="WEB",case="TC-CART-001",status="passed",attempt=1,actual="observed",evidence=[]))
                    ev=root/".qa/cycles/WEB/evidence/a1.txt";ev.write_text("Observed 53.")
                    paths,assertions=proof(root,"WEB","a1");call("/api/status",dict(cycle="WEB",case="TC-CART-001",status="passed",attempt=1,actual="observed 53",evidence=paths,assertions=assertions))
                    view=json.loads(subprocess.check_output(cmd+["view","WEB"]))
                    self.assertEqual(view["entries"][0]["status"],"passed")
                    subprocess.run(cmd+["status","WEB","TC-CART-001","retest","--actual","new build"],check=True,capture_output=True)
                    self.assertEqual(call("/api/cycle?id=WEB")["entries"][0]["status"],"retest")
                    subprocess.run(cmd+["status","WEB","TC-CART-001","running"],check=True,capture_output=True)
                    ev.with_name("a2.txt").write_text("Observed 53 after rebuild.")
                    subprocess.run(cmd+["status","WEB","TC-CART-001","passed","--attempt","2","--actual","observed 53",*proof_args(root,"WEB","a2")],check=True,capture_output=True)
                    self.assertEqual(call("/api/close",{"cycle":"WEB"})["phase"],"closed")
                finally:
                    p.terminate();p.wait(timeout=5)
if __name__=="__main__": unittest.main()
