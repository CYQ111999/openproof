# OpenProof 新会话交接状态报告

生成日期：**2026-12-13**　性质：**初始化核对（只读）**　状态：**等待用户逐项授权**

> 证据级别：[A] 源码/官方文档/本机实跑；[B] 可信公开资料/实测；[C] 分析推断；[D] 未验证设想。
> 本轮只做检查、阅读、核对与本报告撰写；**未修改核心代码、CLI、退出码、Baseline、报告格式、依赖、许可证或 CI**；
> **未启动 T1/T2/T3**；未执行任何外部发布动作。

---

## 1. 本次交接理解

- 项目背景、历史成果、战略调整、权限边界已完整接收。
- 当前阶段：**阶段 0 —— 可信度建设**（修已确认的基础问题，不新增产品功能）。
- 用户本轮明确：仅授权初始化核对；`skip` T5/T6；CLI/schema/MCP 与一切外部动作"都不动"。
- 前六份审计报告仅为**决策依据**，不构成实施授权。T1/T2/T3 的修改授权仍未给出。

## 2. 当前产品定位

- **方案 A（本地 AI 代码可信验证 CLI，单点做深）**为当前路线 [A/B]。
- 平台化（前期方案 B）降级为远期可选；工作流平台（C）不做 [C]。
- 架构：当前方案 D（独立 CLI + 可选 MCP STDIO 输出）；MCP 属需授权的可选项，本轮不实施 [C]。
- 六模块收敛：Security 是唯一真实模块，其余为研究储备 [B/C]。

## 3. 当前工程状态（本轮实测 [A]）

| 项目 | 实测结果 |
|------|----------|
| 版本 | `0.1.0rc1` |
| 核心源码 mtime | 12-10（`risk_engine.py` 12-09），本轮未变 |
| 测试 | `Ran 265 tests` / `OK (skipped=3)` / 退出码 0 |
| dist 哈希 | wheel `e9762efa536525e29d8da702090fc1bb53878c3b023bd8d9fc034e44206f9f87`；sdist `46ecf8db4b647780b437db12d37093bc2e75589906f70457aebef357f0c33638`（未变） |
| Git 仓库 | 无 `.git` |
| CI | 无 `.github/workflows/`（真实缺口） |
| 研究文档 | `docs/research/` 17 份（含本轮新增本报告前为 17） |
| 工具链 | gitleaks/osv-scanner 仅在 `.tools/`（被 gitignore，不在 PATH）；ruff/bandit/pip-audit/pytest 缺失 [A] |
| 平台验证 | 仅 Windows 11 + CPython 3.13.14 [A] |
| 公开文件集 | 上一轮记录 145；本轮新增本报告后为 146（见 §10 复核） |

## 4. 最新审计成果（六份报告，全部存在且已读 [A]）

| 文档 | 作用 |
|------|------|
| `FINAL-RESEARCH-AUDIT.md` | 总审计：证据重验、D-1~D-5 裁定、阶段 0 结论 |
| `MARKET-NEEDS-AND-USER-PAIN-POINTS.md` | 十类用户/痛点、需求评分（R1=34/35 第一） |
| `PRODUCT-POSITIONING-DECISION.md` | 三方案评估，推荐方案 A |
| `ARCHITECTURE-DECISION-RECORD.md` | 四架构备选，当前推荐方案 D |
| `NEXT-PHASE-EXECUTION-PLAN.md` | T1–T6、O1–O3 定义与授权点清单 |
| `RESEARCH-EVIDENCE-INDEX.md` | 证据编号索引，其余报告引用 |

早期研究文档（Context Mode、GitHub 生态、平台研究、自检等）均保留，未覆盖。

## 5. 已确认问题（[A]，本轮复核仍存在）

| 编号 | 问题 | 严重度 | 源码位置（实测） |
|------|------|--------|------------------|
| D-1 | fallback 300 截断 + 产物目录未排除 → 源码整体漏扫 | 高 | `openproof/scanner.py:18-24`（`EXCLUDE_DIRS` 无 `final-verification/`/`audit-real-scan/`，`MAX_FALLBACK_FILES=300`），`:32-66`（`discover_source_files`） |
| D-2 | baseline 随检测器漂移（内置 raw37/ack31 vs gitleaks raw28/ack22） | 中（设计特性，需治理） | `.openproof-baseline.json`；`baseline.py` |
| D-3 | osv-scanner 参数对 `pyproject.toml` 不可用（报 ERROR，非 PASS） | 中 | `dependency_scanner.py` |
| D-4 | 测试硬编码本机绝对路径（6 处，外部机器全 skip） | 中（公开红线） | `tests/test_phase3_safety.py:156/162/178/186/192/203`（本轮 grep 6 处命中） |
| M-1 | 生态地图把 `pushed_at` 当提交时间 | 低（文档错误） | `GITHUB-OPEN-SOURCE-LANDSCAPE.md` |
| M-2 | 生态地图遗漏 OpenHands/Cline | 低（文档遗漏） | 同上 |
| — | 无真实 CI | 高（平台化前置） | `.github/workflows/` 不存在 |

## 6. 被推翻或降级的问题

- **D-5**（gitleaks 静默失败 false PASS）：由"确定性缺陷"**降级为残余理论风险** [A]。`secrets_scanner.py` 已有 rc∈{0,1}、report 文件检查、JSON 解析、空扫描 SKIPPED、ERR 正则五重防护。**不得重新描述为已确认漏洞**。
- **"工具缺失错报 PASS"**：推翻——实为 SKIPPED，不报 PASS [A]。
- **"统一管理器是核心差异化"**：推翻——已有 agents/MCP Gateway/context-mode 等成熟方案 [B]。
- **GitHub 提交时间**：gitleaks 真实 2026-10-23（非 12-09）、continue 2026-07-21（非 12-09）、scorecard 2026-12-08 [A]。
- **"生态地图覆盖主要项目"**：修正——遗漏 OpenHands(95,463★)/Cline(72,219★) [B]。

## 7. T1 / T2 / T3 状态（从报告与真实代码填充）

| 任务 | 问题 | 源码位置 | 证据 | 修改范围 | 验收标准 | 当前授权 |
|------|------|----------|------|----------|----------|----------|
| T1 | D-1 扫描范围 | `scanner.py:18-24,32-66` | 实测 300 文件中 197 来自 `final-verification/`、12 来自 `audit-real-scan/`，`openproof/`、`tests/` 源码 0 入扫；本轮只读复核确认常量未变 | `scanner.py` + 新增专项测试 | 产物目录入扫 0；源码入扫 >0；截断显式标记；dist 哈希按流程重签 | **未授权** |
| T2 | D-4 路径隐私 | `tests/test_phase3_safety.py:156/162/178/186/192/203` | 本轮 grep 确认 6 处本机绝对路径及脱敏断言 | 仅测试文件 | 测试目录内不再含本机绝对路径/工作目录名字面量；265+ 测试仍全绿 | **未授权** |
| T3 | 无 CI | `.github/workflows/`（不存在） | 本轮 `ls` 确认无 workflow | 新建 workflow 文件（不建仓/不推送） | Linux + Windows 4/4 门控状态明确；外部工具版本固定 | **未授权** |

依赖顺序：T1/T2 可并行 → T4（夹具）→ T5（基准）；T3 须在 T1/T2/T4 稳定后。

## 8. 尚待用户授权事项（全部未授权）

| # | 事项 | 涉及 | 本轮用户表态 |
|---|------|------|--------------|
| T1 | 改 `scanner.py` 修 D-1 | 核心代码 | 未授权 |
| T2 | 改测试硬编码路径 | 测试文件 | 未授权 |
| T3 | 新建 CI workflow | `.github/workflows/` | 未授权 |
| T4 | 10 类独立验证夹具 | 测试文件 | 未授权 |
| T5 | 可复跑公开基准 | 文档/脚本 | `skip` |
| T6 | D-2/D-3 治理 | 文档/扫描参数 | `skip` |
| O1 | doctor 子命令 | **CLI 契约** | 都不动 |
| O2 | MCP STDIO 输出 | 输出模式/依赖 | 都不动 |
| O3 | JSON schema 1.1 | **报告格式** | 都不动 |
| T8 | 任何公开/发布动作 | 建仓/Push/Release/PyPI/宣传 | 都不动 |

## 9. 下一步建议

1. 若启动阶段 0：优先授权 **T1 + T2**（零费用、收益最大、风险最低），逐项确认、独立验收。
2. 每项完成后复核：265 测试全绿、dist 哈希（触及打包文件时重签）、新文档隐私扫描（禁本机路径/用户名/电话）、断链、公开文件数、无 `.git`。
3. 待 T1/T2/T4 稳定后再评估 T3 CI；O1–O3 与平台化需更有力的授权与证据。
4. **授权前不自行开始任何开发**。阶段 0 全部验收后，再讨论可选事项或平台化（需重新 ADR）。

## 10. 本轮复核清单（初始化，只读）

- 六份审计报告：全部存在且已读 [A]。
- 核心源码 mtime：12-10，与上一轮一致 [A]。
- 测试：265 OK (skipped=3)，exit 0 [A]。
- dist 哈希：与基线一致 [A]。
- `.git` / CI：均无 [A]。
- 本报告隐私：无本机绝对路径、用户名、电话、密码字面量（见 §11 复核） [A]。
- 断链 / 公开文件数：见最终汇报 [A]。
