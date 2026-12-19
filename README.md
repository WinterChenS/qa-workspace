# QA Workspace

**Requirement-driven local QA for AI agents** · 浏览器和桌面软件自动化测试管理 Skill

QA Workspace is an agent-agnostic, local-first QA lifecycle manager for Anvil/Pi,
Codex, Claude Code, OpenCode and other Agent Skills-compatible hosts. It
generates and tracks requirements, cases, risks, test cycles, test evidence,
defects and reports; it delegates actual interactions to your installed tools.

## Interface preview / 界面预览

Screenshots from the browser regression fixture (synthetic data, not a real product test).

![Simplified Chinese dashboard, light theme](docs/previews/dashboard-zh.png)

<details><summary>English · Dark theme</summary>

![English dashboard, dark theme](docs/previews/dashboard-en-dark.png)

</details>

## Features

- Project UUID and requirement/session isolation; independent revision and cycle history.
- Real-time local dashboard (SSE), case generation and execution progress, risk and AC coverage.
- Responsive project hub and test dashboard, Simplified Chinese / English, light/dark/system themes, accessible keyboard tabs, case selection and project search.
- Browser (WebView/Ego Lite), native desktop (agent-desktop), API and existing project-native tests.
- Script-first regression, verified script version/target/dependency tracking, bounded repair and human escalation.
- Independently observed assertions and fresh screenshots for each UI step; JSON, Markdown and HTML reports.
- Optional host adapter and explicit dependency setup; no background package installation.

## Install / 安装

Requirements: Python 3.10+, Git for installation/updates, and an actual supported
Agent host. Node/npm only for adapters that require them. The management layer
uses the Python standard library.

### Agent Skills CLI

After the repository is published, from the target machine (choose the actual host
when the installer asks):

    npx skills add https://github.com/WinterChenS/qa-workspace --skill qa-workspace

Or download the repository ZIP/tag, extract the complete skill folder and copy
it to your Agent's skills directory. Do not copy only SKILL.md.
Common directories: `~/.agents/skills`, `~/.codex/skills`, `~/.claude/skills`,
`~/.pi/agent/skills`; Anvil may use a different directory. Check host documentation.

### Managed install & update (no Node dependency)

From a trusted checked-out/downloaded version, use its bundled
`scripts/skill_manager.py`. Substitute the full actual destination folder and
a reviewed stable tag or Git commit for VERSION. Omit --ref only to select the
highest stable numeric Git tag. GitHub tags are not a cryptographic signature;
review source and pin commit SHA when reproducibility matters.

    python3 scripts/skill_manager.py check --dest ~/.agents/skills/qa-workspace
    python3 scripts/skill_manager.py install --dest ~/.agents/skills/qa-workspace --ref VERSION --yes

`status` is local; `check` queries GitHub tags without changing files. Installation
requires explicit approval of the repository, ref and destination. For an existing
installation, first stop every running dashboard and worker, then use:

    python3 scripts/skill_manager.py update --dest ~/.agents/skills/qa-workspace --ref VERSION --yes --stopped-workers

The installer downloads Git source without running it, checks required files
and rejects symlinks, stages the replacement, and keeps a backup outside the
skill directory in `.qa-skill-backups`. A managed install records commit/ref
and file hashes; modified installs are refused rather than overwritten. An
existing unmanaged install can be adopted with explicit `--adopt-existing`
after review; the old folder is backed up. The tool never updates the target
project's `.qa` database, scripts or evidence. Reload the Agent's skill registry.
To roll back, stop workers, move the new skill folder aside and restore the
reported backup to the original folder. Never replace an active source checkout
or project data directory. Host-specific package managers may have their own
update and registration workflow.

## UI language and appearance / 界面语言与主题

Use the language and appearance controls at the top right of either local page.
The UI detects browser language and system color mode by default. Preferences
are saved per local origin and passed when navigating to another project from
the hub. Switching languages preserves the current case filters and selections.
Generated requirement text, case content, raw execution logs and report files
are not machine-translated.

右上角可直接切换简体中文 / English 和浅色 / 深色 / 跟随系统，不刷新页面。
需求、用例、原始日志和报告文件保留原文。

## Start testing

Ask your agent:

> 使用 qa-workspace Skill 测试当前项目新增功能，先启动实时看板并告诉我链接，
> 自动生成用例，检查现有回归脚本，测试时提供截图证据，最后生成测试报告。

For native desktop testing:

> 使用 qa-workspace 测试本地客户端的登录、设置、原生菜单和文件选择功能。
> WebView 内容用浏览器工具，原生窗口和系统对话框用 agent-desktop；
> 缺工具先问我是否安装。保留可独立重放的脚本和每步截图。

Native prerequisites:

    python3 SKILL/scripts/qa.py --project PROJECT desktop-check

On approval install the [official desktop skill](https://github.com/vercel-labs/agent-desktop):

    npx skills add https://github.com/vercel-labs/agent-desktop --skill agent-desktop

For manual GitHub installation into a custom host, use `skill_manager.py install
--skill agent-desktop --dest ACTUAL_SKILLS/agent-desktop --ref APPROVED_REF --yes`.
The CLI is a separate dependency; official npm package `agent-desktop` or matching
release binary can be installed after approval. Check `agent-desktop status`
and permissions on the actual host. If the host stores skills in another path,
set QA_SKILL_DIRS or pass --skill-dir. See [desktop guide](references/desktop-testing.md)
for permission boundaries and script registration.

## Local dashboard

    python3 SKILL/scripts/qa.py --project PROJECT init
    python3 SKILL/scripts/qa.py --project PROJECT hub --port 0

For real QA, follow [START.md](START.md) to add a requirement, bind a session,
start scoped serve, generate cases and prepare the plan. Report the printed
local URL immediately. The management layer does not supply a native Anvil bridge;
use an actual configured Pi CLI or authorized host bridge.

## Verification and development

    python -m unittest discover -s tests -v

Use a temporary QA_REGISTRY_DIR for isolated test runs. Tests include SQLite,
scoped HTTP/SSE, evidence integrity, script dispatch, and simulated agent
adapters. Real accessibility permissions, native app screenshots, Anvil/Pi host
integration and target-specific scripts require verification on the real host.
Do not treat fixture passes as product QA. The Playwright dashboard fixture requires Playwright and a Chromium browser and covers both locales, theme persistence, mobile width, evidence gates, SSE updates and project hub. Run it using `node tests/test_dashboard.cjs` after installing Playwright and its browser. CI runs this browser scenario separately.

## Project data and contribution

Source belongs here; real project data lives in the target project `.qa`, not
this repository. Keep screenshots, logs, databases, tokens and credentials
out of public issues, PRs and Git. Use feature branches and PRs, run the CI
matrix, preserve backward compatibility, and document version changes.
