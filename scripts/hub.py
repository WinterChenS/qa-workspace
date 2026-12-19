"""Local project directory; does not read testing databases."""
from __future__ import annotations
import json,os,re,secrets,sqlite3,subprocess,sys,threading,queue,urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import workspace as ws
BASE=Path(__file__).resolve().parents[1]
def health(p):
 url=p.get("url")
 if not url or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",url):return False
 try:
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  with opener.open(url+"/health",timeout=.7) as r:v=json.load(r)
  return v.get("project_id")==p["id"] and not v.get("requirement_id")
 except Exception:return False
def open_project(pid):
 p=next((x for x in ws.list_projects() if x["id"]==pid),None)
 if not p or not p["exists"]:raise ValueError("Project directory missing")
 meta=ws.read_project(p["path"])
 if meta["id"]!=pid:raise ValueError("Project identity mismatch")
 if health(p):return {"url":p["url"],"reused":True}
 # Only one registered, explicit project; do not accept launch commands from a page.
 args=[sys.executable,str(BASE/"scripts/qa.py"),"--project",p["path"],"serve","--port","0"]
 env=os.environ.copy()
 for k in ("QA_AGENT_SESSION_ID","QA_REQUIREMENT_ID","QA_PROJECT_ROOT"):env.pop(k,None)
 logs=ws.registry_path().parent/"logs";logs.mkdir(exist_ok=True)
 flags={"start_new_session":True} if os.name!="nt" else {"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP}
 with (logs/(pid+".log")).open("ab") as f:
  child=subprocess.Popen(args,cwd=p["path"],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=f,text=True,**flags)
 q=queue.Queue()
 def read():
  try:q.put(child.stdout.readline().strip())
  except OSError:q.put("")
 threading.Thread(target=read,daemon=True).start()
 try:url=q.get(timeout=15)
 except queue.Empty:
  child.terminate();raise ValueError("Project dashboard did not start in time")
 if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",url):
  child.terminate();raise ValueError("Project dashboard failed to start; inspect local hub logs")
 if not health({"id":pid,"url":url}):
  child.terminate();raise ValueError("Project service identity not verified")
 if child.stdout:child.stdout.close()
 threading.Thread(target=child.wait,daemon=True).start()
 return {"url":url,"reused":False}
def serve_hub(port):
 token=secrets.token_urlsafe(32);lock=threading.Lock()
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def valid(self):
   if self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}":raise ValueError("Loopback Host required")
  def auth(self):
   self.valid()
   if not secrets.compare_digest(self.headers.get("X-QA-Token",""),token):raise ValueError("Unauthorized")
  def send(self,body,code=200,ctype="application/json; charset=utf-8"):
   if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
   self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store")
   self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
   self.send_header("X-Content-Type-Options","nosniff");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
  def do_GET(self):
   try:
    self.valid()
    from urllib.parse import urlparse
    path=urlparse(self.path).path
    if path in ("/i18n.js","/theme.css"):
     name=path[1:];mime="application/javascript" if name.endswith(".js") else "text/css"
     self.send((BASE/"assets/shared"/name).read_bytes(),ctype=mime+"; charset=utf-8");return
    if path in ("/","/hub.js","/hub.css"):
     name={"/":"index.html","/hub.js":"hub.js","/hub.css":"hub.css"}[path]
     mime={"index.html":"text/html","hub.js":"application/javascript","hub.css":"text/css"}[name]
     s=(BASE/"assets/hub"/name).read_text(encoding="utf-8").replace("__QA_TOKEN__",token)
     self.send(s.encode(),ctype=mime+"; charset=utf-8");return
    self.auth()
    if path=="/api/projects":
     rows=ws.list_projects()
     for p in rows:p["running"]=health(p)
     self.send(rows)
    else:self.send({"error":"Not found"},404)
   except (ValueError,OSError,sqlite3.Error) as e:self.send({"error":str(e)},400)
  def do_POST(self):
   try:
    self.auth()
    if self.headers.get("Origin") not in (None,f"http://127.0.0.1:{self.server.server_port}"):raise ValueError("Invalid origin")
    if self.path!="/api/open" or self.headers.get_content_type()!="application/json":raise ValueError("Invalid endpoint")
    n=int(self.headers.get("Content-Length","0"))
    if not 0<n<=10000:raise ValueError("Invalid payload")
    d=json.loads(self.rfile.read(n))
    with lock:self.send(open_project(ws.valid_id(d["id"])))
   except (ValueError,OSError,KeyError,sqlite3.Error) as e:self.send({"error":str(e)},400)
 with ThreadingHTTPServer(("127.0.0.1",port),Handler) as s:
  print(f"http://127.0.0.1:{s.server_port}",flush=True);s.serve_forever()
