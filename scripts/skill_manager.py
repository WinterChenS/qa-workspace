"""Explicit, reversible GitHub skill installation and update; never executes downloaded code."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile, uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE="https://github.com/WinterChenS/qa-workspace"
DESKTOP_SOURCE="https://github.com/vercel-labs/agent-desktop"
MANIFEST=".qa-skill-install.json"
SEMVER=re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
REPO=re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?$")
REF=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")

def git(*args, cwd=None):
    env=os.environ.copy()
    env["GIT_TERMINAL_PROMPT"]="0"
    # Prevent local git config from replacing the explicitly selected HTTPS source.
    env["GIT_CONFIG_NOSYSTEM"]="1"; env["GIT_CONFIG_GLOBAL"]=os.devnull
    p=subprocess.run(["git","-c","protocol.file.allow=never","-c","protocol.ext.allow=never",*args],cwd=cwd,env=env,capture_output=True,text=True,timeout=180)
    if p.returncode: raise ValueError(p.stderr.strip()[-800:] or "git failed")
    return p.stdout.strip()

def checked_source(source):
    if not REPO.fullmatch(source): raise ValueError("Use a canonical https://github.com/OWNER/REPO URL")
    return source.removesuffix(".git")

def checked_ref(ref):
    if not REF.fullmatch(ref) or ".." in ref or "//" in ref or ref.endswith(("/", ".")):
        raise ValueError("Invalid Git tag/branch/commit")
    return ref

def latest_tag(source):
    output=git("ls-remote","--tags","--refs",checked_source(source))
    tags=[]
    for row in output.splitlines():
        fields=row.split()
        if len(fields)!=2 or not fields[1].startswith("refs/tags/"):continue
        tag=fields[1].removeprefix("refs/tags/")
        match=SEMVER.fullmatch(tag)
        if match:tags.append((tuple(map(int,match.groups())),tag))
    if not tags:raise ValueError("No stable version tags; choose an explicit --ref after inspecting the repository")
    return max(tags)[1]

def remote_commit(source,ref):
    # Resolve annotated tags to their commit where exposed; otherwise raw remote ref.
    if re.fullmatch(r"[a-fA-F0-9]{40}",ref):return ref.lower()
    rows=git("ls-remote",checked_source(source),"refs/tags/"+ref+"^{}","refs/tags/"+ref,"refs/heads/"+ref).splitlines()
    choices={fields[1]:fields[0] for r in rows if len(fields:=r.split())==2}
    return choices.get("refs/tags/"+ref+"^{}") or choices.get("refs/tags/"+ref) or choices.get("refs/heads/"+ref)

def manifest(path):
    p=path/MANIFEST
    if not p.is_file():return None
    data=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data,dict):raise ValueError("Invalid install manifest")
    return data

def inventory(path):
    result={}
    count=0
    for p in sorted(path.rglob("*")):
        rel=p.relative_to(path)
        if "__pycache__" in rel.parts or rel.name==MANIFEST:continue
        if p.is_symlink():raise ValueError("Symlink not permitted in managed skill: "+str(rel))
        if p.is_file():
            count+=1
            if count>3000 or p.stat().st_size>15_000_000:raise ValueError("Unexpectedly large skill")
            result[rel.as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    return result

def validate_payload(src,name):
    if not src.is_dir() or not (src/"SKILL.md").is_file(): raise ValueError("Missing SKILL.md in expected location")
    if not re.search(r"(?m)^name:\s*"+re.escape(name)+r"\s*$",(src/"SKILL.md").read_text(encoding="utf-8")):
        raise ValueError("SKILL.md name mismatch")
    if name=="qa-workspace":
        for rel in ("scripts/qa.py","scripts/runner.py","assets/dashboard/index.html","VERSION"):
            if not (src/rel).is_file():raise ValueError("Missing "+rel)

def copy_payload(src,dest,name):
    validate_payload(src,name)
    dest.mkdir()
    if name=="qa-workspace":
        # Never transfer repository metadata or user .qa data.
        names=("SKILL.md","START.md","README.md","VERSION","LICENSE","CHANGELOG.md","scripts","references","assets","tests","docs")
    else:names=tuple(p.name for p in src.iterdir() if not p.name.startswith("."))
    for n in names:
        p=src/n
        if not p.exists():continue
        if p.is_symlink():raise ValueError("Symlinks are not allowed")
        if p.is_dir():
            inventory(p)
            shutil.copytree(p,dest/n,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        elif p.is_file():shutil.copy2(p,dest/n)
    inventory(dest)

def install_payload(src,dest,name,source,ref,commit,update=False,adopt=False):
    dest=Path(dest).expanduser().absolute()
    if dest.name!=name or dest.is_symlink():raise ValueError("Destination must be a real folder named "+name)
    if dest.exists() and not update:raise ValueError("Destination already exists; use update")
    if dest.exists():
        if not dest.is_dir() or (dest/".git").exists() or (dest/".qa").exists():
            raise ValueError("Refusing to overwrite a checkout/project data")
        validate_payload(dest,name)
        old=manifest(dest)
        if old:
            if old.get("source")!=source:raise ValueError("Installed source differs; inspect before switching repositories")
            if old.get("files")!=inventory(dest):raise ValueError("Local skill files changed; preserve/reconcile modifications first")
        elif not adopt:raise ValueError("Unmanaged installation; inspect it and explicitly use --adopt-existing to retain backup")
    elif update:raise ValueError("No existing installation; use install")
    dest.parent.mkdir(parents=True,exist_ok=True)
    backup=None
    with tempfile.TemporaryDirectory(prefix=".qa-stage-",dir=dest.parent) as tmp:
        staged=Path(tmp)/name
        copy_payload(src,staged,name)
        data={"name":name,"source":source,"ref":ref,"commit":commit,"installed_at":datetime.now(timezone.utc).isoformat(),"files":inventory(staged)}
        (staged/MANIFEST).write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        if dest.exists():
            # Backup stays outside the host's skill discovery folder when possible.
            backup_root=dest.parent.parent/".qa-skill-backups"; backup_root.mkdir(exist_ok=True)
            backup=backup_root/(name+"-"+uuid.uuid4().hex)
            dest.rename(backup)
        try:staged.rename(dest)
        except OSError:
            if backup and not dest.exists():backup.rename(dest)
            raise
    return {"installed":str(dest),"source":source,"ref":ref,"commit":commit,"backup":str(backup) if backup else None,
            "note":"Reload the agent skill registry. For updates stop all existing QA workers and servers first; project .qa data is unchanged."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("status","check","install","update"))
    p.add_argument("--skill",choices=("qa-workspace","agent-desktop"),default="qa-workspace")
    p.add_argument("--dest",required=True,help="Full destination skill folder (not parent)")
    p.add_argument("--repo",help="Canonical GitHub URL; default upstream")
    p.add_argument("--ref",help="Explicit trusted tag/branch/commit; default latest stable tag")
    p.add_argument("--yes",action="store_true",help="Owner approved exact source and destination")
    p.add_argument("--adopt-existing",action="store_true",help="Owner approved replacing unmanaged installed skill; backup retained")
    p.add_argument("--stopped-workers",action="store_true",help="All QA servers/workers stopped; required for update")
    a=p.parse_args()
    dest=Path(a.dest).expanduser().absolute()
    source=checked_source(a.repo or (SOURCE if a.skill=="qa-workspace" else DESKTOP_SOURCE))
    old=manifest(dest) if dest.exists() else None
    if a.action=="status":
        print(json.dumps({"destination":str(dest),"installed":(dest/"SKILL.md").is_file(),"manifest":old},indent=2));return
    ref=checked_ref(a.ref) if a.ref else latest_tag(source)
    if a.action=="check":
        available=remote_commit(source,ref)
        local_version=(dest/"VERSION").read_text().strip() if (dest/"VERSION").is_file() else None
        print(json.dumps({"source":source,"installed_version":local_version,"installed_ref":(old or {}).get("ref"),"installed_commit":(old or {}).get("commit"),"available_ref":ref,"available_commit":available,"matches_commit":bool(available and (old or {}).get("commit")==available),
          "note":"Compare versions and commit before approving an update; explicit branches are mutable."},indent=2));return
    if not a.yes:raise ValueError("No changes made: ask user to approve source/ref/destination before using --yes")
    if a.action=="update" and not a.stopped_workers:raise ValueError("Stop QA servers/workers and confirm before updating")
    with tempfile.TemporaryDirectory(prefix="qa-github-") as tmp:
        checkout=Path(tmp)/"repo"
        git("init",str(checkout));git("fetch","--depth=1",source,ref,cwd=checkout)
        git("checkout","--detach","FETCH_HEAD",cwd=checkout)
        commit=git("rev-parse","HEAD",cwd=checkout)
        src=checkout/"skills/agent-desktop" if a.skill=="agent-desktop" else checkout
        if a.skill=="qa-workspace" and not (src/"SKILL.md").is_file():src=checkout/"qa-workspace"
        print(json.dumps(install_payload(src,dest,a.skill,source,ref,commit,a.action=="update",a.adopt_existing),indent=2))
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        raise SystemExit("Error: "+str(exc))
