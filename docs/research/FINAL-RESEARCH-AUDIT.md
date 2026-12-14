# OpenProof 研究成果独立审计总报告

审计日期：**2026-12-13**　审计性质：**独立复核**（不信任前期结论，逐项重验）
证据级别：[A] 源码/官方/实跑；[B] 公开资料/API/实测；[C] 推断
配套：`RESEARCH-EVIDENCE-INDEX.md`（证据编号）、`MARKET-NEEDS-AND-USER-PAIN-POINTS.md`、`PRODUCT-POSITIONING-DECISION.md`、`ARCHITECTURE-DECISION-RECORD.md`、`NEXT-PHASE-EXECUTION-PLAN.md`

---

## 0. 执行边界（本轮）

- **允许且已做**：读 11 份研究文档、读真实源码/测试/配置、重新查 GitHub API（配额内 9 次）、本地 git 验证提交时间、抽查源码行号、WebSearch 市场证据、实跑测试、写 6 份审计报告。
- **禁止且未做**：改核心代码/CLI/退出码/风险等级/Baseline/报告格式；加功能/依赖；改许可证；建仓/Push/Tag/Release/PyPI/宣传/上传；执行第三方代码；复制第三方源码；改用户配置。
- 项目仍是纯本地、无 `.git`、无 `.github/workflows/`；dist 哈希未变（`e9762efa…` / `46ecf8db…`）。

---

## 1. 审计范围与文档核查结果

### 1.1 逐份核查（11 份，全部存在且完整）

| 文档 | 研究对象 | 真实来源 | 源码路径/函数 | 事实/推断区分 | 研究价值 | 判定 |
|------|----------|----------|---------------|---------------|----------|------|
| `MODULAR-ARCHITECTURE-PROPOSAL.md` | 平台架构 | 官方 MCP/Cursor 文档 [B] + 推断 [C] | 引用 reviewdog/OpenProof schema | 明确 [A/B/C] | 高（含 10 问题） | 保留 |
| `GITHUB-OPEN-SOURCE-LANDSCAPE.md` | 19 项目分级 | GitHub API 2026-12-13 [B] | 表格 + 数据局限章节 | 明确 | **高但有数据错误**（§2.3） | 保留+修正 |
| `OPEN-SOURCE-DEEP-DIVE.md` | 12 项目源码 | 克隆仓库 [A] | 行号全部抽查准确（§3） | 明确 | **高**（可追溯） | 保留 |
| `OPENPROOF-COMPETITIVE-GAP-ANALYSIS.md` | OpenProof 差距 | 本地文件 [A] + 推断 | 逐能力列表 | 明确 | 高 | 保留 |
| `AI-PLATFORM-PRODUCT-STRATEGY.md` | 产品定位 | 混合 | 引用 | 明确 | 中（部分被本轮修正） | 保留+标注 |
| `AI-PLATFORM-ROADMAP.md` | 分阶段路线 | 混合 | 引用 | 明确，不虚构工期 | 中-高 | 保留 |
| `OPEN-SOURCE-ADOPTION-REGISTER.md` | 技术采用 | LICENSE [A] | 合规红线清晰 | 明确 | 高 | 保留 |
| `SELF-AUDIT-AND-INDEPENDENT-VERIFICATION.md` | 自检索引 | 指向已有研究 | — | 明确 | 中（索引，非重复） | 保留 |
| `SELF_AUDIT_AND_INDEPENDENT_VERIFICATION.md` | 自检深研 | 实测 [A/B] | D-1~D-5 + 夹具 | 明确 | **很高**（前置证据） | 保留 |
| `SELF_AUDIT_LIMITATIONS.md` | 盲区清单 | 实测 [A/B] | L1-L7 + 行号 | 明确 | **很高**（公开声明） | 保留 |
| `CONTEXT-MODE-STUDY.md` / `OPENPROOF-CONTEXT-MODE-GAP-ANALYSIS.md` | Context Mode | 源码 [A] | 18 节/7 节 | 明确 | 高 | 保留 |

### 1.2 文档体系性问题

- **命名双轨**：存在 `SELF-AUDIT-AND-…`（连字符，索引）与 `SELF_AUDIT_AND_…`（下划线，原文）两份；已在索引中说明，建议未来统一时以下划线版为准。
- **元数据错误**：`GITHUB-OPEN-SOURCE-LANDSCAPE.md` 把 `pushed_at` 当"最近提交"（§2.3），影响 gitleaks/continue/scorecard 三行。
- **遗漏项目**：生态地图缺 OpenHands（95,463★）/Cline（72,219★）（§2.4）。
- **重复研究**：无实质重复；索引文件与原文是入口/内容关系，合理。
- **决策支持度**：技术层面足够；**市场层面不足**——前期文档缺少真实用户讨论/竞品替代性分析，本轮已补。

---

## 2. 关键证据独立验证结果

### 2.1 得到确认的结论（[A]）

1. **源码行号全部准确**：gitleaks `detect.go:115/208/270/371/580/823`、trivy `artifact.go:87`/`scan.go:32/15`、aider `repomap.py:42`、semgrep 2332 测试、opengrep 12906 测试——逐项抽查匹配（`RESEARCH-EVIDENCE-INDEX.md` §3）。
2. **gitleaks 维护期**：README:12 原文 "feature complete... security patches only... shifting to Betterleaks"。
3. **context-mode 许可边界**：ELv2 source-available，Gateway 独立订阅；不可复制代码。
4. **OpenProof 真实状态**：版本 0.1.0rc1、265 测试 OK(3 skipped)、无 CI、无 .git、工具链缺失、dist 哈希一致。
5. **自检局限**：仅 1/4 检查执行、扫描范围缺陷、baseline 31 条、工具缺失——实测复现。

### 2.2 被推翻或修正的结论

| # | 前期/待验结论 | 本轮裁定 | 依据 |
|---|---------------|----------|------|
| 1 | "gitleaks 最近提交 2026-12-09" | **推翻**：真实 2026-10-23（pushed_at 误用） | `/commits` + git log（§2.3） |
| 2 | "continue 最近提交 2026-12-09" | **推翻**：真实 2026-07-21，停滞约 5 个月 | 同上 |
| 3 | "scorecard 最近提交 2026-12-11" | **修正**：真实 2026-12-08 | 同上 |
| 4 | "D-5 gitleaks 静默失败 false PASS（中/低危）" | **降级**：证据不足；已有五重防护，仅残余理论风险 | `secrets_scanner.py:238-336`（§4） |
| 5 | "统一管理器是核心差异化" | **推翻**：已有 agents/MCP Gateway 等成熟方案 | 市场证据 §5 |
| 6 | "六模块平台是当前合理路线" | **修正**：收敛为 Security 单点做深，平台远期可选 | 需求评分 + 竞品 |
| 7 | "生态地图覆盖主要项目" | **修正**：遗漏 OpenHands/Cline 两个超高星 Agent 项目 | API（§2.4） |

### 2.3 证据不足的结论（[C]，待验证）

- MCP/Cursor/Windsurf/Claude Code 官方机制：本轮未重新逐字抓取官方文档，维持 [B]，不升 [A]。
- "AI 代码 45% 含漏洞"等市场数据：均为媒体转述，未读一手报告；宣传前必须回溯一手。
- "平台远期有市场价值"：无真实用户验证，纯 [C]。

---

## 3. OpenProof 当前真实状态（独立复核，非引用历史）

| 项目 | 状态 | 证据 |
|------|------|------|
| 目录/模块 | 16 核心模块 + 16 测试文件 | `ls openproof/` |
| CLI/退出码 | 0–5、`--fail-on`、门禁 | `exit_codes.py`（mtime 12-10 未变） |
| 五检查 | git/secrets/static/deps/tests 编排 | `scanner.py::run_scan()` |
| Baseline | 31 条、rule=None、只影响 secrets | `.openproof-baseline.json` |
| 报告 | JSON 1.0 + Markdown，原子写 | `report_generator.py`/`report_io.py` |
| 隐私 | 默认脱敏 | `privacy.py` |
| 测试 | 265 OK(3 skipped) | 本轮实跑 |
| 依赖 | 零运行时依赖 | `pyproject.toml` |
| 安装 | wheel/sdist 干净 venv 可装（上轮实测）[B] | dist 哈希未变 |
| 平台 | 仅 Windows 11 + CPython 3.13 实测 [A] | 无 CI |
| CI 状态 | **无** `.github/workflows/` | `ls` |
| 自检能力 | 1/4 检查执行，不可作安全证明 | `SELF_AUDIT_LIMITATIONS.md` §0 |
| 独立验证 | 有 10 类夹具设计，未落地 | 自检研究报告 |

---

## 4. 自检可信度评估（用户特别要求）

### 4.1 五个必答问题

| 问题 | 回答 | 证据 |
|------|------|------|
| 1. 能否发现自身问题？ | **部分能**：本次审计能发现扫描范围/硬编码路径等工程问题；但依赖检测器本身正确性 | [A] D-1 实跑 |
| 2. 是否存在扫描范围遗漏？ | **是**：fallback 300 上限 + 产物目录未排除，源码 0 入扫 | [A] D-1 |
| 3. 工具缺失时是否错误 PASS？ | **否**：工具缺失正确报 SKIPPED，不报 PASS；但全仓结果因此只剩 1/4 检查 | [A] 实跑输出 |
| 4. 检查失败是否充分体现？ | **大部分是**：ERROR/SKIPPED 显式；但 D-5 残余风险（合法空 JSON 无 ERR 时） | [A] 代码 |
| 5. 不同语言/包管理器遗漏？ | **是**：无工具时 static/deps 全 SKIPPED；osv 对 pyproject.toml 参数不可用 | [A/B] D-3 |
| 6. 夹具/Baseline/忽略规则误判？ | **是**：baseline 认可 31 条把 FAIL 改 PASS，理由需人工复核；随检测器漂移 | [A] D-2 |
| 7. 自检与独立验证共享同一缺陷？ | **是（风险）**：若用 OpenProof 自报 JSON 当作独立验证输入，会继承同一盲区 | [C] |
| 8. 如何建立真正独立验证？ | 第三方工具直跑 + 10 类固定夹具 + 人工复核 baseline + 固定工具链 CI | [C] 自检研究报告 |

### 4.2 D-1~D-5 最终裁定

| 缺陷 | 裁定 | 严重度 | 必须修复? |
|------|------|--------|-----------|
| D-1 扫描范围截断/污染 | **已确认**（本轮实跑复现） | 高 | **是** |
| D-2 baseline 漂移 | **已确认**（设计特性需治理） | 中 | 治理（非删除） |
| D-3 osv 参数不可用 | **已确认** | 中 | 是（给修复指引） |
| D-4 测试硬编码本机路径 | **已确认**（6 处） | 中 | **是**（公开红线） |
| D-5 静默失败 false PASS | **证据不足→降级** | 低（残余） | 否，先用夹具验证 |

### 4.3 问题分类（用户要求）

- **已确认问题**：D-1、D-2、D-3、D-4、无 CI、元数据 pushed_at 误用。
- **已排除/推翻**：D-5 严重度（降级）、"工具缺失错报 PASS"（实为 SKIPPED）、"统一管理器差异化"（竞品已有）。
- **尚未确认**：MCP 官方机制逐字证据、市场数据一手来源、平台远期价值、跨平台行为。
- **必须修复**：D-1、D-4（公开红线）、CI（平台化前置）。
- **可以暂缓**：D-5、Context/Review/Workflow 模块、MCP。

---

## 5. 市场需求结论（摘要）

- **最强需求**：AI 代码安全验证闸门（R1评分34/35，三口径均第1）——45% AI 代码含漏洞（Veracode 转述）、2.74× PR 漏洞（CodeRabbit 转述）、仅 24% 高度信任（DORA 转述）。
- **隐私痛点真实**：Grok Build 静默上传事件引发 HN/Reddit 热议 [B]。
- **关键反证**：统一配置/多 Agent 同步痛点真实，但已有 agents/MCP Gateway/context-mode/OpenHands/Cline 占据 → 差异化不足 [B]。
- 详见 `MARKET-NEEDS-AND-USER-PAIN-POINTS.md`。

---

## 6. 产品定位与架构推荐

- **定位**：**方案 A——本地 AI 代码可信验证 CLI 单点做深**；平台（B）为远期可选，工作流平台（C）暂不纳入。六模块收敛为 Security 一个真实模块 + 研究储备。
- **架构**：**当前方案 D——独立 CLI + 可选 MCP STDIO 输出**；若未来走平台路线，用方案 B（独立进程 + 轻量管理器 + 单一 MCP 接入），否决同进程插件（A）与 Adapter 矩阵（C）。
- 详见 `PRODUCT-POSITIONING-DECISION.md`、`ARCHITECTURE-DECISION-RECORD.md`。

---

## 7. 关键风险

| 风险 | 级别 | 说明 |
|------|------|------|
| 自检可信度不足 | 高 | D-1 未修，任何"验证通过"结论范围有限 |
| 无真实 CI | 高 | 多平台/多版本从未验证，平台化前置未满足 |
| 公开红线 | 中 | D-4 本机路径在测试源码中，公开即泄露环境信息 |
| 市场叙事落后 | 中 | 平台化叙事竞品已占；单点叙事需真实基准支撑 |
| 市场数据来源 | 中 | 均为转述，宣传前需一手核实 |
| 检测器外部依赖 | 中 | gitleaks 维护期；osv 参数问题；工具链版本未固定 |

---

## 8. 最终决策建议

1. **当前不具备进入平台开发的条件**：自检可信度（D-1/D-4/无 CI）未达标，且市场证据不支持平台差异化。
2. **具备进入"阶段 0 可信度建设"的条件**：D-1/D-4 修复 + 真实 CI + 10 类夹具 + 公开基准 + D-2/D-3 治理——全部低风险、零费用、改动局部。
3. **定位收敛**：以方案 A（Security 单点做深）对外，不提"平台"直到真实用户验证 R2/R4。
4. **逐项授权**：D-1~D-5 修复、CI、可选的 doctor（改 CLI）、可选 MCP 输出——每项单独授权，不捆绑。
5. **保留研究成果**：11 份前期文档全部保留；本轮 6 份审计报告新增，不覆盖旧成果。

---

## 9. 明确结论：是否具备进入下一阶段开发的条件？

**部分具备。**

- **不具备**：进入"平台化开发"（阶段二及以后）——阻碍是①自检可信度未达标（D-1/D-4/无 CI）；②市场需求证据不支持平台差异化（统一配置/上下文赛道已被成熟项目占据）；③定位已收敛为单点做深。
- **具备**：进入 **阶段 0（可信度建设）**——只需用户对 D-1/D-4/CI 等逐项授权。这是低风险、零费用、局部改动，且是所有后续能力的硬前置。

> 本轮完成后停止，等待用户与审核方确认。不自行开始任何开发。
