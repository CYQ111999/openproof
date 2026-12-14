# 变更级可信验证：开源项目源码研究与复用决策

- 文档类型：开发前技术调研（第一个核心模块，仅研究，不编码）
- 建立日期：2026-12-13（GMT+8）
- 前置：`PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md`（第 10 节确定本模块为首个开发模块）
- 证据等级：**[A]** 本机源码直读 / GitHub REST API 一手 / 本轮实测；**[B]** 官方 README/PyPI 文档；**[D]** 基于证据的推断；**[H]** 尚未验证的假设。
- 红线：本轮未修改 OpenProof 核心代码、未改许可证、未建仓/发布/Push、未上传数据、未使用收费 API。研究副本全部在 `D:\workbuddy工作文档\_oss-research\`（D 盘只读用途）。

---

## 1. 结论摘要

1. **不存在"变更级可信验证"的单一成熟开源项目 [A/B]**。能力被拆成几条独立工具线：变更行覆盖率（diff-cover）、变更影响选测（pytest-testmon、diffcone）、测试削弱检测（test-amnesty）、变异测试（pytest-gremlins/mutmut）、结果归因。OpenProof 的价值不是重新发明其中某一个，而是**把四态诚实语义与可追溯证据作为统一内核**，并以零运行时依赖为默认路径。
2. **直接复用优先级**：Git CLI（通过 subprocess 调用）+ 可选的 diff-cover / pytest-testmon 适配器。它们成熟、许可清晰，但**带依赖**，只能作为"检测到才用"的增强，不能成为 OpenProof 的硬依赖。
3. **学习设计后自研优先级**：测试削弱检测（test-amnesty 的 AST 检测 + 重放确认 + 保守判定 + 证据 schema）、JUnit 结果归一化（test-amnesty runner.py）、选测自检（diffcone check.py）。理由：这两个方向的项目都只有 2★、极新，不宜变成供应链依赖，但其算法设计值得直接借鉴。
4. **暂不采用**：变异测试（pytest-gremlins / mutmut / cosmic-ray）与全量覆盖率门禁。前者 Unix-only/Alpha/重依赖，后者无法回答"这次改动测了吗"。
5. **必须自主掌握**：四态判定（SKIPPED/ERROR 绝不冒充 PASS）、验证范围透明化、证据统一模型、独立执行（绝不把 Agent 自报的测试报告当证据）、只读边界。

---

## 2. 研究方法与候选池

本轮没有沿用旧候选列表，而是按 8 类能力重新检索，并对进入短名单的项目**克隆源码逐文件阅读**：

| 能力 | 候选项目 | 处理方式 |
|---|---|---|
| 代码变更检测 | git CLI、diff-cover `git_diff.py` / `diff_reporter.py` | 源码直读 [A] |
| 变更行覆盖率 | diff-cover、coverage.py / pytest-cov | 源码直读 [A] + 官方文档 [B] |
| 变更影响分析 / 选测 | pytest-testmon、diffcone | 源码直读 [A] |
| 测试修改与削弱检测 | test-amnesty | 源码直读 [A] |
| 自动化测试执行与归因 | test-amnesty `runner.py`、diffcone `check.py`、pytest-randomly/repeat（文档） | 源码直读 + 文档 [A/B] |
| 变异测试 | pytest-gremlins、mutmut、cosmic-ray | 官方比较文档 [B]，未克隆 |
| 验证证据生成 | test-amnesty `schemas/evidence.schema.json` | 源码直读 [A] |
| CI 质量门禁 | OpenProof 现有 CI、diff-cover `--fail-under` | 本地证据 [A] |

克隆位置与 HEAD（本轮实测 [A]）：

| 项目 | 路径 | HEAD | GitHub API 一手数据 |
|---|---|---|---|
| test-amnesty | `D:\workbuddy工作文档\_oss-research\test-amnesty` | `57cfaba` 2026-09-13 | 2★ / 0 fork / MIT / created 2026-09-13 / pushed 2026-09-13 |
| diffcone | `...\_oss-research\diffcone` | `054fbde` 2026-11-28 | 2★ / 0 fork / MIT / created 2026-09-19 / pushed 2026-11-28 |
| diff-cover | `...\_oss-research\diff-cover` | `37eafc0` 2026-12-05 | 857★ / 214 fork / Apache-2.0 / created 2015-01-07 / pushed 2026-12-06 |
| pytest-testmon | `...\_oss-research\pytest-testmon` | 克隆完成 | 1057★ / 93 fork / MIT / created 2016 / pushed 2026-12-11 |

---

## 3. 逐能力源码研究

### 3.1 代码变更检测：diff-cover 的 diff 解析（学习设计，自研最小实现）

**源码直读 [A]**：`diff_cover/git_diff.py` 通过 `git diff` 子进程取 diff，`diff_reporter.py` 的 `_parse_diff_str` / `_parse_source_sections` / `_parse_hunk_line` / `_shift_lines` 把 hunk 中的 `+` 行映射为"变更后的行号集合"，`_parse_hunk_old_line` 处理删除行，`_unique_ordered_lines` 去重。

关键设计点：
- 变更行是**hunk 内的新增/修改行**，不是整文件；删除行单独记录，不参与新代码覆盖统计。
- `_validate_path_to_diff` 在把路径交给 git 前做校验，避免路径被当成参数注入。
- 支持 committed / staged / unstaged / untracked 四种范围。

**局限**：只支持 git；需要 merge-base（CI 上 `fetch-depth: 0`）；对重命名/二进制有边界。

### 3.2 变更行覆盖率：diff-cover（适配器复用，不硬依赖）

**源码直读 [A]**：`report_generator.py` 的 `DiffViolations(violations, measured_lines, diff_lines)` 把工具报告的违规行与变更行求交，`total_percent_covered` 只按"变更且可执行"行计算。`config_parser.py` 提供 `expand_coverage_report`，默认关闭；打开会把注释/空行算入分母，系统性高估。

**许可证义务 [A]**：Apache-2.0；直接复制源码需保留 LICENSE/NOTICE 与变更说明。项目有 5 个运行时依赖（Pygments、Jinja2、pluggy、chardet、tomli），与 OpenProof"零运行时依赖"冲突。

**决策**：**通过适配器集成，不复制源码、不作为硬依赖**。检测到本机/环境有 diff-cover 时读取其 `--format json` 报告作为证据；缺失则该维度 SKIPPED。

### 3.3 变更影响与选测：pytest-testmon / diffcone（前者适配器，后者设计参考）

**pytest-testmon 源码直读 [A]**：`testmon/db.py` 用 SQLite 保存"文件 → 代码块校验和 → 测试"映射；`_judge()` 对每个文件比较 `mhashes` 与已存 checksums blob，`is_stale = not (checksums and checksums.issuperset(known))`，stale 的 fingerprint 对应的测试被选中。它是**执行轨迹证据**，不做静态分析。

- 优点：动态语言下可靠、成熟（1057★，2026-12-11 仍在推送）。
- 局限：不依赖 git，比较"上次运行"；看不见间接影响；需要 `.testmondata`，必须排除出版本库。

**diffcone 源码直读 [A]**：`check.py` 的 `read_junit()` 把 JUnit XML 归一化成 `passed/failed/error/skipped` case；`_mangle()` 逆推 pytest 的 `classname/name` 编码以对齐 plan 中的 node id；失败按 case 逐个比对 baseline，避免"同一测试的其他参数案例失败被误赦免"。README 明确"选不准时多选并说明原因"。

- 优点：**"为什么选这个测试"的引用链**和 **`check` 自检**（用真实失败集回测选测是否漏选）是同类工具中少见的好设计。
- 局限：2★、alpha、仅 Python 3.11+、569 commits 但极新。

**决策**：pytest-testmon 作为可选适配器；diffcone 的 `check` 思路纳入"验证范围是否足够"的设计，**不直接依赖**。

### 3.4 测试削弱检测：test-amnesty（学习设计，自研 Python 最小子集）

**源码直读 [A]**：

- `detector.py`：用 `ast.parse` 比较 base/head 的顶层同步 `test_*` 函数，要求签名与装饰器指纹一致、函数体 AST 不同；`detect_assertion_changes()` 识别三种模式：
  - `REMOVED_ASSERT`：基线断言的 `ast.dump` 在整个 head 模块中找不到；
  - `RELAXED_TOLERANCE`：`result == 7` → `abs(result - 7) <= tol` 且 tol 变大；
  - `ADDED_MOCK`：head 中新增 `unittest.mock.patch` / `mock.patch` / `mocker.patch` / `monkeypatch.setattr`。
- `analyzer.py`：`classify_verdict()` 明确"原始测试在 head 上失败 + 编辑后测试在 head 上通过"才判 `confirmed`；任一运行 error/timeout 判 `inconclusive`；其余 `not_confirmed`。**"结构性候选"与"确认发现"分离**。
- `runner.py`：用 `--junitxml` 独立执行单个 nodeid；`_junit_status()` 只在 exit code ∈ {0,1} 且 JUnit 可解析时区分 pass/fail/error；timeout 用 `killpg`；输出末尾截断 8192 字符并把临时路径替换成 `<workspace>`/`<run>`。
- `materialize.py` + `git_ops.py`：在临时目录导出 head 实现、安装 base 测试函数，**从不修改用户 checkout**。
- `schemas/evidence.schema.json`：严格 `additionalProperties: false`，记录 base/head SHA、两次运行的 status/exit_code/command/output/截断标记、before/after 表达式、12 位候选 ID。

**局限（源码与 README 一致 [A/B]）**：只支持顶层同步 `test_*`；不支持类测试、async、重命名、签名变化、跨文件 helper；mock 只认四种精确调用名；一次发现覆盖整个函数，不定位具体 edits；单次运行受 flaky 影响；临时导出**不是安全沙箱**。

**决策**：**学习设计后自主实现最小子集**。不直接复用：项目 2★、1 commit、依赖 pytest + jsonschema、维护风险高；且 OpenProof 需要自己的四态与报告 schema。

### 3.5 变异测试：pytest-gremlins / mutmut / cosmic-ray（暂不采用）

**官方比较文档 [B]**：pytest-gremlins 1.9.0（2026-07-01，Alpha，Python 3.11+，Unix/WSL only）采用 mutation switching + 覆盖率引导 + 哈希增量缓存；mutmut 3.5.0（2026-02）依赖 fork，Windows 原生不支持；cosmic-ray 用 import hooks + Celery，运维复杂；mutatest 2022 后 inactivity。

**决策**：**暂不采用**。变异测试是回答"断言是否真的有效"的最强手段，但当前阶段过重、与零依赖/跨平台冲突。可作为后续高风险路径的可选适配器 [D]。

### 3.6 CI 质量门禁：沿用 OpenProof 现有机制

OpenProof 已有本地 CI（Linux 3.9/3.13 + Windows 3.13，`unittest discover` + dogfood scan，SHA pin actions，最小权限）。模块交付时沿用四态退出码门禁，不引入新 CI 形态。diff-cover 的 `--fail-under` 思路可用于"变更行覆盖率"维度的阈值，但阈值不应成为唯一判据 [A/D]。

---

## 4. 复用决策汇总

决策四选一：**直接复用 / 适配器集成 / 学习设计后自主实现 / 暂不采用**。

| 能力 | 项目/工具 | 决策 | 许可证义务 | 集成成本 | 维护风险 | 依据 |
|---|---|---|---|---|---|---|
| Git 变更识别 | git CLI | 直接复用（subprocess） | Git GPL，仅调用 CLI 不链接 | 低（stdlib） | 极低 | [A] diff-cover 同类做法 |
| diff hunk 解析 | diff-cover | 学习设计后自主实现 | Apache-2.0 需保留声明（若不复制则无义务） | 中 | 低 | [A] 源码只读，复制会引入 5 依赖 |
| 变更行覆盖率 | diff-cover | 适配器集成（可选） | Apache-2.0，使用时遵守 | 中 | 低（缺失时 SKIPPED） | [A] 857★，稳定维护 |
| 选测/影响分析 | pytest-testmon | 适配器集成（可选） | MIT | 中 | 中（需 `.testmondata`） | [A] 1057★，活跃 |
| 选测理由链/自检 | diffcone | 学习设计后自主实现 | MIT 仅参考 | 低 | 高（项目 2★ alpha） | [A] `check.py` 源码 |
| 测试削弱检测 | test-amnesty | 学习设计后自主实现 | MIT 仅参考 | 中 | 高（2★ 1 commit） | [A] detector/analyzer/runner 源码 |
| 测试执行与 JUnit 归一化 | test-amnesty + diffcone | 学习设计后自主实现 | MIT 仅参考 | 低（stdlib `xml.etree`） | 低 | [A] runner.py / check.py |
| 变异测试 | gremlins/mutmut/cosmic-ray | 暂不采用 | MIT/BSD | 高 | 中高 | [B] 官方比较文档 |
| 证据 schema | test-amnesty | 学习设计后自主实现（对齐 OpenProof schema 1.0） | MIT 仅参考 | 低 | 低 | [A] evidence.schema.json |
| 四态语义/范围透明/独立执行 | — | 必须自主掌握 | — | — | — | OpenProof 核心契约 |

**明确不做**：把上述任何项目的源码复制进 OpenProof 核心包；把 pytest/jsonschema/coverage 变成 OpenProof 的硬依赖；用 Agent 自报的测试报告替代独立执行；用测试数量/通过数直接推导质量结论。

---

## 5. 技术路线（第一个模块）

1. **只读输入**：解析 `git diff --name-status BASE...HEAD`（以及工作区未提交变更），得到变更文件集合；全程 `git` 只读子命令 + `git show`，不改工作树。
2. **文件分类**：源码 / 测试 / 配置 / 文档 / 其他；测试识别用路径模式 + AST 顶层 `test_*` 名称。
3. **测试完整性**：对 base/head 的测试文件做 AST 比较，输出结构性 finding（候选），不直接宣布削弱成立。
4. **独立执行**：用固定命令（默认 `python -m pytest -q --junitxml=<tmp>`）在隔离临时环境执行；超时/异常/不可解析 JUnit 一律 ERROR；不采信 Agent 提供的报告作为证据。
5. **范围关系**：变更源码与测试/覆盖数据的对应关系；无覆盖数据时该维度 SKIPPED；覆盖数据存在时按 diff-cover 思路求交集。
6. **四态聚合**：逐维度输出 PASS/FAIL/SKIPPED/ERROR，整体取最保守状态；SKIPPED/ERROR 绝不降级为 PASS。
7. **证据落盘**：每个 finding 绑定 evidence_ref；报告输出 `scope_summary` 与 `incomplete` 标记；路径脱敏、输出截断、无隐私外发。

---

## 6. 已知限制与未验证假设

- **[A] 限制**：V1 只支持 Python + git + pytest；其他语言/测试框架返回 SKIPPED，不会假装支持。
- **[D] 限制**：AST 检测只能发现语法层面的削弱；语义等价改写、mock 别名、跨文件 helper 迁移无法可靠判断。
- **[H] 假设**：独立执行命令能覆盖目标项目的真实测试启动方式；需要配置钩子，不能硬编码。
- **[H] 假设**：用户愿意为了"可信"接受额外的独立执行开销；无真实用户数据。
- **[A] 待验证**：diff-cover / pytest-testmon 适配器在 Windows 上的可用性；本轮只做设计，未安装到 OpenProof 依赖。
- **[A] 边界**：test-amnesty / diffcone 的临时导出不是安全沙箱；OpenProof 若实现重放，必须在隔离环境中执行且默认关闭、显式授权。

---

## 7. 参考来源（访问日期 2026-12-13）

- GitHub REST API：`repos/0xABCD01/test-amnesty`、`repos/bearing-research/diffcone`、`repos/Bachmann1234/diff-cover`、`repos/tarpas/pytest-testmon`
- 本机源码：`D:\workbuddy工作文档\_oss-research\{test-amnesty,diffcone,diff-cover,pytest-testmon}\`
- 官方文档：PyPI diff_cover 12.0.0、pytest-testmon 2.4.2、pytest-cov 7.1.0；pytest-gremlins comparison guide
