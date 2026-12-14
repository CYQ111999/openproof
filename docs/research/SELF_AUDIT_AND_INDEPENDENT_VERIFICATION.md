# OpenProof 自检（Dogfooding）与独立验证机制研究

版本：`0.1.0rc1`　研究日期：2026-12-13　状态：**研究结论，等待审核**
配套文档：`docs/SELF_AUDIT_LIMITATIONS.md`（盲区清单）

> 本轮为只读研究 + 文档整理。**未修改核心代码、CLI 契约、Baseline、风险等级；未删除任何测试；
> 未引入依赖或付费服务；未执行任何外部发布动作。** 所有实测均在项目内 `final-verification/dogfood/`
> 留下输出，或对源码做内存 monkey-patch（进程结束即失效，未落盘）。

---

## 0. 执行摘要

- OpenProof **适合自检**——前提是把自检当作"回归探针"，而不是"安全证书"。
- 本轮通过真实代码阅读 + 实跑，确认 **3 项真实缺陷**（L1 扫描范围截断/污染、L2 baseline 随检测器漂移、
  L3 文档新引用假 key 未纳入 baseline）和 **1 项公开前必须处理的隐私问题**
  （`test_phase3_safety.py` 硬编码本机路径）。均**只记录 + 给复现 + 给修复建议，未修改**。
- 当前自检实际只执行 **1/4** 门控检查；外部工具 gitleaks/osv-scanner 在项目内 `.tools/`，默认不在 PATH；
  ruff/bandit/pip-audit/pytest 缺失。
- 结论：自检真实价值 = 发现"已知模式回归"；独立验证价值 = 证明"检测器/集成层本身可信"。
  二者不可互相替代。

---

## 1. 检查方法（本轮实际做了什么）

1. 逐行读取 16 个模块中的 11 个关键文件：`scanner.py`、`secrets_scanner.py`、`utils.py`、`baseline.py`、
   `cli.py`、`risk_engine.py`、`dependency_scanner.py`、`test_runner.py`、`static_analyzer.py`、
   `git_analyzer.py`、`report_io.py`、`exit_codes.py`。
2. 读取 `.openproof-baseline.json`（31 条）、`.gitignore`、`pyproject.toml`、`MANIFEST.in`、测试清单。
3. 实跑 3 种自扫描：默认 PATH（baseline on / off）、`.tools` 加入 PATH（gitleaks + osv-scanner）。
4. 内存 monkey-patch `EXCLUDE_DIRS` 模拟"排除本机验证目录"的修复预期，**未落盘**。
5. 用 `command -v` 核对 9 个外部工具可用性；直接运行 `gitleaks version` 与 `osv-scanner ...` 复现真实行为。
6. 对两份新文档做隐私/断链/dist 哈希复核。

---

## 2. 当前自检机制逐项回答（对应任务第一部分 10 问）

| # | 问题 | 结论（基于当前代码/实测） |
|---|------|---------------------------|
| 1 | 执行哪些检查 | `git_changes`（上下文）+ `secrets` + `static` + `dependencies` + `tests`（后 4 为门控） |
| 2 | 扫描范围 | git 仓库=变更文件（`status --porcelain -z`，可叠加 `--base` diff，上限 500）；非 git/`clean tree`=`discover_source_files()` 全项目 fallback，上限 **300**，见 `scanner.py:32-66` |
| 3 | 排除项 | `EXCLUDE_DIRS`（`.git`/`node_modules`/`dist`/`build`/`.deps`/`reports`/`op-reports` 等）+ 生成报告名；fallback 另排除点开头目录和非凭证类未知语言文件 |
| 4 | Baseline 是否影响 | 只作用于 `secrets`：把匹配的行移入 `acknowledged_findings`，`FAIL→PASS`（当全部被认可）；31 条 `rule=None`，只按 路径+整行 SHA-256 匹配 |
| 5 | 是否被掩盖的新问题 | 是两种方向：① gitleaks 下 9 条认可失效（暴露更多）；② 文档新增假 key 6 条不在 baseline（含 1 CRITICAL）；③ 更严重的是源码 `openproof/` 因 300 截断根本没扫 |
| 6 | 外部工具是否真实执行 | 默认 PATH 全部缺失：gitleaks 回退正则、static/deps/tests SKIPPED。`.tools/` 内 gitleaks/osv 需显式加 PATH 才执行；实测 gitleaks 真跑、osv 真跑但 ERROR |
| 7 | ERROR/SKIPPED/FAIL 处理 | 分层良好：`SKIPPED`=工具不可用/空范围（不计执行）；`ERROR`=工具崩溃/超时/不可解析（门禁 exit 4）；`FAIL`=有 finding（默认 CRITICAL 才 exit 1）。`exit_codes.evaluate()` 优先 blocking finding > ERROR/unverifiable > fail-on-incomplete |
| 8 | 错误 PASS 可能 | 存在，见局限性文档 L1–L7；最主要 L1（范围截断/污染）与 L4（osv 参数不支持却可能返回合法空 JSON） |
| 9 | 能否识别自身报告生成错误 | 能：`report_io.py` 暂存+fsync+原子替换+回滚；CLI 在写失败时 exit 5 并打印 gate，但**不把 SKIPPED/ERROR 当 PASS** |
| 10 | 扫描器检查自身盲区 | 有：检测器正确性、CLI 契约、打包产物、跨平台、误报率/漏报率、baseline 可信度均不在自扫描范围 |

---

## 3. 实测数据（可复现）

### 3.1 默认 PATH（项目根，baseline on）

```
[1/5] Git Changes Analysis  SKIPPED — Not a git repository; scanned all 300 source file(s)
[2/5] Secret Detection      FAIL    — 9 findings (8 high/critical)
[3/5] Static Analysis       SKIPPED — no static analysis tool available
[4/5] Dependency Audit      SKIPPED — pip-audit not available
[5/5] Automated Tests       SKIPPED — pytest unavailable
Baseline: active (raw 9, acknowledged 1, effective 8)
Check Coverage: 1/4 (25.0%); Final Risk: CRITICAL; Gate: BLOCK (exit 1, --fail-on high)
```

复现：`python -m openproof.cli scan . --format text --no-report --fail-on high`
输出留存：`final-verification/dogfood/scan-default.txt`。

### 3.2 300 文件截断的构成（L1 证据）

```
discover_source_files() = 300 files (cap hit)
  final-verification/ : 207   <- 本机审计产物（含 2 个假 key demo/app.py）
  audit-real-scan/    :  12   <- 本机审计产物
  docs/               :  73
  openproof/          :   0   <- 源码目录完全没扫到
  tests/              :   0   <- 27 条 baseline 对应文件没扫到
  fixtures/           :   0   <- 3 条 baseline 对应文件没扫到
```

对照实验（内存排除 `final-verification/`、`audit-real-scan/` 等后）：仅 119 文件，
`openproof/` 16、`tests/` 16、`fixtures/` 6 全部纳入；baseline 认可从 1 条升到 **31 条**，
总 raw 从 9 升到 37——反证默认扫描漏掉了绝大部分源码与 baseline 样本。

### 3.3 检测器切换导致 baseline 漂移（L2 证据）

| 检测器 | raw findings | acknowledged | effective | 严重度 |
|--------|--------------|--------------|-----------|--------|
| 内置正则 | 37 | 31 | 6 | docs 假 key 多为 HIGH/possible |
| gitleaks | 28 | 22 | 6 | 同批 docs 假 key 全为 CRITICAL |

- 9 条 baseline 条目对 gitleaks 失效（`rule=None` 虽设计为跨检测器，但 gitleaks 的
  `File`/`StartLine`/`RuleID` 与行采样不同）。
- 严重度映射不同：同一 AWS 假 key，内置 `HIGH/possible`（因 placeholder 降权），
  gitleaks `CRITICAL`（`aws-access-token` 在 CRITICAL 集合）。**同一份代码，换检测器即从"不阻断"变"阻断"。**

### 3.4 osv-scanner 调用失败（L4 证据）

直接运行：`osv-scanner scan source --format json --no-resolve --lockfile pyproject.toml`
→ 输出 `could not determine extractor suitable to this file`（rc=0，非 JSON）
→ OpenProof 判 `dependencies=ERROR`（诚实，未误报 PASS），但说明该参数组合对本项目的 pyproject.toml
不可用；依赖审计实际**未完成**。

### 3.5 文档新引用假 key（L3 证据）

修复扫描范围后仍剩 6 条有效发现，全部位于 `docs/`：
`FINAL-PUBLIC-RELEASE-REPORT.md:132`、`RELEASE-0.1.0rc1/FINAL-PACKAGE-VERIFICATION.md:75`（CRITICAL）、
`RELEASE-0.1.0rc1/PUBLIC-FILE-MANIFEST.md:118(×2)/140`。这些是审计文档里引用哈希时写出的假 key 形状，
生成于 baseline 之后，未纳入 31 条豁免。

---

## 4. A/B/C/D 边界与独立验证方案

### 4.1 四类边界（详见局限性文档第 9 节）

- **A 自身**：`openproof scan` — 只回答"给定范围内是否发现已知模式"。
- **B 第三方**：直接运行 gitleaks/ruff/bandit/pip-audit/pytest — 交叉比对，不经 OpenProof 封装。
- **C 测试**：单元/集成测试 — 验证集成层（参数、子进程、解析、错误状态、映射）。
- **D 人工**：baseline 理由、假 key 性质、文档真实性、隐私红线。

### 4.2 必须独立测试的 9 个维度（Gitleaks 集成示例）

| 维度 | 独立测试要点 | 现有覆盖（`tests/`） | 缺口 |
|------|--------------|---------------------|------|
| 命令参数 | `--no-git --source --report-format json --report-path --redact` 是否齐全、顺序正确 | 部分（mock `run_command` 断言较少） | 无"参数快照"测试；改参数不会触发失败 |
| 子进程执行 | 真实二进制能跑、cwd 正确 | `test_phase3_safety.py:151` 真跑但硬编码路径 | 路径不可移植；外部机器全 skip |
| JSON 解析 | 合法数组 / 非 JSON / 空数组 / 半截 JSON | `test_audit_regressions.py:118` 非 JSON→ERROR | 空/半截 JSON 未显式覆盖 |
| 错误状态 | rc=0/1/其他、timed_out 三元组 | `test_exit_codes.py:488-531` rc=1 与规则映射 | rc=其他 + findings 并存的组合未覆盖 |
| 超时 | `run_command(timeout=180)` 后 timed_out=True → ERROR | 无专门用例 | 缺 |
| 空输出 | rc=1 但 report 文件不存在 → ERROR | 代码有（`secrets_scanner.py:250`） | 无对应用例 |
| 非零退出码 | rc≠0,1 → ERROR | 代码有（:245） | 部分 |
| 路径处理 | 绝对路径归一化为 repo-relative、中文路径 | `test_phase3_safety.py` 中文 fixture | 仅 Windows；POSIX 未测 |
| 风险等级映射 | `GITLEAKS_CRITICAL_RULES`/MEDIUM/默认 HIGH | `test_exit_codes.py:507-513` 覆盖 5 类 | 新增规则名未覆盖 |

---

## 5. 独立验证夹具设计（10 类，本轮只设计未创建）

| # | 夹具 | 预期 OpenProof 行为 | 用途 |
|---|------|---------------------|------|
| 1 | 正常安全项目（无 manifest、仅安全源码） | secrets PASS、static SKIPPED（无工具）、tests SKIPPED、coverage 低、gate 不误报 FAIL | 验证"没有发现≠工具已跑" |
| 2 | 含模拟 AWS Key | FAIL + CRITICAL + 证据脱敏 + exit 1（默认） | 检出与脱敏回归 |
| 3 | 含模拟 GitHub Token | FAIL + `github_token`/`github-pat` 映射一致 | 检测器一致性 |
| 4 | 存在依赖漏洞项目（固定旧版 requirements） | dependencies FAIL/WARNING，且明确标注工具与数据库来源 | 依赖链路 |
| 5 | 测试失败项目 | tests FAIL，finding 含失败行、脱敏 | 测试执行链路 |
| 6 | 不完整扫描项目（空目录/仅二进制） | secrets SKIPPED、coverage 下降、`--fail-on-incomplete` → exit 4 | 不把 SKIPPED 当 PASS |
| 7 | Baseline 认可项目（合成 key + 精确条目） | raw>0、acknowledged>0、effective=0、PASS；篡改行后豁免失效 | baseline 正确性 |
| 8 | 路径异常项目（`../`、绝对路径、中文名、空格） | normalize_path 拒绝/归一，无路径泄漏 | 路径安全 |
| 9 | 外部扫描器执行失败项目（mock 超时/非零/空 JSON） | ERROR（exit 4），绝不 PASS | 错误状态 |
| 10 | 报告写入失败项目（只读目录/目标文件被占用） | exit 5（REPORT_FAILED），gate 仍打印，不谎称成功 | 报告可靠性 |

> 夹具必须落在`项目内临时目录`、使用**合成值**，并在报告中标注 `synthetic`。
> 不引入新依赖；用 `unittest.mock` 模拟外部工具失败路径，用真实二进制做可选集成（skip if absent）。

---

## 6. 自检报告改进方案（研究建议，本轮不改）

### 6.1 可低成本增加（建议 P0/P1，需单独授权）

| 字段 | 语义 | 数据来源 | 备注 |
|------|------|----------|------|
| `self_audit` | bool/标记：本次是否扫描了工具自身源码 | 由扫描范围与路径判断 | 需定义"自身"；建议只作标记，不作结论 |
| `checks_executed` / `checks_total` | 门控检查执行数/总数 | `risk.executed` / `risk.total` | **已有**，复用 |
| `skipped_checks` | 未执行检查的 key 列表 | `risk.skipped_keys` | **已有**，复用 |
| `error_checks` | ERROR 状态检查 key 列表 | 遍历 `result.checks` | 新增；与 SKIPPED 分开统计 |
| `baseline_acknowledged` | 被认可数量 | `baseline_raw_findings - findings_after_baseline` | **已有**，聚合展示 |
| `independent_tool_status` | 每个外部工具的实际执行状态（ran/missing/error/version） | 现有 `ToolInfo` | 已有 `availability` 字段，建议你表中显式汇总 |
| `limitations_ref` | 指向 `docs/SELF_AUDIT_LIMITATIONS.md` 的链接 | 常量 | 文档层即可，无需改 JSON |
| `scope_summary` | 扫描文件总数、按顶层目录分布、截断标志 | `git_changes.files` / fallback 统计 | 直接对应 L1，建议优先 |

### 6.2 明确不要做的事

- **不要定义"安全覆盖率%"**：现有 `coverage_percent` 是"检查执行占比"，不是漏洞检出覆盖率。
  检查数量占比 ≠ 检测能力；对外宣传必须写明语义，禁止当作安全指标。
- 不要把 `self_audit=true` + exit 0 渲染成"OpenProof 已证明自身安全"。
- 不要在没有标注真值语料的情况下给出"检出率/准确率"数字。

---

## 7. 真实缺陷清单（本轮发现，均未修改）

### D-1（高）自检扫描范围截断 + 本机产物污染
- **复现**：`python -m openproof.cli scan . --format json --no-report --fail-on none --no-baseline`，
  观察 `git.files` 按顶层目录分布：207 个 `final-verification/`、12 个 `audit-real-scan/`、
  0 个 `openproof/`；`files_scanned=300`（上限）。
- **影响**：非 git 场景自检漏扫全部源码；本机假 key 验证产物被当成项目泄露，产生误导性 CRITICAL。
- **修复建议**：① `EXCLUDE_DIRS` 增加 `final-verification`、`audit-real-scan`、`openproof.egg-info`、
  `.ruff_cache`、`final-verification`；② fallback 尊重 `.gitignore`；
  ③ 达到 300 上限时在报告中显式警告"范围不完整"；④ 提供 `--scope=package|all` 显式选择。
- **不需新依赖**。

### D-2（中）Baseline 随检测器/文档漂移
- **复现**：同一项目分别用内置正则与 gitleaks 扫描，`acknowledged` 31 vs 22；修复扫描范围后仍有 6 条新发现。
- **影响**："豁免数量"不是稳定属性；换检测器或新增审计文档即改变门禁结论。
- **修复建议**：baseline 条目支持显式 `rule`（跨检测器别名已有 `_CANONICAL_RULES` 基础），
  文档示例统一用不可匹配占位符（如 `AKIA<EXAMPLE>`）；新增 `--audit-doc` 目录豁免需谨慎评估。
- **不需新依赖**。

### D-3（中）osv-scanner 参数对 pyproject.toml 不可用
- **复现**：见 3.4 节命令与输出。
- **影响**：有 pyproject.toml 的项目依赖审计实际未完成（当前诚实报 ERROR，但未给出可执行修复指引）。
- **修复建议**：对 PEP 621 项目改用 `pip-audit .` 或 `osv-scanner --lockfile=requirements.txt`（需先锁文件），
  或在 detail 中明确写"当前 pyproject.toml 无 lockfile，osv-scanner 不支持直接解析，请安装 pip-audit"。
- **不需新依赖**（两者均为可选外部工具）。

### D-4（中，公开前必须处理）测试硬编码本机路径
- **复现**：在 `tests/test_phase3_safety.py` 中搜索"开发机绝对路径前缀"，命中 156/162/178/186/192/203 行。
  （具体路径已从此文档隐去，避免二次泄漏；以源码文件为准。）
- **影响**：源码进入公开仓库即暴露本机目录结构与用户名；且外部机器这些测试静默 skip，
  使"真实 gitleaks 集成测试"在 CI 中**从未运行**。
- **修复建议**：改用 `Path(__file__).resolve().parents[1] / ".tools" / "gitleaks.exe"` + env 覆盖；
  缺失时 skip（保留），但 CI 中应通过安装 gitleaks 保证真跑。
- **不需新依赖**。

### D-5（低）gitleaks 静默失败理论漏检
- **复现**：代码 `secrets_scanner.py:292` 仅在 `ERR|error=` 命中时判 ERROR；可构造 rc=1 + 空报告 + 无 ERR 日志的 mock。
- **影响**：理论上存在 false PASS；实际 gitleaks 版本会打印 ERR。
- **修复建议**：增加"rc=1 且 findings=0 且 detail 无明确 'no leaks' 证据"→ ERROR 的兜底。
- **不需新依赖**。

---

## 8. 建议增加的功能（按优先级，均未实施）

### P0（低成本、高价值）
1. **修复 D-1**：排除本机验证目录 + 300 上限显式警告 + `scope_summary` 报告字段。
2. **修复 D-4**：移除测试硬编码路径（公开前红线）。
3. **自检报告链接局限性文档**：报告尾部固定一行 `See docs/SELF_AUDIT_LIMITATIONS.md`。

### P1（中期）
4. **独立验证夹具 10 类**（第 5 节）落地为 `tests/test_independent_verification.py`。
5. **CI 固定工具链**：显式安装 gitleaks/ruff/bandit/pip-audit，使自检从 1/4 提升到 4/4。
6. **报告新增 `error_checks`/`independent_tool_status`**（第 6.1 节）。
7. **检测器一致性测试**：同一批合成样本，内置正则与 gitleaks 的严重度/数量差异需有明确断言与说明。

### P2（长期）
8. 跨平台 baseline 矩阵、真值语料与漏报率度量、打包产物自检。

---

## 9. 暂时不应修改的问题

- **不改 CLI 契约**：退出码 0–5、参数名、gate 语义保持稳定。
- **不改风险等级定义**：不因 gitleaks 把文档假 key 标 CRITICAL 就全局降级。
- **不删除 baseline**：它是设计上正确的"精确豁免"机制；只修漂移问题。
- **不把 SKIPPED/ERROR 改成 PASS**：这是安全红线。
- **不引入付费 API/依赖**：外部工具均为可选、开源、本地。
- **不用 `coverage_percent` 做宣传**：语义是检查执行占比。
- **不在本轮改任何核心代码**：按用户限制，仅记录、给复现与建议。

---

## 10. 下一阶段实施优先级

1. **P0-1 D-1 扫描范围**（1 个文件，改动小，收益最大；需授权）。
2. **P0-2 D-4 本机路径**（公开前必须，改动小；需授权）。
3. **P0-3 文档新假 key 处置**（决定 baseline 增条目 vs 改写示例；需人工确认）。
4. **P1-5 CI 工具链**（与"公开发布方案 B"绑定，需单独授权）。
5. **P1-4 独立验证夹具**（10 类，工作量中等，可与 CI 并行）。

---

## 11. 最终汇报要点

1. **是否适合自检**：适合做回归探针，不适合做安全证明；需独立验证配套。
2. **真实价值**：发现"已知模式回归"、baseline 漂移、扫描范围缺陷；本次研究即证明自检能发现自身工程问题。
3. **当前盲区**：检测器正确性、CLI 契约、打包产物、跨平台、误报率/漏报率、baseline 可信度、本机产物污染与截断。
4. **独立验证方案**：A/B/C/D 四层；9 个 gitleaks 集成维度；10 类夹具；CI 固定工具链。
5. **实际缺陷**：D-1~D-5（如上，含复现与修复建议，均未改）。
6. **建议增加**：scope_summary、error_checks、independent_tool_status、limitations_ref；10 类独立夹具。
7. **暂不修改**：CLI 契约、风险等级、baseline 删除、SKIPPED/ERROR 改 PASS、付费依赖、伪覆盖率宣传。
8. **优先级**：P0 先修 D-1/D-4 + 假 key 处置，再 P1 CI 与夹具。

---

## 12. 参考资料与产物路径

- 源码：`openproof/{scanner,secrets_scanner,utils,baseline,cli,risk_engine,dependency_scanner,test_runner,static_analyzer,git_analyzer,report_io,exit_codes}.py`
- 配置：`.openproof-baseline.json`（31 条）、`.gitignore`、`pyproject.toml`、`MANIFEST.in`
- 测试：`tests/` 共 16 文件、逾 240 个测试方法；重点 `test_phase3_safety.py`、`test_exit_codes.py`、`test_audit_regressions.py`
- 实测输出：`final-verification/dogfood/{scan-default,scan-nobase,scan-full}.txt/json`（本机证据，gitignored）
- 配套文档：`docs/SELF_AUDIT_LIMITATIONS.md`
- 哈希基线：`dist/openproof-0.1.0rc1-py3-none-any.whl` SHA-256 `e9762efa…f9f87`；
  `dist/openproof-0.1.0rc1.tar.gz` SHA-256 `46ecf8db…c33638`（本轮未改，复核一致）
