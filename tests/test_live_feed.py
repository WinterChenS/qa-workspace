import re,json,sys,tempfile,subprocess,unittest,time,urllib.request
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
class LiveFeed(unittest.TestCase):
 def test_sse_updates_without_page_reload(self):
  with tempfile.TemporaryDirectory() as tmp:
   base=[sys.executable,str(BASE/"scripts/qa.py"),"--project",tmp]
   subprocess.check_output(base+["init"])
   with subprocess.Popen(base+["serve","--port","0"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
    try:
     url=p.stdout.readline().strip()
     token=re.search('name="qa-token" content="([^"]+)"',urllib.request.urlopen(url,timeout=4).read().decode()).group(1)
     hdr={"X-QA-Token":token}
     with urllib.request.urlopen(urllib.request.Request(url+"/api/events",headers=hdr),timeout=4) as live:
      self.assertIn("text/event-stream",live.headers["Content-Type"])
      def event():
       lines=[]
       while True:
        b=live.readline()
        if b==b"\n":return b"".join(lines)
        self.assertTrue(b);lines.append(b)
      self.assertIn(b"event: update",event())
      subprocess.check_output(base+["progress","--phase","design","--message","Generating boundary cases"])
      start=time.monotonic();self.assertIn(b"event: update",event());self.assertLess(time.monotonic()-start,3)
      with urllib.request.urlopen(urllib.request.Request(url+"/api/progress",headers=hdr),timeout=4) as response:
       feed=json.load(response)
      self.assertTrue(any(x["phase"]=="design" and x["message"]=="Generating boundary cases" for x in feed))
    finally:p.terminate();p.wait(timeout=5)
if __name__=="__main__":unittest.main()
