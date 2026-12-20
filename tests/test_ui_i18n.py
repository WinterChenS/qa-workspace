"""Static contract for both local web UIs; browser integration lives in test_dashboard.cjs."""
import json,re,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]/"assets"
class UIInternationalization(unittest.TestCase):
 def test_catalog_covers_both_pages(self):
  catalog=json.loads((BASE/"shared/i18n.js").read_text(encoding="utf-8").split("const dictionary=",1)[1].split(";\nconst enums=",1)[0])
  for view in ("dashboard","hub"):
   html=(BASE/view/"index.html").read_text(encoding="utf-8")
   self.assertIn('/i18n.js',html);self.assertIn('/theme.css',html)
   self.assertIn('id="language"',html);self.assertIn('id="theme"',html)
   for key in re.findall(r'data-(?:i18n|aria|placeholder)="([^"]+)"',html):
    self.assertIn(key,catalog,key)
   js=(BASE/view/("app.js" if view=="dashboard" else "hub.js")).read_text(encoding="utf-8")
   for key in re.findall(r'\bt\("([^"]+)"\)',js):
    self.assertIn(key,catalog,key)
  # Local data and evidence never go through a machine translation service.
  self.assertNotIn("https://",(BASE/"shared/i18n.js").read_text(encoding="utf-8"))
if __name__=="__main__":unittest.main()
