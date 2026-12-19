# QA Workspace v2.5 · 使用说明

解压后将整个 qa-workspace 文件夹导入 Anvil 的 Skills（或复制到你的 Agent 所支持的 Skills 目录，确保 SKILL.md 在该文件夹根目录）。不要只复制 SKILL.md：页面、脚本、用例模板都是运行依赖。需要 Python 3.10+；本管理层无第三方依赖、无云服务。实际浏览器操作由当前 Agent 的 Ego Lite 等工具执行。

自然语言调用示例：

> 使用 qa-workspace Skill，测试当前项目新增加的购物车批量修改功能。先从需求生成用例，检查库中已有测试，建立独立测试周期，在 Anvil WebView 打开测试看板，通过 Ego Lite 执行用例。每次执行后记录状态和证据，将验证可复用的自动化脚本保存到项目 .qa/scripts 下，最后报告未通过及未覆盖的内容。

> 使用 qa-workspace Skill，继续 REQ-20261219-cart 周期，从当前状态恢复，不要重复创建用例。

> 使用 qa-workspace Skill，对已修复的购物车缺陷执行定向回归并更新现有周期。

手动体验：在任意已存在的测试项目目录执行（Windows 将 python3 替换为 py -3；将 SKILL 和 PROJECT 替换成实际路径）：

```
python3 SKILL/scripts/qa.py --project PROJECT init
python3 SKILL/scripts/qa.py --project PROJECT serve --port 8765
```

打开输出的 http://127.0.0.1:8765。Agent 可通过 CLI 与页面共享同一数据库；无需单独维护 HTML。更多命令、证据要求和执行适配说明见 references/。

这不是测试执行引擎或 Anvil 插件 SDK。管理层可以独立执行；Ego Lite 具体调用及独立脚本重放需要 Agent 使用当前运行环境真正提供的接口。不会假定不存在的 Anvil API。


## v2 调度配置

先在当前项目初始化，设置已有 Agent（仅配置你实际安装、已经授权的一个）：

    python3 SKILL/scripts/qa.py --project PROJECT configure-agent pi

可替换为 claude、codex、opencode 或自定义可执行宿主桥接（custom）。需要让生成脚本自动执行独立验证时，在确认信任本地项目和生成代码后，显式增加 --allow-generated；否则候选脚本先人工审核。

    python3 SKILL/scripts/qa.py --project PROJECT register-script TC-CART-001 python scripts/cart.py --dependency src/cart.py
    python3 SKILL/scripts/qa.py --project PROJECT queue REQ-001 --mode verify --case TC-CART-001
    python3 SKILL/scripts/qa.py --project PROJECT queue REQ-001 --mode fast

例子中的项目、用例、脚本必须真实存在。看板启动自带任务 worker；无看板可用 work 或 work --once。看板支持单条、选中、全量快速/完整回归、失败重跑、验证脚本、Agent 维护、日志和取消。每批自动生成 Markdown、JSON、HTML 报告。脚本注册引擎支持 Python、Node 和 Ego Lite（实际安装 CLI）。项目原有框架可编写薄包装器，按标准结果协议返回断言和证据。自动化回放脚本无需调用模型。

Anvil 内嵌 Pi 的实际宿主桥接不是标准 Skill 自动提供的 API；可用独立 pi CLI，或由 Anvil 提供真实授权的 custom bridge 以复用已有浏览器工具。其他 Agent 同理。详细配置、脚本协议、自愈边界见 references/v2-execution.md。专业流程见 references/professional-qa.md。


## v2.1 截图门禁和报告

Agent 设计用例后自行 import-cases、include，页面实时展示，无需你在页面再次输入用例。执行每个 UI 步骤必须截取实际被测界面的 PNG/JPEG，并将截图路径绑定该步骤的断言；单纯文字日志不能通过。缺截图、格式错误、截图早于本次执行、未执行全部断言都会阻止通过状态。每张证据记录哈希及时间；HTML 报告展示预期、实际、每步截图，JSON 保留证据路径和 SHA256。看板在详情和报告窗口提供图片预览。真实截图必须来自实际浏览器/桌面执行，门禁不能鉴别伪造的图片。报告、截图可能敏感，默认本地保存。


## v2.2 业内流程审核与实时工作台

开局先启动服务并告诉用户实际 URL，之后才分析需求、逐批生成和关联用例。通过 SSE 实时同步工作阶段、当前用例/步骤、执行/缺陷/报告，浏览器页面无需手动刷新。脚本可输出 QA_PROGRESS JSON 行；Agent 使用 progress 命令主动报告真实进度。

新增结构化计划模板 assets/templates/plan.json，必须按实际需求替换示例并完成准入验证、风险评估、必测验收标准覆盖、设计维度审核。Agent 自己生成并通过 set-plan、coverage、review-plan 调用后显示在看板，不要求用户再录入。缺少覆盖或未审核时，不能启动新周期执行。缺陷分级及复测后关闭；结项检查证据哈希、全覆盖/全通过、未解决或Deferred风险。具体流程和命令参见 references/industry-review.md。

如果 v2.1 旧周期升级，旧数据保留；正式结项应先补计划。快速回归仍不调用模型，并允许应用依赖变更后重新执行之前验证过、脚本和用例定义未变化且环境兼容的脚本。脚本字节或验收定义变化需重新审查。


## v2.3 项目、需求和会话

进入实际项目目录后，Agent 会优先使用宿主提供的根目录，否则识别 Git / 已初始化项目 / 明确项目标志。每个项目独立 .qa 与唯一 ID；本机项目首页只保存项目路径、ID、服务和会话索引，不汇总测试数据。可运行 hub 打开多项目首页：

    python3 SKILL/scripts/qa.py hub --port 0

项目模式推荐：

    python3 SKILL/scripts/qa.py init
    python3 SKILL/scripts/qa.py requirement-add REQ-001 --title "登录" --file REQUIREMENT.md
    python3 SKILL/scripts/qa.py bind-session REQ-001 --id anvil:REAL-SESSION-ID
    python3 SKILL/scripts/qa.py --session anvil:REAL-SESSION-ID serve --port 0
    python3 SKILL/scripts/qa.py --session anvil:REAL-SESSION-ID create RUN-001 --title "第一轮" --target http://localhost:3000 --environment local

REAL-SESSION-ID 必须是宿主实际提供的会话标识；不存在时 bind-session 不传 --id，使用返回的 QA ID，并在本次 Agent 会话每条命令传 --session。宿主也可提供 QA_AGENT_SESSION_ID。不同需求必须新会话；同一需求可有多次周期及独立运行证据，需求变更使用 requirement-revise 保留旧版。AC 自动使用 REQ-001/AC-01 命名空间。相同项目已有用例和脚本可通过 link-case 关联当前需求版本后复用，不覆盖历史。需求页面按绑定过滤周期、进度、截图及报告。跨会话/跨项目访问被管理层拒绝，而不是禁止 Agent 任意文件工具的 OS 沙箱。

完整配置、迁移和权限说明见 references/project-scope.md。旧数据请保留 .qa，再运行 init 迁移。项目路径或需求发生变化时不要擅自合并或重绑。


## v2.4 桌面测试与安装更新

参见 README.md 与 references/desktop-testing.md。桌面用例标记 desktop，运行 desktop-check 区分 CLI/Skill 缺失或权限问题；用户允许后安装官方 agent-desktop。GUI 步骤截图门禁不变，复用 desktop Python 脚本时无需模型。


## v2.5 界面与国际化

测试看板和项目首页右上角可直接切换简体中文 / English，以及跟随系统 / 浅色 / 深色。实时当前进度始终可见，展开活动记录查看历史；筛选时显示用例数量和选中数。配置会保留在本地浏览器并在项目间跳转时传递。原始需求、任务日志和报告文件不自动翻译。
