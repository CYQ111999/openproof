# D-1 修复证据报告

日期：**2026-12-13**　性质：**自主研发修复 + 独立验证**　状态：**待用户审阅**

> 证据级别：[A] 源码/本机实跑；[B] 官方文档/可信公开资料；[C] 推断。
> 本轮在用户授予的 OpenProof 自主研发权限内执行；未执行任何对外发布动作。

---

## 1. 当前状态

| 项 | 修复前 | 修复后 |
|---|---|---|
| 版本 | 0.1.0rc1 | 0.1.0rc1（未变） |
| 核心代码 | mtime 12-10 | `scanner.py` 本轮修改；其余 15 模块未变 |
| 测试 | 265 OK (3 skipped) | **281 OK (3 skipped)**（+16 D-1 专项） |
| fallback 扫描范围 | 300 文件中产物 202、`openproof/`+`tests/` 源码 **0 入扫** | **137 文件：源码 16 + 测试 17 + fixtures 6 全部入扫，产物 0** |
| 截断 | 静默 `return sorted(out)` | 显式 `truncated` + `scope_summary` + INCOMPLETE 标记 |
| dist 哈希 | e9762efa… / 46ecf8db… | 未重建（见 §6，产物与源码存在已知不一致） |

**D-1 根因（三层，[A]）**：
1. `EXCLUDE_DIRS` 仅黑名单 + 点前缀过滤；`final-verification/`、`audit-real-scan/` 非点开头 → 入扫。
2. `os.walk` 顺序不确定 + `MAX_FALLBACK_FILES=300` 提前 `return`：字母序靠前的产物/文档挤满名额，`openproof/` 源码 0 入扫。
3. 截断无任何报告字段体现，用户无法知道扫描不完整。

复现命令输出（修复前）：
```
TOTAL 300 | final-verification 190 | docs 90 | audit-real-scan 12 | root 8
openproof 0 | tests 0 | fixtures 0
```

---

## 2. 开源项目研究

研究对象以本地克隆源码 [A] 与官方文档 [B] 为准。

| 项目 | 研究方式 | 最值得借鉴 | 是否采用 |
|------|----------|-----------|----------|
| **gitleaks** | 官方 README [B] | 显式区分 `git` / `dir` / `stdin` 三种扫描模式；`--max-target-megabytes` 大小上限；`.gitleaksignore` 指纹忽略；`gitleaks:allow` 行内豁免 | 采用「显式范围策略」思想（报告记录 mode/strategy）；大小上限机制本已存在（`MAX_FILE_BYTES`）；不引入 gitleaks 二进制逻辑，保持零依赖 |
| **semgrep** | 本地克隆源码 [A] | `.semgrepignore` / ignore-patterns 显式忽略文件；`respect_semgrepignore` 开关 | 采用「从 `.gitignore` 读取目录排除」——与 semgrep 尊重 ignore 文件的理念一致 |
| **ripgrep（概念）** [B] | 通用实践 | 默认尊重 `.gitignore`，但 glob/negation 语义复杂 | **部分采用**：只读取简单目录条目，跳过 glob/否定/嵌套路径，避免猜错语义漏掉真实源码 |

**实际使用的工具**：无新增外部工具。本次 D-1 修复仅需标准库（`os.walk` / `pathlib` / `dataclasses`），符合零运行时依赖约束。

**值得未来集成**：gitleaks 的 `dir` 模式作为 secrets 交叉验证工具（已在 `.tools/`，需固定版本 + PATH，属 T4 夹具范畴）。

**未采用的设计及原因**：
- 完整 gitignore 解析（glob/negation）：语义复杂，误判会隐藏真实源码，违背"不让产品放过问题"。
- 引入 pathspec 等第三方库：违反零依赖红线。
- 把产物目录名硬编码进产品：产品应通用；改为读取用户项目 `.gitignore`，更正确。
- 提高 `MAX_FALLBACK_FILES` 到很大值：治标不治本，且大仓库仍有截断，未解决"显式化"问题。

说明：本地 `_research/` 现有 8 个仓库副本（gitleaks/continue/aider/context-mode 目录本轮已不在），故 gitleaks 以官方 README 为据 [B]，semgrep 以本地源码为据 [A]。

---

## 3. 修改记录

**修改文件**：
1. `openproof/scanner.py`（核心，唯一修改的运行时代码）
2. `tests/test_scan_scope.py`（新增，16 项独立测试）

**技术方案**：
- 新增 `DiscoveryResult` dataclass：`files / total_candidates / limit / truncated / excluded_dirs / skipped_oversized`。
- 新增 `_gitignore_excluded_dirs(root)`：读取项目根 `.gitignore` 的**简单目录条目**（跳过 glob、否定、嵌套路径）。绝不修改 `.gitignore`，绝不用它抑制已发现的问题。
- 新增 `_discovery_priority(rel)`：凭证(0) < 源码(1) < 其他(2) < 文档(3)，稳定排序。
- 重写 `discover_source_files_detailed()`：先完整收集 → 排序 → 截断 → 返回带元信息的结构；`discover_source_files()` 保留原签名作兼容包装。
- `run_scan()` fallback 分支写入 `git_changes.metrics["scope_summary"]`，并在 summary/detail 追加 `INCOMPLETE` 警告。

**为什么采用该方案**：同时解决三个根因（排除、顺序/截断、可审计），且改动局部、零依赖、跨平台。

**兼容性影响**：
- `scope_summary` 新增在既有可扩展 `metrics` 字典内，`schema_version` 仍为 1.0，报告格式契约未变。
- `discover_source_files()` 外部行为保持返回 `List[str]`，旧调用方不受影响。
- 未改 CLI、退出码、Baseline、风险等级、许可证。

回滚方案：`final-verification/d1-code-backup/scanner.py.bak`（gitignored，SHA-256 `c76d120c…`）。

---

## 4. 测试记录

| 类别 | 结果 |
|------|------|
| 针对性测试 `tests.test_scan_scope` | **16/16 OK** |
| 完整测试套件 | **281 tests OK (skipped=3)**，exit 0 |
| 测试环境 | Windows 11 + CPython 3.13.14，无 pytest/ruff/bandit/pip-audit |

**针对性测试覆盖**（断言均对显式期望文件集，非 OpenProof 自报 PASS）：
- 源码/测试入扫；嵌套目录；凭证文件（`.env`/`.pem`）仍入扫
- 内置产物目录排除；`.gitignore` 声明目录排除；glob 规则不误伤源码；自身报告不重扫
- 截断显式化：limit=5 时 `truncated=True` 且计数正确；小 cap 下源码优先于文档
- 空树候选 0；空扫描 secrets 不为 PASS
- `scope_summary` 写入报告；截断端到端在 summary/detail 显示 INCOMPLETE
- git-diff 模式无回归；路径统一 `/` 分隔符

**自扫描结果（dogfooding，[A]）**：
```
命令: python run.py scan . --format json --output ... ; EXIT=1
git summary: Not a git repository; scanned all 137 source file(s) instead
scope_summary: selected=137, total_candidates=137, limit=300, truncated=false,
               skipped_oversized=0, excluded_dir_count=33
git files: docs 90 | tests 17 | openproof 16 | fixtures 6 | root 8(配置文件)
secrets status: FAIL (2 CRITICAL)  risk overall: CRITICAL  gate: BLOCK exit 1
```
关键解读：退出 1 来自**测试夹具与审计文档中的合成 key**被真实检出（含新测试 `test_scan_scope.py:53/54` 的 AWS 假 key 与假私钥）。这**证明**源码/测试确实进入 secrets 扫描、检测能力真实保留。按用户红线，未把这些合成 key 加入 baseline 或忽略规则来制造 PASS。

**扫描范围证据（修复前后对比，[A]）**：
| 目录 | 修复前 | 修复后 |
|------|-------|-------|
| openproof/ | 0 | **16** |
| tests/ | 0 | **17** |
| fixtures/ | 0 | **6** |
| docs/ | 90 | 90 |
| final-verification/ | 190 | **0** |
| audit-real-scan/ | 12 | **0** |
| 合计入扫 | 300（截断） | 137（完整，无截断） |

---

## 5. 安全与回归检查

| 检查项 | 结果 |
|--------|------|
| CLI 契约/参数 | 未改 |
| 退出码 0–5 | 未改；自扫描 exit 1 为真实合成 key 命中 |
| 报告 Schema | `schema_version=1.0` 未变；仅 `git_changes.metrics` 新增键（既有可扩展字典） |
| Baseline | 未改；未新增任何豁免 |
| 风险评级 | 未改；自扫描 CRITICAL 为真实发现 |
| 新依赖 | 无，纯标准库 |
| 隐私风险 | 新测试与本报告隐私扫描 0 命中；未引入本机路径/用户名/电话 |
| Windows 兼容 | 路径统一 `as_posix()`；本机 Windows 11 实测通过 |
| dist 哈希 | 未变（因未重建，见 §6） |

---

## 6. 遗留问题

| 项 | 状态 |
|----|------|
| **D-1** | **已解决**：源码/测试/fixtures 全部入扫，产物排除，截断显式化，有 16 项独立测试与自扫描范围证据 [A] |
| **D-4** | **仍存在**：`tests/test_phase3_safety.py` 6 处本机绝对路径未改（本轮未在授权范围内，也未触碰） |
| **D-5** | **维持原审计降级结论**：残余理论风险，未改 `secrets_scanner.py` |
| **CI** | **仍缺失**：无 `.github/workflows/` |
| **dist 一致性** | **已知不一致**：`scanner.py` 改动后 wheel/sdist 未重建。本地全部 Python 环境均无 `setuptools`/`wheel`/`build` 工具链，无法干净重建；按红线不擅自安装到 C 盘。**建议在具备构建工具的干净环境按发布流程重签**，届时哈希会变化 |
| 自扫描 exit 1 | 预期行为：合成 key 被真实检出；**不**通过 baseline 隐藏（用户红线）。若未来希望自扫描回归为门禁通过，正确做法是 T4 夹具 + 明确区分"测试样本"范围，而非全局忽略 |

---

## 7. 下一阶段建议（基于本次实际结果，主动提出）

1. **T4 独立验证夹具（最高价值）**：本次已证明 16 项范围测试有效；建议扩展到 gitleaks 9 维集成（参数/子进程/JSON/错误/超时/空输出/非零退出/路径/等级映射），把 D-5 残余风险彻底定性。
2. **重建 dist 的构建环境**：这是发布前置的硬缺口。建议在 D 盘建立带 `setuptools`/`wheel`/`build` 的干净 venv，重签并记录新哈希基线（属发布流程，需与用户确认时机）。
3. **T3 CI**：范围修复稳定后，可建 Linux+Windows CI；注意全仓扫描会因合成 key exit 1，应采用包级扫描或明确记录该预期。
4. **T2（D-4）本机路径**：仍为公开红线，建议与 T4 一并处理，收益明确、风险低。

不建议此时扩大到 MCP/平台化/报告 schema 1.1——自检可信度（D-4、CI、dist 一致性）尚未闭环。
