# Final baseline & Git Diff专项审计报告

本轮是公开发布前的最后一轮**专项验证**，不做大规模功能开发。范围仅限本地：
未创建公开仓库、未 Push、未打 Tag、未创建 Release、未上传 PyPI、未发布宣传内容、
未产生付费行为。全部 Git 操作发生在系统临时目录中的独立测试仓库，
未修改 OpenProof 主工作树的用户文件（主项目本身不是 Git 仓库）。

## 0. 环境与版本

| 项目 | 值 |
|---|---|
| 扫描对象 | `<project-root>`（本地源码 + 最终 wheel/sdist） |
| OpenProof 版本 | `0.1.0rc1`（`openproof/__init__.py`，wheel/sdist METADATA 一致） |
| Python | 3.13.14（Windows） |
| Git | `git version 2.55.0.windows.3` |
| gitleaks | 本机 `.tools/gitleaks.exe`；`version` 输出为 `version is set by build process`，**无法确认精确版本** |
| osv-scanner | 2.1.0（本机 `.tools`，联网受限时依赖审计报 ERROR） |
| 检测器 | 内置正则检测器；gitleaks（PATH 加入 `.tools` 时） |
| 测试仓库 | `tempfile.TemporaryDirectory()` 内的独立 git 仓库，每例独立创建/销毁 |
| 证据目录 | `audit-real-scan/final/`，`<local-temp>\op-gitdiff-e2e\repo` |

## 1. baseline 安全性测试结果（15/15 逐项）

对应新增测试文件 `tests/test_baseline_security.py`（18 项），全部通过。

| # | 要求 | 结果 | 证据 / 行为 |
|---|---|---|---|
| 1 | baseline 文件不存在时正常扫描 | PASS | `test_01_missing_baseline_is_noop`：`baseline_status=not-present`，raw=effective=1，发现真实密钥时 FAIL |
| 2 | 文件为空时行为明确 | PASS | `test_02_empty_file_is_explicit_and_blocks`：文件存在但 JSON 解析失败 → `invalid` + `baseline_warning`，不抑制任何发现 |
| 3 | JSON 损坏时明确报错 | PASS | `test_03_corrupt_json_reports_warning_and_blocks`：`could not be read` 警告 + `baseline_file_sha256` 仍记录 |
| 4 | 字段缺失 / 类型错误 | PASS | `test_04_missing_and_wrong_type_fields`：8 种情况子测试，全部 `invalid`、0 条生效、真实发现保留 |
| 5 | 重复记录确定性 | PASS | `test_05_duplicate_entries_first_wins`：第一条有效记录胜出并保留其 reason，警告 `duplicate`，只加载 1 条 |
| 6 | 绝对路径拒绝 | PASS | `test_06_absolute_paths_rejected`：`/etc/...`、`C:/...`、`C:\...`、UNC `\\server\share\...` 均 0 条生效 |
| 7 | `../` 路径穿越拒绝 | PASS | `test_07_traversal_paths_rejected`：7 种形式（含 `a/./b`、`a//b`、结尾 `/`）均拒绝 |
| 8 | 分隔符混用不可绕过 | PASS（见 BLOCKED-3） | `test_08_mixed_separator_traversal_never_suppresses`：校验阶段把 `\` 与 `/` 都当分隔符，混合穿越被拒；POSIX 上 `\` 保留为**字面文件名字符**，避免 `a\b.py` 误认可 `a/b.py` 的发现 |
| 9 | 文件重命名后失效 | PASS | `test_09_rename_invalidates_entry` + Git Diff `test_13`：`old.py` → `new.py` 后重新报 CRITICAL |
| 10 | 源码行改一字符后失效 | PASS | `test_10_one_character_edit_invalidates_entry` + Git Diff `test_12`：整行 SHA-256 变化即失效 |
| 11 | 同一行多个不同规则 | PASS | `test_11_two_rules_on_one_line`：同一行 AWS + GitHub 两个发现，仅 `rule=aws_access_key` 的 AWS 被认可，GitHub 仍 CRITICAL |
| 12 | 规则 ID 不匹配不误认可 | PASS | `test_12_rule_mismatch_and_alias`：3 种错误规则均不认可；修复了下划线别名缺口（`aws_secret_access_key`、`github_pat`、`private_key` 等现已映射） |
| 13 | 修改 / 伪造可发现 | PASS（有限保证） | `test_13_baseline_edit_changes_digest_and_outcome`：文件字节 SHA-256 写入报告（`baseline_file_sha256`）；重复/篡改条目产生警告；`--no-baseline` 可完全关闭认可 |
| 14 | 无法读取不返回安全通过 | PASS | `test_14_unreadable_baseline_never_passes`：仅对 baseline 文件注入 OSError，结果为 FAIL + `invalid` + `baseline_read_error=OSError` |
| 15 | 报告完整记录认可项 | PASS | `test_15_json_and_markdown_report_all_acknowledged_details`：JSON 含 severity/category/file/line/evidence/line_sha256/reason；Markdown 含认可表格与 raw/ack/effective 三数 |

### 1.1 本轮发现并修复的真实问题

1. **`render_acknowledged()` 从未被调用**：上一轮实现了 Markdown 渲染函数，但
   `report_generator.py` 没有调用它，导致 Markdown 报告完全不显示被认可发现。
   现已接入 Secret Detection 章节。
2. **统计口径不清**：旧报告只有 `metrics.findings`（检测器原始数）与新
   `findings_after_baseline`，用户可能把 31 个原始发现误当作 31 个阻断项。
   现新增 `baseline_raw_findings`、`baseline_entries_loaded`、
   `baseline_file_sha256`、`baseline_status`，终端 / JSON / Markdown 统一输出
   **raw / acknowledged / effective**，并明确"只有 effective 会阻断"。
3. **规则别名缺口**：下划线形式的规则名（如 `aws_secret_access_key`）未映射到
   规范族，会错误地不认可本应认可的测试样本；已补齐别名。
4. **路径别名风险**：原来在 POSIX 上也将 `\` 折叠为 `/`，可能把字面文件名
   `a\b.py` 与 `a/b.py` 混为一谈；改为"双分隔符校验、单平台分隔符匹配"。
5. **无关闭开关 / 无指纹**：新增 `--no-baseline`（高保证扫描不信任任何本地配置）
   与 baseline 文件 SHA-256 记录，使伪造/漂移可核对。

## 2. Git Diff 真实端到端测试（16/16 通过）

对应新增 `tests/test_gitdiff_e2e.py`（16 项），每例在系统临时目录创建独立 Git 仓库，
提交干净初始版本后再修改；**未使用主项目自扫描代替 Git Diff 验证**。

| # | 场景 | 结果 |
|---|---|---|
| 1 | 初始化仓库 + 提交 + 修改普通 Python 文件 | PASS：`app.py` 识别为 `modified`，+1 行 |
| 2 | 新增含模拟 AWS 密钥的文件 | PASS：`leak.py` 为 `added`，1×CRITICAL，退出 1 |
| 3 | 未修改的历史文件不误判 | PASS：已提交且未改的 `legacy.py` 不出现在 diff，不产生新风险 |
| 4 | 删除 / 重命名文件 | PASS：`app.py`=`deleted`，`legacy.py`→`renamed.py`=`renamed` |
| 5 | 无 Git Diff（干净树） | PASS：回退扫描项目源文件，摘要明确写 fallback，并标为 `project-source` |
| 6 | 非 Git 目录 | PASS：`git_changes=SKIPPED` 且 detail 有原因，不冒充 PASS |
| 7 | 无效 Git 仓库（`.git` 为文本文件） | PASS：`Not a git work tree`，SKIPPED |
| 8 | Git status 命令失败 | PASS（模拟注入）：`git status failed` 写入 note，不静默显示干净树 |
| 9 | `--base` 差异、无效 base、`-` 开头 base | PASS：有效 base 生效；无效 base 记 note；`--output=...` 被拒绝 |
| 10 | 报告 / 风险 / 退出码 | PASS：JSON schema `1.0`、tool_version `0.1.0rc1`、risk=CRITICAL、gate=BLOCK(1) |

真实 CLI 证据（完整输出见 `audit-real-scan/final/gitdiff_e2e_transcript.txt`）：

```text
===== 1) git diff scan, real AWS key, reports ... rc=1 =====
[1/5] Git Changes Analysis     PASS  — 2 changed file(s) analyzed
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 2 scanned file(s)
Baseline:           not-present (raw 1, acknowledged 0, effective 1)
Final Risk Level: CRITICAL
Gate:               BLOCK (exit 1)

===== 3) baseline + git diff, acknowledged ... rc=0 =====
Baseline:           active (raw 1, acknowledged 1, effective 0)
Gate:               ALLOW (exit 0)

===== 4) baseline + changed line reopens finding ... rc=1 =====
```

报告落盘：`op-gitdiff-e2e/repo/audit-real-scan/final/gitdiff-reports/`
与 `.../gitdiff-baseline-reports/`（两份均含 JSON + Markdown）。

## 3. baseline + Git Diff 组合验证（6/6 通过）

`tests/test_gitdiff_e2e.py` 的 `TestBaselineWithGitDiff`（6 项）全部通过：

| 要求 | 结果 |
|---|---|
| baseline 不自动认可 Git Diff 新引入的真实密钥 | PASS：仅当条目路径 + 整行哈希 + 可选规则全部匹配时才认可；`test_14` 中第二个新密钥仍 CRITICAL |
| 文件内容变化后旧 baseline 失效 | PASS：`test_12`，改一个字符即 `raw=1, effective=1`，BLOCK(1) |
| 文件移动 / 重命名不错配 | PASS：`test_13`，`moved.py` 重新报 CRITICAL |
| Diff 范围外文件不影响结果 | PASS：`test_16`，已提交的 `legacy.py` 不在 diff 中，也不被认可记录覆盖 |
| 历史认可与新发现可区分 | PASS：`acknowledged_findings`（历史/已配置）与 `findings`（有效）分离，三数并列显示 |
| `--no-baseline` 在 Git 仓库中生效 | PASS：`test_15`，`baseline_status=disabled`，原密钥重新阻断 |

**检测器交叉验证**（独立 Git 仓库，真实 CLI）：

- gitleaks + 匹配 baseline：`gitleaks, raw 1, ack 1, effective 0`，规则
  `aws-access-token` 正确映射到 `aws_access_key`，退出 0（证据 `gl_diff_base.json`）。
- gitleaks + 改动一行：`gitleaks, raw 1, effective 1`，`aws-access-token` CRITICAL，退出 1
  （`gl_diff_new2.json`）。证明换检测器也不会绕过 baseline 的精确性。
- gitleaks + 主项目自扫描：`raw 22, ack 22, effective 0`；整卷退出 4 是
  `dependencies` 因网络受限 ERROR，**不是被抑制的发现**（`selfscan_gl_clean.err`）。

## 3.1 本轮新增的自扫描发现（已修复）

变更后首次自扫描出现 37 个原始发现、6 个有效发现、退出 1。定位结果：6 个全部来自
`docs/FINAL-SELF-SCAN-AUDIT.md` §5 表格中**未脱敏的字面示例**
（AWS/GitHub/私钥块/DB URI），不是检测器误报，也不是真实凭据。
处理方式：**把这些文档示例改成掩码形式**（`AKIA…QTUV`、`ghp_…6789`、
`-----BEGIN … PRIVATE KEY-----`、`postgres://admin:***@host/db`），并在该表加注说明，
**没有扩大 baseline、没有降低严重度、没有改风险规则**。
修复后自扫描：`raw 31 / acknowledged 31 / effective 0`，退出 0
（`audit-real-scan/final/selfscan_clean.json`）。

## 3.2 统计口径一致性

| 口径 | 字段 | 含义 |
|---|---|---|
| raw | `metrics.baseline_raw_findings` | 检测器在抑制前的发现数 |
| acknowledged | `len(metrics.acknowledged_findings)` | 被精确认可并保留原严重度/理由的发现数 |
| effective | `metrics.findings_after_baseline` == `len(checks.secrets.findings)` | 实际进入门禁的发现数 |

三者同时出现在终端 `Baseline:` 行、JSON metrics 与 Markdown "Findings:" 行。
自扫描实测：31 / 31 / 0，不会再让用户"看到 31 个却发现只阻断 0 个"而不知原因。

## 4. 新增测试数量与原有测试保留

| 项目 | 数量 |
|---|---|
| 上轮基线测试数 | 225 |
| 新增 `tests/test_baseline_security.py` | 18 |
| 新增 `tests/test_gitdiff_e2e.py` | 16 |
| 本轮新增合计 | **34** |
| 当前总数 | **259** |

未删除、未放宽任何原有测试。`tests/test_baseline.py`、`test_exit_codes.py`、
`test_git_analyzer.py`、`test_release_readiness.py` 等原有断言均保持不变；
新增功能通过新增测试与可选参数（默认行为保持兼容）引入。

完整回归结果：

```text
$ python -m unittest discover -s tests
Ran 259 tests in 52.932s
OK (skipped=3)

$ python -m pytest tests/ -q
256 passed, 3 skipped, 76 subtests passed in 50.58s
```

日志：`audit-real-scan/final/unittest_259.log`、`pytest_259.log`。

## 5. CLI / 报告 / 文档一致性

- 终端：新增 `Baseline: <status> (raw N, acknowledged N, effective N)` 与
  `Baseline warning:` 行；`--no-baseline` 已出现在 `openproof scan --help`。
- JSON：新增 `baseline_raw_findings`、`baseline_file_sha256`、
  `baseline_status`（`not-present`/`active`/`invalid`/`disabled`）、
  `baseline_entries_loaded`、`baseline_warning`、`baseline_read_error`、
  `baseline_disabled`、`findings_after_baseline`，schema 版本仍为 `1.0`。
- Markdown：Secret Detection 章节新增三数统计行、状态/指纹行，以及完整的
  认可发现表格（严重度、规则、文件、行号、理由）。实测包含
  `raw 1, acknowledged 1, effective 0` 与 `documented synthetic fixture`。
- 文档：`README.md` §8.5 与命令示例、`docs/user-guide/en/15-baseline.md`、
  `CHANGELOG.md`、`ROADMAP.md`、`docs/PUBLIC-RELEASE-READINESS.md` 均已同步；
  3 份文档的 0 个失效相对链接，CLI 帮助中 `--no-baseline` 可见。

## 6. 发布包复核

重新构建（setuptools `build_meta`，离线）：

| 产物 | 大小 | sha256 |
|---|---|---|
| `dist/openproof-0.1.0rc1-py3-none-any.whl` | 76,800 B | `0fda60b9b80288d352a2e616495a1283ee20dc256100afd21ff89954f1d147b9` |
| `dist/openproof-0.1.0rc1.tar.gz` | 138,408 B | `1ffd6836878d07d44a528d8e17b4c7a229aa6b7f6e834cd633935d9be8b60f56` |

- wheel 22 文件：含 `openproof/baseline.py`、LICENSE；**不含** `.openproof-baseline.json`。
- sdist 56 文件：16 个用户指南页（含新增 `15-baseline.md`）、LICENSE、README、
  CONTRIBUTING、SECURITY；**不含** FINAL 审计文档、launch 材料、tests/fixtures、
  缓存/虚拟环境、baseline JSON。
- 版本统一：`0.1.0rc1`（源码 / 两个包 / CLI `--version`）；`License-Expression: Apache-2.0`；
  运行时零依赖（仅 dev extras 有 `pytest/ruff/build`）。
- 本地绝对路径 0 命中；完整凭据形状 0 命中。
- 干净 venv 分别安装 wheel 与 sdist：`--version` 均为 `0.1.0rc1`；
  在独立 Git 仓库实跑：wheel + 匹配 baseline → `active (raw 1, acknowledged 1, effective 0)`、
  `ALLOW (exit 0)`；sdist + `--no-baseline` → `disabled (raw 1, acknowledged 0, effective 1)`、
  `BLOCK (exit 1)`。两个安装环境都没有内置 baseline 文件。

## 7. BLOCKED 项目

1. **Linux / macOS 实机验证**：本机仅 Windows 11。`normalize_path` 的 POSIX 分支
   （字面 `\` 不作为分隔符）已通过代码审查与逻辑测试设计，但**未在非 Windows 解释器上实际执行**。
2. **Git 二进制真实崩溃**：`git status` 失败通过注入模拟验证；真实 git 进程异常退出未在本轮复现。
3. **gitleaks 精确版本**：`gitleaks version` 输出 `version is set by build process`，
   无法给出可核对的具体版本号。
4. **GitHub Actions 线上运行**：仍未在 GitHub 上执行（沿用上轮 BLOCKED 项）。
5. **eslint / 其他外部工具**：本轮未新增实测。

## 8. 剩余风险

- baseline 是**项目内受信任配置**：能提交代码的人也能改 baseline。本轮提供的
  `baseline_file_sha256` 只在报告中暴露漂移，工具本身不知道"批准值"；
  仍需代码审查流程配合，或在高保证场景使用 `--no-baseline`。
- Git Diff 只扫描变更文件；仓库中**早已提交的密钥**不在 diff 范围。干净树会
  回退到项目源文件扫描并在摘要中明说，但用户需理解两种范围的区别。
- 自扫描覆盖率仍受外部工具可用性影响：gitleaks 开启时依赖审计因网络受限 ERROR →
  退出 4；这是诚实结果，不应被当作通过。
- 两文件报告仍非跨文件原子提交（沿用已记录的限制）。
- 构建非字节可复现；`--fail-on-incomplete` 与 CI workflow 未线上验证。

## 9. 结论

**A — 可以进入公开发布流程。**

理由：本轮要求的 15 项 baseline 安全性、16 项 Git Diff 端到端、6 项组合验证均
有真实运行证据；发现的两个真实缺陷（Markdown 不显示认可项、统计口径不清）
以及路径别名/规则别名问题均已修复并补测试；原有 225 项测试完整保留，总数 259；
wheel/sdist 重建、干净环境安装实跑、文档与 CLI 输出一致；宣传材料未出现
"保证安全/检测所有漏洞/完全替代人工审计/全平台/全语言"等断言。

进入公开发布流程**之前仍需用户明确授权**：创建仓库、Push、打 Tag、创建 Release、
上传 PyPI、发布社区宣传。上述动作本轮一律未执行。
