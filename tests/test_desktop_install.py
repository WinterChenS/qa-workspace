import json, tempfile, unittest, sys, subprocess
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"scripts"))
import desktop, skill_manager as sm
from evidence import ui_case

class DesktopTests(unittest.TestCase):
 def test_missing(self):
  with patch("desktop.skill_locations",return_value=iter([])),patch("desktop.shutil.which",return_value=None):
   info=desktop.detect()
   self.assertTrue(info["needs_install"])
   self.assertIn("Ask user",desktop.blocked_reason(info))
 def test_discovery_and_status(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/"agent-desktop";p.mkdir();(p/"SKILL.md").write_text("---\nname: agent-desktop\n---")
   self.assertIn(str(p/"SKILL.md"),list(desktop.skill_locations(extra=[tmp])))
   with patch("desktop.shutil.which",return_value="/fake/agent-desktop"),patch("desktop.invoke_status",return_value=("status_ok",["window"])):
    info=desktop.detect(extra=[tmp])
    self.assertIsNone(desktop.blocked_reason(info,True));self.assertFalse(info["needs_install"])
 def test_missing_skill_only(self):
  with patch("desktop.skill_locations",return_value=iter([])),patch("desktop.shutil.which",return_value="/fake/ad"),patch("desktop.invoke_status",return_value=("status_ok",None)):
   info=desktop.detect()
   self.assertIsNone(desktop.blocked_reason(info,False))
   self.assertIn("skill not detected",desktop.blocked_reason(info,True))
 def test_desktop_evidence(self):
  for tag in desktop.NATIVE_TAGS:
   self.assertTrue(desktop.is_desktop({"tags":[tag]}))
   self.assertTrue(ui_case({"tags":[tag]}))
 def test_privacy(self):
  p=subprocess.CompletedProcess([],0,json.dumps({"ok":True,"data":{"state_root_privacy":{"ok":False}}}),"")
  with patch("desktop.subprocess.run",return_value=p):
   self.assertEqual(desktop.invoke_status("fake")[0],"privacy_blocked")

class InstallTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.src=self.root/"src";self.src.mkdir();(self.src/"SKILL.md").write_text("---\nname: agent-desktop\n---\ninitial")
  self.dest=self.root/"skills"/"agent-desktop"
 def install(self,update=False,adopt=False):
  return sm.install_payload(self.src,self.dest,"agent-desktop",sm.DESKTOP_SOURCE,"v1.0.0","abc",update,adopt)
 def test_install_update_backup_and_local_change(self):
  self.install();self.assertEqual(sm.manifest(self.dest)["commit"],"abc")
  with self.assertRaises(ValueError):self.install()
  (self.src/"SKILL.md").write_text("---\nname: agent-desktop\n---\nnew")
  backup=Path(self.install(True)["backup"])
  self.assertTrue(backup.exists());self.assertIn("initial",(backup/"SKILL.md").read_text())
  self.assertIn("new",(self.dest/"SKILL.md").read_text())
  (self.dest/"SKILL.md").write_text("---\nname: agent-desktop\n---\nlocal edits")
  with self.assertRaisesRegex(ValueError,"Local skill files changed"):self.install(True)
 def test_adoption_and_project_guard(self):
  self.dest.mkdir(parents=True);(self.dest/"SKILL.md").write_text("---\nname: agent-desktop\n---")
  with self.assertRaisesRegex(ValueError,"Unmanaged"):self.install(True)
  self.assertTrue(Path(self.install(True,True)["backup"]).exists())
  (self.dest/".qa").mkdir()
  with self.assertRaisesRegex(ValueError,"project data"):self.install(True)
 def test_validation(self):
  for bad in ["file:///tmp/repo","https://github.com/owner/repo/extra","https://evil.example/a/b"]:
   with self.assertRaises(ValueError):sm.checked_source(bad)
  with self.assertRaises(ValueError):sm.checked_ref("--upload-pack=bad")
  with patch("skill_manager.git",return_value="abc refs/tags/v2.1.0\ndef refs/tags/v10.1.0\n123 refs/tags/v11.0.0-rc1"):
   self.assertEqual(sm.latest_tag(sm.SOURCE),"v10.1.0")
 def test_no_approval_no_install(self):
  p=subprocess.run([sys.executable,str(BASE/"scripts/skill_manager.py"),"install","--skill","agent-desktop","--ref","v1.0.0","--dest",str(self.dest)],capture_output=True,text=True)
  self.assertNotEqual(p.returncode,0);self.assertIn("ask user",p.stderr);self.assertFalse(self.dest.exists())

if __name__=="__main__":unittest.main()
