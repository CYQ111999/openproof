# OpenProof 自检局限性与独立验证声明

适用版本：`0.1.0rc1`　审计日期：2026-12-13　状态：**研究结论，待审核**

> **核心原则：OpenProof 可以检查自己，但不能仅凭自己的检查结果证明自己正确。**
>
> 本文是 OpenProof 自检（dogfooding）的**局限性清单**，不是一次"通过"声明。
> 任何一个检查显示 PASS，只代表"该检查在其实际执行范围内没有产出发现"，
> 不代表"项目安全"，更不代表"检测器本身正确"。
> 详细研究证据见 `docs/research/SELF_AUDIT_AND_INDEPENDENT_VERIFICATION.md`。

---

## 0. 一句话结论

当前自检**适合发现回归**，**不适合作为安全证明**：本次实测中自检仅执行了 4 个门控检查中的 **1 个**
（`secrets`），`static` / `dependencies` / `tests` 全部 SKIPPED；且全仓 fallback 扫描存在
**300 文件截断 + 本机产物目录未排除**，导致源码目录 `openproof/` 完全未被扫描。
一个"总 PASS"或"总 CRITICAL"都不能被解读为完整审计结论。

---

## 1. 当前自检实际覆盖的功能

以 `openproof/scanner.py::run_scan()` 为唯一入口，一次 `scan` 实际执行 5 项检查：

| # | 检查 key | 实现 | 本报告所在检查 | 说明 |
|---|----------|------|----------------|------|
| 1 | `git_changes` | `git_analyzer.analyze()` | 上下文（不计入门控） | 仅当是 git 工作树且有变更时产出 diff 文件清单 |
| 2 | `secrets` | `secrets_scanner.scan()` + `baseline.apply_baseline()` | 门控 | gitleaks（若在 PATH）否则内置正则；只作用于扫描目标文件 |
| 3 | `static` | `static_analyzer.scan()` | 门控 | ruff / bandit / go vet / eslint，按语言与工具可用性 |
| 4 | `dependencies` | `dependency_scanner.scan()` | 门控 | npm audit / pip-audit / osv-scanner，按 manifest |
| 5 | `tests` | `test_runner.scan()` | 门控 | 仅运行白名单内的规范化测试命令 |

**本次实测执行状态**（默认 PATH，项目根，未改任何代码）：

```
Git Changes Analysis  SKIPPED  — Not a git repository; scanned all 300 source file(s)
Secret Detection      FAIL     — 9 findings (8 high/critical)
Static Analysis       SKIPPED  — no static analysis tool available
Dependency Audit      SKIPPED  — pip-audit not available
Automated Tests       SKIPPED  — pytest unavailable
Check Coverage:       1/4 (25.0%)
Final Risk Level:     CRITICAL
```

- 扫描范围：非 git 仓库时调用 `discover_source_files()` 遍历项目根，收集"语言可识别的源文件 +
  凭证类文件"，排除目录由 `EXCLUDE_DIRS` 定义，上限 `MAX_FALLBACK_FILES = 300`。
- 是 git 仓库时：范围为 `git status --porcelain -z` 的变更文件（可选叠加 `--base` 的 diff），
  上限 `MAX_FILES = 500`；排除 OpenProof 自身生成的 `openproof-report.{md,json}`。

---

## 2. 当前自检未覆盖的功能

以下能力**不在这套自检的检查范围内**，PASS 不代表它们被验证：

- **检测器本身的实现正确性**（正则是否漏报、gitleaks 集成的参数/解析/错误状态是否正确）。
- **CLI 契约与退出码语义**（0–5 的边界由单元测试覆盖，不由自扫描覆盖）。
- **报告写入可靠性**（原子写、回滚、fsync 由 `test_report_write.py` 覆盖；自扫描只在写失败时给 exit 5）。
- **Baseline 文件的可信度**：`baseline_file_sha256` 是**内容指纹，不是数字签名**；任何人可编辑并更新哈希。
- **打包产物**（wheel/sdist）是否与源码树一致；自扫描只读源码目录。
- **跨平台行为**（Windows / Linux / macOS 的路径、换行符、大小写）与**多 Python 版本**。
- **误报率 / 漏报率**：没有标注真值的语料集，无法计算检出率或精确率。
- **网络边界**：依赖审计工具是否真的访问了公告数据库，未做网络层证明。
- **UI/文档/宣传材料**的准确性：仅由人工与文档审计覆盖。

---

## 3. Baseline 认可的发现

- 当前 `.openproof-baseline.json`：`version=1`，**31 条**，全部 `rule=None`（对同一行的任意规则生效），
  路径分布：`tests/` 27、`fixtures/` 3、`docs/` 1。
- Baseline **只影响 `secrets` 检查**，静态/依赖/测试的发现永不豁免；冲突条目 fail-closed（整份不生效）。
- 被认可的发现**不删除**：移入 `check.metrics["acknowledged_findings"]`，保留原始严重度、位置、
  `line_sha256` 指纹与理由，并在 Markdown 报告中渲染；只有 effective findings 进入阻断门禁。
- **实测 Baseline 随扫描器切换而漂移**（关键局限）：同一批合成样本，
  内置正则 `raw 37 / acknowledged 31`；切到 gitleaks 变成 `raw 28 / acknowledged 22`，
  **9 条豁免失效**（gitleaks 的 `RuleID` 与行号/文件集合不同）。
  结论：baseline 的认可数量**依赖检测器实现**，不是项目固有属性。
- **实测 Baseline 随文档演化而失效**：修复扫描范围后仍有 6 条有效发现，
  来自审计文档中新引用的假 key（如 `docs/RELEASE-0.1.0rc1/FINAL-PACKAGE-VERIFICATION.md:75`，
  `PUBLIC-FILE-MANIFEST.md:118/140`），不在 31 条豁免内；其中 1 条 CRITICAL 会使默认门禁退出 1。

---

## 4. 外部工具不可用 / 未真实执行的情况

本次实测的 PATH 状态（`command -v`）：

| 工具 | PATH 状态 | 自检中的实际结果 |
|------|-----------|------------------|
| `gitleaks` | 缺失（仅存在于项目内 `.tools/gitleaks.exe`） | secrets 回退内置正则 |
| `ruff` / `bandit` | 缺失 | static SKIPPED |
| `pip-audit` | 缺失 | Python 依赖 SKIPPED |
| `pytest` | 缺失 | tests SKIPPED |
| `osv-scanner` | 缺失（仅 `.tools/osv-scanner.exe`） | 显式加入 PATH 后依赖检查变 ERROR |
| `npm` / `go` / `git` | 存在 | 仅在有对应 manifest/语言时触发 |

- **"OpenProof 调用了 gitleaks"≠"gitleaks 集成已被独立证明正确"。**
  集成涉及命令参数、`--report-path` 文件读取、JSON 解析、rc=0/1/其他 的区分、
  超时、空输出、内部错误正则、绝对路径归一化和严重度映射，每一环都需独立夹具验证
  （现有测试用 mock 覆盖了一部分，见第 6 节）。
- osv-scanner 实测：`osv-scanner scan source --format json --no-resolve --lockfile pyproject.toml`
  输出 `could not determine extractor suitable to this file`（rc=0，非 JSON）→
  OpenProof 正确判 ERROR 而非 PASS，但说明**该调用参数对本项目的 pyproject.toml 不可用**，
  依赖审计实际未完成。

---

## 5. 可能产生错误 PASS 的位置

| # | 位置 | 机制 | 实测/代码证据 | 风险 |
|---|------|------|---------------|------|
| **L1** | `scanner.py::discover_source_files()` | `EXCLUDE_DIRS` 不含 `final-verification/`、`audit-real-scan/`；`MAX_FALLBACK_FILES=300` 截断 | 实测 300 文件中 207 来自 `final-verification/`、12 来自 `audit-real-scan/`，`openproof/` 16 个源码文件 **0 个入扫** | **高**：非 git 场景下源码可整体漏扫；本机验证产物污染结果 |
| **L2** | `baseline._matches()` | 全行 SHA-256 + 检测器无关的 `rule=None` | gitleaks 下 9 条豁免失效；文档更新引入 6 条新发现 | 中：豁免数量随检测器/文档漂移 |
| **L3** | `secrets_scanner._gitleaks_scan()` | `if not started_findings and re.search(r"\bERR\b\|error=", detail)` 才判 ERROR | 若工具静默失败（无 ERR 字样、空 JSON 数组），状态为 PASS | 中：依赖工具错误输出格式 |
| **L4** | `dependency_scanner._osv_scan()` | `rc == 0` 且 JSON 可解析即 PASS | 本次 `pyproject.toml` 参数不被支持，靠"非 JSON"兜底为 ERROR；若工具返回合法空 JSON，会误报 clean | 中 |
| **L5** | `test_runner._parse_counts()` | 用正则从文本提取 passed/failed | 输出格式变化时可解析出错误计数；结论仍以 rc 为准，影响 summary 而非状态 | 低 |
| **L6** | `risk_engine.assess()` | `coverage_percent = executed/4` | 是**检查执行占比**，不是漏洞检测覆盖率；不得当作安全百分比宣传 | 语义误用风险 |
| **L7** | `scanner.run_scan()` | 先跑 secrets+baseline，再跑其他检查 | baseline 不掩盖 static/deps/tests 的发现（代码保证），但会改变 secrets 的 FAIL→PASS | 需人工确认认可理由 |

> L1 是本轮最重要的发现：它同时造成"假阳性污染"（本机假 key 被当成项目泄露）与
> "假阴性风险"（真实源码未被读取）。修复建议见研究报告第 8 节，本轮未修改代码。

---

## 6. 无法独立证明正确性的功能

- **gitleaks 严重度映射**：`GITLEAKS_CRITICAL_RULES` 是本地维护的硬编码集合；
  gitleaks 升级或新增规则后，映射是否仍与内置检测器一致，无自动验证。
- **内置正则的检测能力**：9 条 `PATTERNS` 无标注真值语料，漏报无法被发现。
- **脱敏完整性**：`redact_secret` 保留前 4 后 2 字符 + 长度；对极短或特殊格式密钥是否足够，
  无独立红队验证。
- **报告原子写的崩溃窗口**：`report_io.py` 自述两次 `os.replace` 之间的断电/回滚失败窗口无法消除。
- **Baseline 防篡改**：仅有 SHA-256 内容指纹，无签名；可编辑文件并同步更新哈希。
- **隐私红线**：`tests/test_phase3_safety.py` 硬编码本机路径（见第 8 节），
  使"零本机信息泄漏"这一宣称在源码层面就不成立。

---

## 7. 当前平台限制

- 实测平台：Windows 11 + CPython 3.13；项目无 `.git`（纯本地开发状态）。
- 未验证：Linux / macOS、Python 3.10/3.11/3.12、ARM、容器/CI 环境。
- 路径处理：`normalize_path()` 在 POSIX 保留反斜杠为合法字符，在 Windows 折叠为 `/`；
  跨平台 baseline 条目是否完全等价未做矩阵测试。
- 文件名含中文（如 `fixtures/sample-project/src/工具 函数.py`）的 baseline 匹配已在 Windows 验证，
  POSIX 未验证。
- `MAX_FILE_BYTES = 2 MiB`：超限文件被静默跳过，不进入任何"已扫描"计数。

---

## 8. 需要人工复核的部分

1. **Baseline 每一条认可的理由**：31 条均由人写入，需确认确为合成样本而非真实密钥。
2. **审计文档中的假 key 引用**：本次发现的 6 条新发现均为文档内示例值，
   需人工决定是否新增 baseline 条目、改写示例或接受门禁阻断。
3. **L1 扫描范围的修复方案**：是否将 `final-verification/`、`audit-real-scan/` 永久排除，
   以及 fallback 是否应读取 `.gitignore`（涉及设计权衡，本轮不改）。
4. **本机路径泄漏**：`tests/test_phase3_safety.py` 第 156/162/178/186/192/203 行含
   本机绝对路径（开发机的 `<用户目录>/工作文档/openproof/...`）及其断言；
   公开前必须改为基于 `Path(__file__)` / env 的可移植写法（本轮未改，按限制记录）。
5. **检测器切换的一致性**：同一项目在"有 gitleaks / 无 gitleaks"两种环境下结论不一致，
   需人工确认这是否可接受（建议：CI 固定工具链）。
6. **外部工具版本**：gitleaks / osv-scanner 为项目内 `.tools/` 二进制，未纳入包，
   版本与来源需在独立验证记录中固定。

---

## 9. 自检与独立验证的边界（A/B/C/D）

| 类别 | 由谁执行 | 能证明什么 | 不能证明什么 |
|------|----------|------------|--------------|
| **A. OpenProof 自身检查** | `openproof scan` | 在给定扫描范围内是否发现已知模式的问题 | 检测器本身正确、覆盖完整、无漏报 |
| **B. 独立第三方工具** | gitleaks / ruff / bandit / pip-audit / pytest（直接运行，不经 OpenProof） | 交叉比对同一批夹具的结论 | OpenProof 的集成层正确（需专门的 mock/夹具测试） |
| **C. 单元/集成测试** | `unittest` / `pytest` | 参数、子进程、JSON 解析、错误状态、退出码等逻辑符合预期 | 真实世界检出率；测试未覆盖的路径 |
| **D. 人工审查** | 人 | baseline 理由、假 key 性质、文档与宣传真实性、本清单第 8 节事项 | 可规模化、可重复 |

**特别声明**：OpenProof 调用 Gitleaks，只证明"在本次运行参数下 Gitleaks 产出了可解析结果"；
**不证明** OpenProof 对 Gitleaks 的集成逻辑（参数构造、rc 语义、路径归一化、严重度映射、
错误检测）是正确的。后者必须由 C 类测试独立覆盖。

---

## 10. 本清单的使用方式

- 每次自检报告都应链接本文件，并明确**哪些检查实际执行、哪些 SKIPPED/ERROR**。
- 禁止用 `coverage_percent` 或任何单一总数作为"安全覆盖率"宣传；它是**检查执行占比**。
- 新增/修改检查器、baseline 或外部工具集成时，必须回到本清单更新对应条目。
