"""Read-only desktop adapter discovery. No installs or permission changes here."""
from __future__ import annotations
import os, platform, shutil, subprocess, json
from pathlib import Path

UPSTREAM="https://github.com/vercel-labs/agent-desktop"
SKILL_SUBDIR="skills/agent-desktop"
NATIVE_TAGS={"desktop","native","agent-desktop","desktop-gui"}

def is_desktop(case):
    return bool({str(t).strip().lower() for t in case.get("tags",[])} & NATIVE_TAGS)

def skill_locations(project=None, extra=()):
    home=Path.home()
    roots=[Path(p).expanduser() for p in extra]
    roots.extend(Path(p).expanduser() for p in os.getenv("QA_SKILL_DIRS","").split(os.pathsep) if p)
    if project:
        roots.extend(Path(project)/p for p in (".agents/skills",".pi/skills",".claude/skills",".codex/skills",".opencode/skills"))
    roots.extend(home/p for p in (".agents/skills",".pi/agent/skills",".claude/skills",".codex/skills",".config/opencode/skills"))
    if os.getenv("CODEX_HOME"): roots.append(Path(os.environ["CODEX_HOME"])/"skills")
    seen=set()
    for root in roots:
        candidate=root if root.name=="agent-desktop" else root/"agent-desktop"
        path=candidate/"SKILL.md"
        if path.is_file() and path not in seen:
            seen.add(path); yield str(path)

def invoke_status(binary):
    try:
        p=subprocess.run([binary,"status"],capture_output=True,text=True,timeout=10)
        if p.returncode: return "status_failed",None
        try: data=json.loads(p.stdout)
        except ValueError: return "status_unstructured",None
        if not isinstance(data,dict): return "status_unstructured",None
        if data.get("ok") is False: return "status_failed",None
        body=data.get("data",data)
        if not isinstance(body,dict): return "status_unstructured",None
        privacy=body.get("state_root_privacy")
        if isinstance(privacy,dict) and privacy.get("ok") is False:
            return "privacy_blocked",None
        # Status output varies with platform/version. Never infer all permissions from success.
        return "status_ok", body.get("supported_surfaces")
    except (OSError,subprocess.TimeoutExpired): return "status_failed",None

def detect(project=None,extra=(),probe=True):
    paths=list(skill_locations(project,extra))
    binary=shutil.which("agent-desktop")
    status,surfaces=invoke_status(binary) if binary and probe else ("not_probed" if binary else "cli_missing",None)
    return {"adapter":"agent-desktop","platform":platform.system(),"skill_paths":paths,
            "skill_found":bool(paths),"cli":binary,"status":status,"supported_surfaces":surfaces,
            "needs_install":not paths or not binary,
            "source":UPSTREAM,"skill_subdir":SKILL_SUBDIR,
            "install_skill":"npx skills add "+UPSTREAM+" --skill agent-desktop",
            "install_cli":"npm install -g agent-desktop",
            "note":"Skill visibility may be host-specific. Confirm with host; status success does not prove capture permissions."}

def blocked_reason(info, require_skill=False):
    if not info["cli"]:
        return "agent-desktop CLI missing. Ask user whether to install from "+UPSTREAM+"; no unattended installation."
    if require_skill and not info["skill_found"]:
        return "agent-desktop skill not detected. Ask user whether to install from "+UPSTREAM+" or confirm host-provided skill path (QA_SKILL_DIRS)."
    if info["status"] not in {"status_ok","status_unstructured"}:
        return "agent-desktop preflight "+info["status"]+". Review agent-desktop status locally and request any required permission. Do not bypass headless policy."
    return None
