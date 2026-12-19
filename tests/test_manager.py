import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from fixture_evidence import proof_args, approve_plan

BASE=Path(__file__).resolve().parents[1]
class ManagerTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project=Path(self.temp.name)
        self.base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",str(self.project)]
    def qa(self,*args,ok=True):
        p=subprocess.run(self.base+list(args),capture_output=True,text=True)
        if ok:
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout)
        self.assertNotEqual(p.returncode,0)
        return p.stderr
    def test_lifecycle(self):
        self.qa("init"); self.qa("init")
        self.qa("import-cases",str(BASE/"assets/templates/cases.json"))
        req=self.project/"req.md"; req.write_text("AC-01 subtotal; AC-02 validation")
        self.qa("create","R1","--title","Cart","--requirement-file",str(req),"--target","local","--environment","test")
        self.qa("include","R1","TC-CART-001","TC-CART-002")
        self.qa("include","R1","TC-CART-001")
        approve_plan(self.project,self.qa,"R1",["TC-CART-001","TC-CART-002"])
        self.assertEqual(self.qa("next","R1")["case_id"],"TC-CART-001")
        self.qa("close","R1",ok=False)
        script=self.project/".qa/scripts/cart.py";script.write_text("print('example')\n")
        self.qa("link-script","R1","TC-CART-001","scripts/cart.py")
        self.qa("status","R1","TC-CART-001","running")
        self.qa("status","R1","TC-CART-001","passed","--actual","observed",ok=False)
        e=self.project/".qa/cycles/R1/evidence/a1.txt";e.write_text("Expected 53, got 29")
        self.qa("status","R1","TC-CART-001","failed","--attempt","1","--actual","Expected 53, got 29",*proof_args(self.project,"R1","a1",False))
        self.qa("defect","R1","1","resolved","--reason","not retested",ok=False)
        self.qa("status","R1","TC-CART-001","retest","--actual","fix installed")
        self.qa("status","R1","TC-CART-001","running")
        e.with_name("a2.txt").write_text("Expected 53, got 53")
        self.qa("status","R1","TC-CART-001","passed","--attempt","1","--actual","matched",*proof_args(self.project,"R1","a2"),ok=False)
        self.qa("status","R1","TC-CART-001","passed","--attempt","2","--actual","matched",*proof_args(self.project,"R1","a2"))
        self.qa("triage-defect","R1","1","--severity","high","--category","product","--notes","Reproduced wrong subtotal on fixture")
        self.qa("defect","R1","1","resolved","--reason","attempt 2")
        self.qa("status","R1","TC-CART-002","blocked","--actual","test dependency not available")
        self.qa("close","R1",ok=False)
        result=self.qa("close","R1","--accept-risk","test owner accepts gap")
        self.assertEqual(result["counts"]["passed"],1)
        self.assertEqual(result["phase"],"closed")
        self.qa("status","R1","TC-CART-002","retest","--actual","new",ok=False)
        data=self.qa("view","R1")
        self.assertTrue(any(x["data"].get("to")=="failed" for x in data["events"]))
        self.assertEqual(data["events"][-1]["data"]["outcome"],"residual-risk")
        self.assertTrue(Path(result["report_md"]).exists())
        self.qa("export-cases")
        library=self.qa("cases")
        self.assertEqual(library[0]["script"],"scripts/cart.py")
        self.qa("create","R2","--title","Regression","--requirement-file",str(req),"--target","local","--environment","test")
        self.qa("include","R2","TC-CART-001")
        self.assertEqual(self.qa("view","R2")["entries"][0]["status"],"pending")
    def test_case_snapshot(self):
        self.qa("init")
        path=BASE/"assets/templates/cases.json"
        self.qa("import-cases",str(path))
        req=self.project/"req.md";req.write_text("AC-01")
        self.qa("create","R1","--title","T","--requirement-file",str(req),"--target","local","--environment","test")
        self.qa("include","R1","TC-CART-001")
        cases=json.loads(path.read_text()); cases[0]["title"]="Updated"
        new=self.project/"cases.json"; new.write_text(json.dumps(cases))
        self.qa("import-cases",str(new))
        self.assertNotEqual(self.qa("view","R1")["entries"][0]["case"]["title"],"Updated")
        self.assertEqual(self.qa("cases")[0]["version"],2)
if __name__=="__main__": unittest.main()
