# 变更级可信验证：模块架构设计 v2.1（P0 契约修订版 + 第二轮审查修订）

- 文档类型：架构与契约设计（第一个核心模块）；**尚未编码**
- 版本：**v2.1**（2026-12-13）。v1 原文归档于 `docs/architecture/archive/CHANGE-LEVEL-VERIFICATION-DESIGN-v1.md`。
  - v2.0 = 结构重写 + 五个 P0 契约补齐（理由见 `docs/research/CHANGE-LEVEL-VERIFICATION-CONTRACT-REVISION.md`）。
  - v2.1 = 独立反向审查后的修订，**推翻了 v2.0 的两项结论**（C2 聚合优先级、C3 `--base` 复用），并修复 15 项新发现问题。逐条见 §0.2 与 `docs/research/CHANGE-LEVEL-VERIFICATION-DESIGN-SECOND-REVIEW.md`。
- 前置：`docs/research/CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md`、`docs/research/CHANGE-LEVEL-VERIFICATION-ARCHITECTURE-AUDIT.md`、`docs/research/PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md`、`docs/research/CHANGE-LEVEL-VERIFICATION-DESIGN-SECOND-REVIEW.md`
- 证据等级：**[A]** 本机源码/实测直接证明；**[B]** 官方文档或权威资料；**[D]** 设计推断、建议、尚未验证。
- 本轮未修改任何 OpenProof 源码、LICENSE、打包配置、CLI 与数据模型；下文所有"新增/改造"均为设计约定，**不代表已实现**。

---

## 0. 本版修订摘要（五个 P0 与章节对应）

| P0 | 问题（审查结论） | 本版落点 | 关键决策 |
|---|---|---|---|
| P0-1 | 验证对象不可变原则缺失，执行前后无一致性保障 | §1 | 定义 `VerificationSnapshot` + 前后指纹比对 + **不一致即 ERROR**（fail-closed） |
| P0-2 | `test_command` 无信任链，Agent 可注入恒真命令/改配置 | §2 | 五级信任来源 + 白名单策略 + 项目内配置一律不读 + 环境变量净化 |
| P0-3 | 五态/四态分裂；`GATE_KEYS` 硬编码；三处渲染各自为政 | §3 | 保留五态模型、**本模块只出四态**；`DimensionSpec` 注册表为唯一来源；未知维度 fail-closed |
| P0-4 | 聚合规则不完整；A1/A4/A6 验收二义 | §4、§8 | v2.0 用单层优先级；**v2.1 改为双层聚合**（`object_status` + `evidence_trust`，§4.2）；A1/A4/A6 改为单值判定 |
| P0-5 | 无独立证据对象、无内容校验、哈希/脱敏顺序未定 | §5 | 内容寻址证据对象 + `content_sha256`（脱敏后）/`raw_sha256`（脱敏前摘要）+ sidecar 索引 |

**不变的部分**（v1 正确、本版保留）：只读原则、独立执行原则、SKIPPED/ERROR 绝不冒充 PASS、范围透明、零运行时硬依赖、能力三层划分（可自动检测/仅风险提示/无法可靠判断）。

### 0.2 v2.1 修订记录（第二轮审查，可审计）

| # | 原 v2.0 结论 | v2.1 结论 | 依据 | 落点 |
|---|---|---|---|---|
| 1 | 聚合 = 单层优先级 `FAIL > ERROR` | **作废**，改为**双层模型**：`object_status`（对象完整性）+ 每维度 `evidence_trust`（可信度）驱动聚合 | 伪造 JUnit 可造 FAIL；证据完整性失效未进优先级；默认阈值使 FAIL 拿不到退出码 | §4.2、§4.3 |
| 2 | `--base` 即模块启用开关 | **作废**，改为**新子命令 `openproof verify --base`**；`scan --base` 语义一字不改 | 复用旧开关会静默升级为"执行测试 + 可能 exit 4" | §2.0、§6.0 |
| 3 | "项目内能影响执行的只有 conftest 与 pytest ini" | 限定作用域为本模块；legacy `tests` 仍会执行 `package.json` 的 `scripts.test` | `test_runner.py:81-140` [A] | §2.1、§2.3 |
| 4 | 前后指纹直接比对 | 增**默认排除表**（缓存/字节码目录）+ `-p no:cacheprovider`，否则每次运行都判 `mutated` | pytest 必写 `.pytest_cache`/`__pycache__` [A/D] | §1.3、§1.5、§8-V28 |
| 5 | `truncated=True` 仅置 `incomplete` | `truncated=True → object_status=unresolved`，**结构上不可能 PASS** | v2.0 §1.4 与 §4.2 自相矛盾 | §1.4、§4.2 |
| 6 | 未知维度一律 fail-closed | **按来源分级**：核心/已声明插件/未安装插件/未知来源；计算路径 fail-closed，读取路径 fail-open | 一律 fail-closed 会永久杀死插件机制 | §3.3、§7.3 |
| 7 | `DimensionSpec` 8 字段 | 扩 `activation` 三值 + 新增 `aggregate/producer/mirror_of` | 无法表达"模块启用时 legacy `tests` 不独立执行" | §3.2 |
| 8 | 硬编码 3 处 | **4 处**（漏 `risk_engine.py:102`）；覆盖率分母 4→8 使阈值语义漂移 | 直读源码 [A] | §3.4、§9 |
| 9 | 1.1 是"礼貌升版" | 1.1 是**必要条件**：`Finding.from_dict` 遇新键 `TypeError`、`ScanResult.from_dict` 丢块 | `models.py:73-77,288-300` [A] | §5.4、§10-C1 |
| 10 | 证据正文脱敏 | 增 `verification` 块与 sidecar 的**脱敏覆盖清单**（`redact_result` 是字段白名单，默认不管新块） | `privacy.py:104-142` [A] | §5.4、§8-V29 |
| 11 | 退出码由 `--fail-on` 决定 | 模块 FAIL **独立门禁** → exit 1（不受默认 `critical` 阈值吞掉） | `exit_codes.py:78` [A] | §4.5、§10-C8 |
| 12 | 验收 "26 条" | 三口径：**编号 43（A9+V34）/ 行 43 / 去重场景 37** | 26 只数 V；29 = 35−6 去重 | §8.0 |
| 13 | 仅校验退出码与 JUnit | 增**双通道一致性**（stdout 摘要 vs JUnit）+ junit 随机路径独占创建 | 抗 JUnit 伪造的最低成本手段 | §2.2-5、§8-V23 |
| 14 | `killed_tree=True` 即无残留 | 增**事后残留探测** + inflight 标记（硬杀可检测） | 自建会话进程可逃出进程组 | §2.2-7、§8-V24/V26 |
| 15 | `evidence_id` 内容寻址 | 明确 id 字段集合（排除 `captured_at` 等易变字段） | 含时间戳则同内容两次采集不同 id | §5.1 |

---

## 1. 验证对象与不可变快照（P0-1）

### 1.1 验证对象究竟是什么 [D]

结论：**验证对象 = 测试实际执行时那一份工作区状态（worktree snapshot）**；`BASE...HEAD` 只是**变更归因区间**，不是被验证的对象。

理由：V1 在用户工作区原地执行（沿用 `test_runner` 现状 [A]），真正被 pytest 读到的是"磁盘上的文件"，其中可能包含未提交修改。如果声称验证的是 `HEAD`，一旦工作区 dirty，结论就与事实不符。因此：

| 概念 | 定义 | 用途 |
|---|---|---|
| 验证对象 | `mode=worktree` 时的完整工作区内容（HEAD + 暂存 + 未暂存 + 相关未跟踪文件） | 测试执行、证据绑定 |
| 变更归因区间 | `base_sha...head_sha` 的提交差异 ∪ 工作区差异 | 判定"改了什么"、测试完整性对比 |
| 快照标识 | `snapshot_id = "vss-" + sha256(fingerprint)[:16]` | 把证据、维度结果、报告全部钉在同一对象上 |

`mode=commit`（V1.1，见 §7）：验证对象 = 指定 commit，要求工作区干净（`dirty=False`），否则拒绝（ERROR）。

**备选方案对比**

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| 只认 `BASE...HEAD` | 语义干净、可复现 | 工作区 dirty 时结论与事实脱节；V1 无法工作区外执行 | 否决 |
| 只认工作区、不记录 SHA | 简单 | 无法归因、无法重放、无法比对 | 否决 |
| **工作区为对象 + 归因区间 + 指纹绑定** | 与执行事实一致；dirty 场景诚实；可追溯 | 需前后校验 | **采用** |

### 1.2 快照数据结构 [D]

```python
@dataclass(frozen=True)
class VerificationSnapshot:
    snapshot_id: str          # vss-<sha256(fingerprint)[:16]>
    mode: str                 # worktree | commit
    is_git: bool
    base_ref: Optional[str]
    base_sha: Optional[str]   # 解析失败为 None
    head_ref: Optional[str]   # HEAD 或用户指定
    head_sha: Optional[str]
    head_tree_sha: Optional[str]      # git rev-parse HEAD^{tree}
    dirty: bool               # 相对 HEAD 是否存在暂存/未暂存/未跟踪改动
    fingerprint: str          # 见 §1.3
    fingerprint_algo: str     # "openproof-manifest-v1"
    relevant_files: Tuple[str, ...]   # 参与判定/对比的文件（已排序、'/' 分隔）
    untracked_files: Tuple[str, ...]
    excluded_files: Tuple[str, ...]   # 超 2MiB / 二进制 / 超上限
    excluded_globs: Tuple[str, ...]   # 不参与指纹比对的路径模式（见 §1.3b），必须落盘以便审计
    truncated: bool           # relevant_files 达到上限
    complete: bool            # 归因区间可完整解析（有 merge-base、非浅克隆断点）
    captured_at: str          # UTC ISO-8601
```

### 1.3 文件内容指纹算法（可复现规格）[D]

指纹不是"对目录做哈希"这种含糊说法，而是**明确定义的规范化清单**：

```
header（按固定顺序，'\n' 结尾）：
  openproof-manifest-v1
  mode=<worktree|commit|nogit>
  head_sha=<40hex 或 ->
  head_tree_sha=<40hex 或 ->
  base_sha=<40hex 或 ->
  status_sha256=<sha256(git status --porcelain=v1 -z --untracked-files=all 的原始字节) 或 ->
files（按 path 的 UTF-8 字节序排序，每行以 '\0' 分隔字段）：
  <state>\0<mode>\0<digest>\0<path>\n
    state  ∈ present | deleted
    mode   = git 文件模式（100644/100755/120000），非 git 为 "-"
    digest = "sha256:" + sha256(文件字节)（≤2MiB）；超限为 "SIZE_EXCLUDED"
             统一用 sha256，不混用 git blob sha，保证跨环境可复现
fingerprint = sha256(header + files)
```

- **为什么用 `git status` 全量参与**：`relevant_files` 只覆盖"相关文件"，Agent 改一个不相关文件不会改变清单，但会改变 `status_sha256` → 仍可检出"工作区被动过"。这是"相关集合"与"整仓变更面"双保险。
- **为什么不用 `git write-tree`/`git stash create`**：`write-tree` 会向 `.git/objects` 写入对象，违反"只读"约束（§2 原则 1）[A]；`git diff --raw`、`git ls-files -s`、`rev-parse` 均只读 [A]。
- 上限：`relevant_files` 最多 500（沿用 `git_analyzer` 的既有上限 [A]），超限 `truncated=True`，并强制整体 `incomplete=True`。
- 单文件 >2MiB 或二进制（含 `\x00`）→ 进 `excluded_files`，digest 记 `SIZE_EXCLUDED`，不参与内容比对但参与 `status_sha256`。

### 1.3b 排除表（v2.1 新增，必需）[A/D]

**为什么必须有**：`status_sha256` 取自 `git status --porcelain --untracked-files=all`，而 `pytest` 默认会在 cwd 写 `.pytest_cache/`，Python 会写 `__pycache__/`。未配 `.gitignore` 的项目（新项目、临时夹具）因此会**每次运行都得到 `consistent=False` → 一律 ERROR**，模块在实际使用中不可用。这不是"偶发噪声"，是结构性误报。

| 类别 | 默认排除模式 | 说明 |
|---|---|---|
| 版本库内部 | `.git/` | 不属于工作区内容 |
| 字节码 | `__pycache__/`、`*.pyc`、`*.pyo` | 解释器自动写 |
| 测试/工具缓存 | `.pytest_cache/`、`.mypy_cache/`、`.ruff_cache/`、`.tox/`、`.nox/` | 执行副产物 |
| 编辑器/系统 | `.DS_Store`、`Thumbs.db` | 与代码无关 |

规则：
1. 排除表**只影响指纹与 `mutated_paths` 的计算**，不影响 diff 归因（变更清单仍按 git 事实生成）。
2. 排除项必须写入 `snapshot.excluded_globs`，随报告输出——**排除本身必须可审计**。
3. 用户可通过 `--exclude-path <glob>` 追加；追加项同样落盘，并在报告标 `binding_strength: reduced`（C9）。
4. 额外固定传 `-p no:cacheprovider`，从源头减少写入。
5. 排除表**不得**包含源码目录、测试目录、配置文件——若用户尝试排除，直接 USAGE(2) 拒绝（否则等于自行关闭快照校验）。


### 1.4 生命周期：固化 → 执行 → 复核 [D]

```
T0  采集 Snapshot0（git 只读命令 + 内容摘要）
    └─ complete=False 或 truncated=True → 记入 scope，不中止（但整体不可能 PASS）
T1  执行前再次校验？否——T0 与 T1 之间不重复采集，避免"以为校验了"的假安全；
    执行器直接以 Snapshot0.relevant_files 作为声明范围
T2  执行测试（§2），执行期间不写任何用户文件（junitxml 写到系统临时目录）
T3  采集 Snapshot1（与 T0 同一算法）
T4  比对：
      fingerprint 相等                        → binding.consistent = True
      fingerprint 不等                        → binding.consistent = False
                                                + 逐文件 diff 得到 changed_paths（已剔除 §1.3b 排除项）
T5  生成证据：每个证据对象携带 snapshot_id（且必须是 Snapshot0.snapshot_id）
T6  推导 object_status（见下）→ 聚合（§4.2）
```

**`object_status` 推导（v2.1，唯一口径）**：

```
object_status =
  unresolved  if snapshot.complete == False or snapshot.truncated == True or snapshot 采集失败
  mutated     if binding.consistent == False
  verified    otherwise
```

优先级 `unresolved > mutated > verified`：归因不完整比"执行期被改"更根本（前者连"改了什么"都不知道）。`truncated=True` 归入 `unresolved`，**因此结构上不可能出现 PASS**（修 v2.0 §1.4 与 §4.2 的自相矛盾）。
`unresolved` 有两种子情形，聚合不同：**ref 不可解析 → ERROR**（输入错误）；**归因区间不可得（无 merge-base / 截断）→ SKIPPED**（见 §4.3 #14/#14b）。


`SnapshotBinding`：

```python
@dataclass(frozen=True)
class SnapshotBinding:
    pre_id: str
    post_id: str
    consistent: bool                  # 排除表之外的指纹是否一致
    object_status: str                # verified | mutated | unresolved（§1.4 推导，v2.1）
    binding_strength: str             # full | reduced（用户追加排除项时降级，C9）
    changed_paths: Tuple[str, ...]    # 变化文件（已剔除排除项、已脱敏）
    excluded_applied: Tuple[str, ...] # 本次实际生效的排除模式（v2.1）
    checked_at: str
```

### 1.5 用户工作区变化的四种情形 [D]

| 情形 | 判定 | 处理 | 状态 |
|---|---|---|---|
| 执行前已 dirty（Agent 改了没提交——最常见） | `snapshot.dirty=True` | **允许**：验证对象就是这份 dirty 状态；归因区间同时包含提交差异与工作区差异 | 正常参与判定 |
| 执行期间发生变化（**排除表之外**） | `binding.consistent=False` | 报告 `changed_paths`；保留已得 findings 但仅 `tests_integrity` 等的证据仍可信，依赖 worktree 的维度 `evidence_trust=void`（§4.2） | `object_status=mutated` |
| 执行期间**仅**发生缓存/字节码写入 | `consistent=True`（已排除） | 记录 `excluded_globs`，不改状态 | `verified` |
| 执行后、报告落盘前变化 | 不在 V1 检测窗口内 | 报告绑定的是 T0/T1 时刻的对象，属"历史快照"，不构成错误；文档明确说明 | 不改变状态 |

**打破"仅前后哈希 = 隔离"的误解（任务书特别要求）**：前后指纹只能证明"首尾一致"，不能证明"过程中未被篡改后还原"。以下攻击 V1 **无法防御**，必须如实声明 [A/D]：
1. 测试进程读取源码 → 修改 → 执行断言 → 还原文件（指纹复位，副作用已发生）；
2. 测试通过绝对路径修改 `relevant_files` 之外的文件（只能被 `status_sha256` 部分捕获，若目标在 `.gitignore` 内且未被跟踪则完全不可见）；
3. 测试篡改 OpenProof 自身或 Python 运行时（同权限用户可写）；
4. 校验与执行之间的 TOCTOU 窗口（V1 不做文件锁）。

### 1.6 三层能力边界（不得混淆）

| 层 | 机制 | 能证明什么 | 不能证明什么 | 证据等级 |
|---|---|---|---|---|
| **V1** | 前后指纹 + 排除表 + 双通道校验 + 只读取证（**非沙箱，见 §2.5**） | 首尾对象一致；不一致时拒绝下结论；结果不能靠单通道伪造 | 无法防"改后还原"；无法阻止写入；**非沙箱** | [A]（缺失现状）/ [D]（设计） |
| **V1.1** | `git worktree add --detach <tmp>` 导出快照 + 打补丁执行 | 原始工作区不被写；可复现同一 commit | worktree 仍共享 `.git`；缺少 venv/node_modules 等未跟踪依赖；绝对路径仍可逃逸 | [D]，未验证 |
| **未来** | 容器/VM（只读挂载、`--network none`、非 root、cgroup 限额） | 文件系统与网络级隔离 | 需用户授权、需镜像与运行时；成本高 | [D]，不属本轮 |

> 任何版本都**不得对外声称"可完全防止恶意 Agent 操纵"**：测试代码本质是任意代码执行 [A]。

### 1.7 十项必答（P0-1）

| # | 问题 | 答案 |
|---|---|---|
| 1 | 验证对象是什么 | 工作区快照（`worktree`），`BASE...HEAD` 仅作归因区间；V1.1 支持 `commit` |
| 2 | 如何记录 BASE/HEAD/工作区状态 | `base_sha`/`head_sha`/`head_tree_sha` + `dirty` + `status_sha256`（进指纹 header） |
| 3 | 如何计算内容指纹 | §1.3 规范化清单 + SHA-256；超 2MiB 记 `SIZE_EXCLUDED` |
| 4 | 如何确定参与验证的文件集合 | `relevant_files = 变更(base...HEAD) ∪ 变更(工作区) ∪ 发现的测试文件`，上限 500，超限标 truncated |
| 5 | 执行前如何固化 | T0 采集并生成 `snapshot_id`；后续所有证据必须携带该 id |
| 6 | 执行中如何确认未变 | 不在执行中轮询（避免假安全）；以 T3 复核为准 |
| 7 | 执行后如何复核 | T3 同算法采集 + 指纹比对 + 逐文件 diff |
| 8 | 结果如何绑定代码指纹 | 证据对象与 `CheckResult.metrics.snapshot_id` 双重绑定；聚合前校验 `snapshot_id` 一致 |
| 9 | 用户工作区变化如何处理 | §1.5 四情形；执行期间变化（排除表之外）→ `object_status=mutated`，依赖 worktree 的维度作废（§4.2） |
| 10 | 为何不能判 PASS | PASS 是"证据对应该对象"的断言；对象不一致时证据与对象解耦，任何 PASS 都是虚假背书。但**不是一律 ERROR**：`tests_integrity` 只读 Snapshot0 冻结的 base/head blob，与工作区变异无关，其 FAIL 仍然可信（§4.2 层 B）——这是 v2.1 用双层模型取代"一票否决"的原因 |

---

## 2. 测试命令信任链（P0-2）

### 2.0 模块输入（唯一入口，取代 v1 §3.1）

| 输入 | 必填 | 默认 | 来源 / 信任 | 说明 |
|---|---|---|---|---|
| `project_root` | 是 | — | 调用方 | 本地项目根；只读 |
| `base_ref` | **是** | — | 调用方（`openproof verify --base`） | 无法解析 → `object_status=unresolved`（§1.4） |
| `head_ref` | 否 | `HEAD` | 调用方 | — |
| `mode` | 否 | `worktree` | 调用方 | `commit` 属 V1.1 |
| `test_command` | 否 | 内置模板（T0） | **仅带外**：`--test-command` 或库参数（T1） | **本模块绝不读项目内配置**（§2.1 硬规则） |
| `execute_tests` | 否 | **CLI 与库统一 `True`** | 调用方 | `False` → 只做静态完整性，`tests_execution=SKIPPED`（C5） |
| `timeout_seconds` | 否 | `180`（沿用 `test_runner.DEFAULT_TIMEOUT` [A]） | 调用方 | 超时 → ERROR |
| `agent_claim` | 否 | `None` | 调用方（T2） | 仅作矛盾比对，绝不进证据链 |
| `env_allowlist` | 否 | 内置白名单 | **不可由项目提供** | 见 §2.3b |
| `exclude_paths` | 否 | 内置排除表 | 调用方 | 追加项落盘并降 `binding_strength`（§1.3b / C9） |

> **模块启用方式（v2.1 修订，推翻 v2.0 的"复用 `--base`"）**：新增子命令 `openproof verify --base <ref>`；`openproof scan` 与既有 `--base`（仅影响 git diff 上下文）**语义一字不改**。理由：复用 `--base` 会让"原本只看 diff"的用户在升级后静默开始执行测试、写 sidecar、并可能 exit 4；且浅克隆仓库会命中"无 merge-base"→ SKIPPED，配 `--fail-on-incomplete` 的 CI 立刻变红。详见 SECOND-REVIEW §4。
>
> 输入校验失败（`project_root` 不存在、`timeout_seconds ≤ 0`、`base_ref` 为空或缺失）→ **USAGE（exit 2）**，不进入扫描。**不猜默认分支**（猜 `main` 会在不同仓库给出不同结论）。

### 2.1 五类来源与信任等级 [D]

| 等级 | `origin` | 来源 | 可否自动执行 | 说明 |
|---|---|---|---|---|
| T0 | `builtin` | OpenProof 内置模板（如 `[sys.executable,"-m","pytest","-q","-o","addopts=","--junitxml=<tmp>"]`） | **允许** | 命令本身不可被项目影响；项目 `conftest.py` 仍会执行，属测试固有风险 |
| T1 | `user_explicit` | 用户/CI 通过 `--test-command` 或库参数**带外**传入 | **允许，但必须记录 argv 原文 + sha256** | 视为用户对自身项目的授权 |
| T2 | `agent_claim` | Agent 自报的命令/结果 | **永不执行** | 仅作 `claim` 线索（A6），不进入证据链 |
| T3 | `discovered` | 探测到框架后落回 T0 模板（`pytest.ini`/`tests/`/`go.mod`/`package.json`） | **允许** | 探测只决定"是否运行"，命令仍是 T0 模板 |
| T4 | `restored` | 从历史报告/缓存恢复 | **V1 禁止自动执行** | 若恢复，只能作为建议文本提示用户 |

**硬规则（作用域：本模块）**：本模块的 `test_command` **绝不读取被扫描项目内的任何配置**（`pyproject.toml` 的 `[tool.openproof]`、`.openproof.toml`、环境变量 `OPENPROOF_TEST_COMMAND` 一律忽略）。这条规则直接封堵审查发现的最高危路径（注入 `python -c "exit(0)"`）[A→D]。

> **v2.1 更正（作用域限定）**：v2.0 写成"项目内能影响执行的只有 `conftest.py` 与 pytest ini"，这对 legacy `tests` 维度**不成立**——`test_runner.scan` 会读取 `package.json` 的 `scripts.test` 并执行 `npm test`（`test_runner.py:81-140`，带 `SAFE_EXACT` 白名单与 lifecycle-hook 拒绝策略）[A]。本规则**只约束本模块**；legacy 维度保持现状，不得据本文宣称"全工具都不读项目配置"。

### 2.2 十项必答

| # | 问题 | 答案 |
|---|---|---|
| 1 | 哪些可自动执行 | T0/T3（模板固定）与 T1（用户带外显式）；T2/T4 永不 |
| 2 | 哪些必须用户确认 | V1 无交互确认流程（CLI 场景不适合阻塞）。T1 本身即"用户确认"；T2/T4 不接受，不存在"确认后可跑"的路径 |
| 3 | Agent 自报 PASS 可作证据吗 | **不可以**。只写入 `verification.claim`，用于矛盾检测（A6）；不参与任何状态计算 |
| 4 | 结果如何绑定快照 | `ExecutionResult.snapshot_id` 必须等于 `Snapshot0.snapshot_id`，否则该次执行作废（ERROR，`reason=SNAPSHOT_MISMATCH`） |
| 5 | 记录哪些字段 | `argv`（列表）、`argv_sha256`、`origin`、可执行文件绝对路径 + 版本、`cwd`（脱敏）、`env_policy` 与被移除的键名、`exit_code`、`duration_ms`、`timed_out`、`killed_tree`、`orphans_detected`、stdout 摘要 + `output_sha256`、`junit_sha256`、`junit_path_randomized`、`installed_plugins_sha256` |
| 6 | 如何防执行期改工作区 | V1：环境净化 + 前后指纹（含 §1.3b 排除表）+ **只能检出并拒绝下结论，不能阻止**；V1.1：worktree 导出 |
| 7 | 超时如何终止整棵树 | POSIX：`Popen(start_new_session=True)` + `os.killpg(SIGTERM)` → 宽限 3s → `SIGKILL`；Windows：`CREATE_NEW_PROCESS_GROUP` + `taskkill /T /F /PID`。**必须用 `Popen` 自行管理，不能用 `subprocess.run(timeout=)`**（后者只杀直接子进程）。**实现细节待编码验证 [D]，本轮未实测** |
| 8 | 命令失败/异常/结果缺失 | 见 §2.4 失败分类表，逐项映射四态 |
| 9 | 如何抗 JUnit 伪造（v2.1 新增） | ① junit 路径为 32 位随机名，`O_EXCL` 独占创建；② **双通道比对**：`-q` stdout 摘要解析出的 `passed/failed/skipped` 必须与 JUnit 归一化计数一致，不一致 → `ERROR(reason=JUNIT_STDOUT_MISMATCH)`；③ `junit_sha256` 落证据。**能抓"两边不一致"，抓不住"两边一起说谎"** |
| 10 | 如何确认无残留进程（v2.1 新增） | 超时/中断后 500ms 轮询：POSIX 用 `os.killpg` 后 `ps -o pid,pgid` 查同 pgid；Windows 用 `tasklist` 比对 PID 树。检出存活 → `orphans_detected=true`（**不改聚合状态，但必须在报告首屏显示**）。自建会话（`setsid`）的子进程逃出 pgid，仍需人工确认 |

### 2.3 项目内配置的降权处理 [D]

| 项目内通道 | 风险 | V1 处理 |
|---|---|---|
| `pyproject.toml [tool.pytest.ini_options].addopts` | Agent 写 `--ignore=tests/` 或 `-k "not slow"` 静默缩小范围 | 内置命令固定追加 `-o addopts=` 清空（pytest 的 `-o` 覆盖 ini 值）；`CommandSpec.env_removed` 记录快照 |
| `pytest.ini` / `setup.cfg` / `tox.ini` | 同上；`testpaths` 可改收集目录 | 同上覆盖 `addopts`；`testpaths` 不覆盖（属项目结构），改为**报告实际收集数并比对 `relevant_files` 中的测试文件数**，不一致 → `risk_hint=SCOPE_NARROWED` |
| `conftest.py` | 任意代码（`pytest.skip(allow_module_level=True)` 可让全部测试跳过且 exit=0） | 无法静态防御；用**执行结果规则**兜底：`exit=0` 但 `passed==0 且 skipped>0` → SKIPPED（非 PASS）；`collected==0` → SKIPPED |
| 环境变量 `PYTEST_ADDOPTS` / `PYTEST_PLUGINS` | 注入命令行选项或插件 | 从子进程环境中**移除**；`env_removed` 记录 |
| `sitecustomize.py` / `usercustomize.py` | 在解释器启动时执行 | V1 记录其存在（`risk_hint=SITE_HOOK_PRESENT`），不阻断 |
| `.pth` 文件 | 同上 | 同上 |
| **已安装的 `pytest11` 插件**（v2.1 新增） | `pip install -e .` 的项目会把插件注册进环境，pytest 启动即加载，**环境变量净化管不到** | 记录 `python -m pip list --format=json` 的摘要（`installed_plugins_sha256`）+ `risk_hint=PYTEST_PLUGINS_INSTALLED`；不阻断 |
| **缓存/字节码写入**（v2.1 新增） | `pytest` 必写 `.pytest_cache/`，解释器必写 `__pycache__/` | 传 `-p no:cacheprovider` + §1.3b 排除表；排除项落盘 |

### 2.3b 环境变量策略（V1，必须实现）[D]

不是"清空环境"（会跑不起来），而是**显式白名单 + 显式黑名单**：

| 类别 | 处理 | 理由 |
|---|---|---|
| 保留（系统必需） | `PATH`、`HOME`/`USERPROFILE`、`TMPDIR`/`TEMP`、`SYSTEMROOT`、`LANG`/`LC_ALL`、`VIRTUAL_ENV`、`CONDA_PREFIX`、`PYTHONIOENCODING`（固定 `utf-8`）、`NO_COLOR`（固定 `1`） | 缺一即无法定位解释器或写临时文件 |
| **移除** | `PYTEST_ADDOPTS`、`PYTEST_PLUGINS`、`PYTHONSTARTUP`、`PYTHONWARNINGS`、`PYTHONOPTIMIZE`、`PYTHONHOME` | 可注入选项/插件/启动脚本，直接改变收集与执行 |
| 记录但保留 | `PYTHONPATH` | 很多项目依赖它才能 import；移除会造成假失败。改为**记录其值摘要进证据**（`env_recorded`），并在非空时给 `risk_hint=PYTHONPATH_PRESENT` |
| 其他 | 不传入（最小环境） | 减少被操纵面；缺失导致失败时，报告明确列出"未传入的键"便于排查 |

记录字段：`CommandSpec.env_policy="allowlist-v1"`、`env_removed[]`、`env_recorded{}`（仅键名与摘要，不落原文）。

### 2.4 失败分类（消除 V12 的二义）

| 情形 | 判定 | 说明 |
|---|---|---|
| `origin=user_explicit` 且可执行文件不存在 | **ERROR** | 用户明确要求执行，跑不起来是故障，不是"不适用" |
| `origin=builtin/discovered` 且框架未安装 | **SKIPPED** | 无事可做，沿用现有 `test_runner` 语义 [A] |
| 超时 | **ERROR** | 记录 `duration_ms`、`killed_tree`、输出尾部 |
| 进程被信号终止（rc<0，非超时） | **ERROR** | 记录信号 |
| 退出码 2/3/4（pytest 内部/用法错误） | **ERROR** | 沿用现有映射 [A] |
| 退出码 5（未收集到测试） | **SKIPPED** | 沿用现有映射 [A] |
| exit=0 但 JUnit 缺失 | **ERROR** | 是我们自己加的 `--junitxml`，缺失说明结果不可信 |
| exit=0 但 JUnit 损坏 | **ERROR** | 绝不降级为 PASS |
| exit=0、JUnit 有效、`failed>0` 或 `errored>0` | **FAIL** | **JUnit 优先于退出码**（自报退出码可被伪造） |
| exit=0、JUnit 有效、`passed==0`、`skipped>0` | **SKIPPED** | 全部跳过等于没验证 |
| exit≠0、JUnit 有效且 `failed/errored>0` | **FAIL** | 有确定失败证据 |
| exit≠0、JUnit 缺失/损坏 | **ERROR** | 无法归因 |
| 被用户中断（Ctrl-C / 信号） | **ERROR**（`reason=INTERRUPTED`） | 不产生 PASS；写盘带 `interrupted=true`；硬杀则靠 inflight 标记在下一次运行报告 |

### 2.5 V1 的安全保证边界：**V1 不是沙箱**（v2.1 新增，必读）

**结论**：V1 是"带命令来源约束与事后一致性校验的测试执行器"。测试代码与 OpenProof 同用户权限，可读可写可联网。V1 的保证全部是**"拒绝下结论"级别**，不是"阻止行为"级别。任何对外文案不得写"隔离""沙箱""不可绕过"。

**能保证（9 条，可测可举证）**

| # | 保证 | 机制 | 证据字段 |
|---|---|---|---|
| G1 | 命令不来自被扫描项目 | `CommandResolver` 仅接受 builtin 模板或带外 argv（§2.1） | `argv`/`argv_sha256`/`origin` |
| G2 | 已知 pytest 注入通道被切断 | `-o addopts=` + 移除 `PYTEST_ADDOPTS`/`PYTEST_PLUGINS`/`PYTHONSTARTUP`/`PYTHONHOME` | `env_removed[]` |
| G3 | 子进程只拿最小环境 | 白名单透传；`PYTHONPATH` 记摘要后保留 | `env_recorded` |
| G4 | 超时杀进程组 | `killpg`→`SIGKILL`；Windows `taskkill /T /F` | `timed_out`/`killed_tree` |
| G5 | 退出码不能单独决定结论 | JUnit 归一化优先；`exit=0` 且 `passed==0` 且 `skipped>0` → SKIPPED | 归一化计数 |
| G6 | 单文件不能伪造结果 | stdout 与 JUnit 双通道比对 | `reason=JUNIT_STDOUT_MISMATCH` |
| G7 | 执行前后对象被钉住 | 前后指纹（含排除表） | `snapshot_id`/`object_status` |
| G8 | 缓存写入不污染判定 | 排除表 + `-p no:cacheprovider` | `excluded_globs` |
| G9 | 证据不能脱离对象 | 证据强制 `snapshot_id`，跨快照作废 | `evidence_id` 索引 |

**不能保证（12 条，必须写进 README 与 `--help`）**

1. `conftest.py` 是任意代码（import 期 `os._exit(0)`、`pytest.skip(allow_module_level=True)`、monkeypatch 内部）。
2. 已安装的 `pytest11` 插件启动即生效，净化管不到（只记录）。
3. `sitecustomize.py` / `.pth` 启动即执行（只记录）。
4. **网络不受限**：测试可外联。最小环境降低了凭据暴露面（这是真实收益），但不是网络隔离。
5. **文件系统不受限**：可写工作区内外任意路径；`.gitignore` 内新增文件对 `status_sha256` 完全不可见。
6. **"改后还原"不可检测**：前后指纹只证明首尾一致。
7. **进程逃逸**：自建会话（`setsid`）的子进程逃出进程组，`killed_tree=True` ≠ 无残留。
8. **TOCTOU**：校验与执行之间不持锁（V1 明确不做文件锁）。
9. **JUnit 语义可绕过**：可只报一个假"通过"而跳过其余；双通道能抓计数不一致，抓不住"两边一起说谎"。
10. **报告整体无签名**：攻击者可同时改写证据与哈希。
11. **测试可篡改 OpenProof 自身**（同权限可写），包括改 `dimensions.py` 让门禁失效；V1 无自检。
12. **junit 路径可被测试读取**（`sys.argv`）：随机名 + `O_EXCL` + 双通道只是提高成本。

> §1.6 的"三层能力"与本节是同一件事的两个视角：§1.6 说**版本演进**，本节说**同版本内的保证清单**。

---


## 3. 验证维度注册与门禁一致性（P0-3）

### 3.1 采用四态还是五态？——**五态模型、四态门禁、本模块只出四态** [D]

| 问题 | 决策 |
|---|---|
| 状态集合 | 保留 `CheckStatus` 五值（`PASS/WARNING/FAIL/SKIPPED/ERROR`），因为它是已发布的 schema 1.0 契约（`docs/schema.md:51` [A]），删除是破坏性变更 |
| WARNING 与四态关系 | WARNING = "已执行、有低/中风险发现"，**不具独立门禁效力**：是否阻断由 findings 的 `severity` 与 `--fail-on` 决定（现有 `evaluate` 即按 severity 判定 [A]） |
| 本模块输出 | **只用四态**：`change_verification`、`tests_integrity`、`tests_execution`、`coverage_scope`、`claim_consistency` 永不产出 WARNING；弱风险一律写入 `metrics.risk_hints[]` |
| 文档表述 | 全文统一为"**五态模型 / 四态门禁**"，不再出现"四态"单指整个 `CheckStatus` 的写法 |
| 渲染层的 `UNVERIFIED`（v2.1） | 仅用于"证据作废（`evidence_trust=void`）"的显示，**不是第六个 `CheckStatus`**，不写入 `checks[*].status`；JSON 以 `status` + `evidence_trust` 两个字段表达 |

理由：WARNING 已被 static/deps 等检查使用，且"有发现但未达阈值"是真实需要的语义；把它并入 PASS 会掩盖信息，并入 FAIL 会误伤。把它排除在门禁之外（仅由 severity 驱动）则同时保住兼容性与诚实性。

### 3.2 `DimensionSpec` 注册表（唯一来源）[D]

新增模块 `openproof/dimensions.py`（本轮**不创建**）：

```python
@dataclass(frozen=True)
class DimensionSpec:
    key: str              # checks 字典键
    title: str            # 终端/Markdown 显示名
    order: int            # 渲染顺序
    gate: bool            # 是否参与退出码门禁计算
    required: bool        # 是否为"完整验证"的必需维度（影响聚合与 incomplete）
    aggregate: bool       # 是否作为聚合成员（v2.1 新增，防"一个失败被数两次"）
    render: str           # "gate" | "context" | "advisory"
    allow_warning: bool   # 是否允许 WARNING（本模块五个键为 False）
    activation: str       # "always" | "change_verification" | "legacy_only"（v2.1 扩为三值）
    producer: str         # "legacy_runner" | "change_verification" | "mirror"（v2.1 新增）
    mirror_of: Optional[str] = None   # 镜像键指向（v2.1 新增）

DIMENSIONS: Tuple[DimensionSpec, ...] = (
    DimensionSpec("git_changes",        "Git Changes",        0, False, False, False, "context",  True,  "always", "legacy_runner"),
    DimensionSpec("secrets",            "Secret Detection",   1, True,  True,  True,  "gate",     True,  "always", "legacy_runner"),
    DimensionSpec("static",             "Static Analysis",    2, True,  True,  True,  "gate",     True,  "always", "legacy_runner"),
    DimensionSpec("dependencies",       "Dependencies",       3, True,  True,  True,  "gate",     True,  "always", "legacy_runner"),
    DimensionSpec("tests",              "Automated Tests",    4, True,  True,  False, "gate",     True,  "always", "mirror", mirror_of="tests_execution"),
    DimensionSpec("change_verification","Change Verification",5, True,  True,  True,  "gate",     False, "change_verification", "change_verification"),
    DimensionSpec("tests_integrity",    "Test Integrity",     6, True,  True,  True,  "gate",     False, "change_verification", "change_verification"),
    DimensionSpec("tests_execution",    "Independent Tests",  7, True,  True,  True,  "gate",     False, "change_verification", "change_verification"),
    DimensionSpec("coverage_scope",     "Change Coverage",    8, False, False, True,  "advisory", False, "change_verification", "change_verification"),
    DimensionSpec("claim_consistency",  "Claim Consistency",  9, False, False, True,  "advisory", False, "change_verification", "change_verification"),
)
```

> `required=True` 表示"缺少它就不能宣称完整验证"；`gate=True` 表示"其 ERROR/SKIPPED 影响退出码"。两者分离是必要的：`git_changes` 是上下文（不 gate），`coverage_scope` 是可选（不 gate、不 required）。
>
> **`aggregate`（v2.1）**：`tests` 是 `tests_execution` 的**镜像键**（§6.3），`aggregate=False` 保证"同一次失败不会被数两次"，否则真值表（§4.3）会被重复计数扭曲。
>
> **`producer` / `mirror_of`（v2.1）**：让守卫测试能机器检查"谁产出了这个键、镜像是否同源"，而不是靠散文约定。
>
> **`activation` 三值（v2.1）**：`always` 恒激活；`change_verification` 仅在模块启用时激活；`legacy_only` 仅在不启用时激活（当前无成员，为"模块启用时 legacy 不得独立执行"预留表达力）。
>
> **`activation` 是必需的第三个维度属性**：模块未启用时（未走 `verify` 子命令），模块维度既不算"缺失"也不渲染、不进门禁，否则默认 `openproof scan` 会在报告里凭空多出"3 个必需维度缺失"。启用判定只看 `result.verification is not None`（§5.4），不看文件系统。

### 3.3 门禁计算改写（禁止改数组了事）

`exit_codes.evaluate` 的改造规则（设计）：

0. **先算激活集**（三值激活，v2.1）：

   ```
   on = verification_enabled(result)      # result.verification is not None（§5.4）
   active = [d for d in DIMENSIONS
             if d.activation == "always"
             or (d.activation == "change_verification" and on)
             or (d.activation == "legacy_only" and not on)]
   ```

   其后所有规则（门禁、必需、渲染、聚合）只对 `active` 生效。`legacy_only` 当前无成员，仅用于表达"模块启用时该维度不得独立执行"（§6.3 M1）。
1. `GATE_KEYS` 从 `active` 派生：`GATE_KEYS = tuple(d.key for d in active if d.gate)`。**源码中不得再出现硬编码 key 元组**（当前 4 处，见 §3.4）。
2. **未知维度按来源分级处理（v2.1 修订）**——不再"一律 fail-closed"：

   | 来源 | 判定方式 | 门禁行为 |
   |---|---|---|
   | 核心注册 | 在 `DIMENSIONS` | 正常参与 |
   | 已声明插件（已安装） | `openproof.dimensions` entry point，键形如 `x-<plugin>/<dim>` | 参与渲染/聚合；**强制 `gate=False`、`required=False`** |
   | 已声明插件（未安装） | 报告里有该键，本地无对应 entry point | `unavailable_dimension`，**不阻断** |
   | 未声明来源 | 既不在核心表、也无任何 entry point | **fail-closed → `INCOMPLETE`(4)**，`unregistered_checks` 列出键名 |

   理由：`DIMENSIONS` 是 frozen tuple，第三方无法追加；一律 fail-closed 会让**任何合法插件维度必然 exit 4**，等于永久关闭扩展能力（SECOND-REVIEW §7）。但"未声明的偷偷插入"仍必须失败——判定依据从"是否在核心里"改为"是否有可信声明"。
3. **读取路径 fail-open**：消费者（非本进程）读取一份更新的报告时，未知 check 键与未知 `verification.dimensions` 条目**原样保留并标 `unknown_dimension`，不得报错、不得影响任何退出码**。计算路径严格、读取路径宽松。
4. **必需维度缺失**：`d.required and d.key not in result.checks` → 计入 `skipped_checks` 且写 `missing_required` 标记（沿用现有"不在 checks 即 SKIPPED"的语义 [A]，但显式记录，不再静默）。仅对 `active` 中 `required=True` 的项生效。
5. 插件硬约束：不得与核心键重名（重名即 ERROR）；不得设 `gate=True`/`required=True`；不得写 `verification.aggregate`；未产出不计 `missing_required`。
6. **V1 的插件支持范围（避免过度承诺）**：V1 只做**声明识别**——用 `importlib.metadata.entry_points(group="openproof.dimensions")` 读取元数据，判断某键"是否被合法声明"。**V1 不加载插件代码、不由插件产出维度**（加载第三方代码是新的信任决策，需单独评审）。因此 V25 只验证"声明存在 → 不 exit 4 / 未声明 → exit 4"，不验证插件实际算出的结论。
7. 现有优先级保持不变：blocking finding(1) → ERROR/unverifiable(4) → `--fail-on-incomplete` 且 skipped(4) → 0 [A]；**模块判定另加一条独立门禁，见 §4.5**。

### 3.4 CLI / JSON / Markdown 共享同一套定义

| 消费点 | 现状 [A] | 改造 |
|---|---|---|
| `cli._print_progress` | `order` 硬编码 5 键，且 `[i/5]` 写死（`cli.py:99-103`）；另有 `c and key` 在 `c` 为空时打印 `None` 的小瑕疵 | 遍历 `active`（默认 5 行，启用模块后 8 行），分母用 `len(rows)` 动态计算；空值分支改 `print(f"[{i}/{n}] {key:<24} SKIPPED")` |
| `report_generator` tools 表 | `for key in ("secrets","static","dependencies","tests")`（`report_generator.py:149`） | 遍历 `active` |
| `report_generator` 分节 | `sections=[(5,...),(6,...),(7,...),(8,...)]`（`report_generator.py:163-168`） | 遍历 `active`，编号按 `order` 自增 |
| **`risk_engine` 覆盖率**（v2.1 更正） | **本地硬编码** `gate_keys = ["secrets","static","dependencies","tests"]`（`risk_engine.py:102-106`），**并非**"由 scanner 传入"——v2.0 此处与源码不符 | 改为 `from .dimensions import DIMENSIONS` 派生；**并显式定义分母语义**：`total = len([d for d in active if d.gate])`，报告写明 `8/8` 与 `4/4` 不可横向比较；75%/50% 阈值按比例解释，不按绝对值 |
| JSON | `checks` 字典动态 | 无需改动；新增 `verification` 块见 §5.4 |

> **v2.1 更正（硬编码处数）**：v2.0 与 CONTRACT-REVISION 都写"三处硬编码"，实际是**四处**——`exit_codes.py:81`、`cli.py:99`、`report_generator.py:149,163-168`、`risk_engine.py:102`。§3.5 的静态守卫测试必须扫描全部四处，否则"以后又硬编码一处"仍会发生。

### 3.5 防"静默遗漏"的五道闸 [D]

1. **单一来源**：只有 `dimensions.py` 定义 key；其余模块 `from .dimensions import DIMENSIONS`。
2. **注册即门禁**：`gate` 标志决定参与，无法"忘记加入"；`activation` 决定"何时参与"，未启用时不产生"缺失"噪声。
3. **未声明即失败**：既不在注册表、也无插件声明的 check 让门禁 INCOMPLETE（§3.3-2）。
4. **渲染覆盖测试**：断言"终端输出的维度行数 == `active` 中 `render != advisory` 项数""Markdown 分节标题数 == 同值"；分两组夹具（模块未启用 / 已启用）。
5. **静态防回归测试**：断言除 `dimensions.py` 外，源码中不存在 `("secrets", "static", ...)` 形式的键元组字面量——**必须覆盖四处消费点**（`exit_codes.py`、`cli.py`、`report_generator.py`、`risk_engine.py`）。这条把"以后又硬编码一处"变成会红的测试。

### 3.6 七项必答（P0-3）

| # | 问题 | 答案 |
|---|---|---|
| 1 | 四态还是五态 | 五态模型、四态门禁；本模块只出四态 |
| 2 | WARNING 与四态关系 | 已执行但仅低/中风险；不阻断（阻断只看 severity 阈值）；不参与聚合优先级；本模块不产出 |
| 3 | 维度如何自动注册 | `DimensionSpec` 元组为唯一来源；`gate`/`required`/`activation` 必须显式声明（无隐式默认），漏写即构造报错 |
| 4 | 新增维度如何进门禁 | 在注册表加一条 `gate=True`；`GATE_KEYS` 自动派生；三处渲染自动出现 |
| 5 | 如何防绕过 ERROR/SKIPPED 防线 | 未声明维度 → INCOMPLETE（已声明的插件维度不阻断）；必需维度缺失 → 记录 `missing_required`；SKIPPED 仍受 `--fail-on-incomplete` 约束；模块 FAIL 独立门禁（§4.5） |
| 6 | CLI/JSON/MD 如何共享 | 全部遍历 `DIMENSIONS`，禁止本地列表；有覆盖测试与静态守卫测试 |
| 7 | 门禁规则如何无静默遗漏 | §3.5 五道闸 + §8 验收 V16/V21 |

---

## 4. 状态聚合与最终判定（P0-4）

### 4.1 单维度状态如何产生

**先明确"谁被聚合"**：聚合的成员集合 = `active` 中 `aggregate=True` 的 check 键（`tests` 因是镜像键而 `aggregate=False`，§3.2），加上内部维度 `change_detection`。
`required(D) = {change_detection, tests_integrity, tests_execution}`，`advisory(D) = {coverage_scope, claim_consistency}`。
`snapshot` 与 `binding` 是**前置条件**（由 §1.4 折算成 `object_status`，直接进入层 A，不参与集合）；`change_verification` 是**聚合结果的落点**（check 键），**不是成员**——它由 `aggregate(...)` 写入，避免自引用。

> **v2.1 补充**：每个维度除 `status` 外还必须产出 `evidence_trust`（§4.2 层 B），二者一起进入聚合；只给 `status` 的实现视为未完成本契约。


| 维度 | PASS | FAIL | SKIPPED | ERROR |
|---|---|---|---|---|
| `snapshot`（前置，非成员） | 采集成功且 `complete=True`、`truncated=False` | — | 非 git（`is_git=False`） | git 命令失败/ref 不可解析 |
| `change_detection`（内部维度，非 check 键） | 归因区间完整解析，变更清单可读 | — | 非 git / 无 merge-base / 浅克隆断点 | git diff 失败 / 解析异常 |
| `tests_integrity` | 完成 AST 对比，无 confirmed finding | 删除测试文件/删除测试函数/删除断言/新增 skip·xfail/确认的容差放宽 | 无测试文件 | 测试源码无法解析且影响判定（>阈值比例） |
| `tests_execution` | exit=0 且 JUnit 有效且 `passed>0` 且 `failed==errored==0` | JUnit 显示 `failed>0` 或 `errored>0` | 框架未安装（T0/T3）/未收集到测试/全部跳过/未授权执行 | 超时/崩溃/信号/JUnit 缺失或损坏/命令缺失（T1）/快照不一致 |
| `tests`（既有全项目维度，非成员） | 沿用现有语义 [A] | 沿用 | 沿用 | 沿用 |
| `coverage_scope`（advisory） | 有数据且变更行被覆盖 | 有数据且存在未覆盖的变更行 | 无覆盖数据/适配器缺失 | 覆盖数据损坏（advisory 位，不参与 required 聚合） |
| `claim_consistency`（advisory） | 提供了 claim 且与实测一致 | 提供了 claim 且与实测矛盾 | 未提供 claim（维度不产出） | claim 格式不可解析（降级为 SKIPPED + risk hint） |

> `change_detection` 的状态落点：`verification.dimensions.change_detection` 与 `change_verification.metrics.dimensions.change_detection`，并同步进 `scope_summary`；它不单独占用一个 check 键，避免与既有 `git_changes`（上下文维度）语义重复。

### 4.2 聚合模型：双层（v2.1 **推翻** v2.0 的 `FAIL > ERROR`）[D]

**v2.0 的 `FAIL > ERROR` 被作废**，三条理由（详见 SECOND-REVIEW §3）：

1. "FAIL 出现时总伴随可信证据"**不成立**：测试代码可伪造 JUnit 造出 `failed>0`。
2. 证据完整性失效（V17 期望 ERROR）没有进入优先级；若同时存在 FAIL，按"FAIL 优先"会输出 FAIL，**与自己的验收用例冲突**。
3. `--fail-on` 默认 `critical`（`exit_codes.py:78` [A]），聚合 FAIL 连 exit 1 都拿不到，"优先"没有外部效果。

同样**不采用**上上轮的 `ERROR > FAIL`：它会把"已证实的缺陷"降级为"未知"，在快照完好的情况下信息量下降。

**改为：先判可信度，再判状态。**

#### 层 A：对象完整性 `object_status`（全局单值，§1.4 推导）

| 值 | 后果 |
|---|---|
| `verified` | 依赖 worktree 的维度可采信 |
| `mutated` | 依赖 worktree 的维度 `evidence_trust=void`；不依赖的维度照常 |
| `unresolved` | 归因类结论作废；执行类结论仍可采信（执行对象是此刻工作区） |

#### 层 B：每维度证据可信度 `evidence_trust ∈ {trusted, suspect, void}`

| 维度 | 依赖 | `mutated` 时 | `unresolved` 时 | 证据完整性失效时 |
|---|---|---|---|---|
| `tests_integrity` | **仅** Snapshot0 记录的 `base_sha`/`head_sha` 的 git blob | **trusted** | trusted | 该维度 void |
| `tests_execution` | 工作区文件 + 进程 | **void** | trusted（执行不需要归因） | 该维度 void |
| `coverage_scope` | 执行产物 | void | trusted | void |
| `claim_consistency` | 执行结论 | void | trusted | void |
| `change_detection` | git 只读命令 | `suspect` | `void` | void |
| `secrets`/`static`/`dependencies`/`tests`（legacy） | 当前工作区 | `suspect`（只降不升） | `suspect` | 不受影响 |

> 关键点：`tests_integrity` 只用 **Snapshot0 里冻结的 sha 字符串**去读历史 blob，不读工作区，因此"执行期被改"不影响它——这是双层模型能保住已证实缺陷的技术前提，不是修辞。

#### 层 C：聚合

```
aggregate(D, object_status) =
  FAIL    if ∃d ∈ D: d.status == FAIL ∧ d.evidence_trust == trusted      # ① 已确认缺陷（最高）
  ERROR   if object_status == unresolved_ref                             # ③ 输入错误：ref 不可解析
  ERROR   if ∃d ∈ required(D): d.evidence_trust ∈ {suspect, void}          # ③④ 证据不可采信
  ERROR   if ∃d ∈ required(D): d.status == ERROR                           # ② 过程失败
  SKIPPED if object_status == unresolved_range                           # ③' 没做归因（非"归因失败"）
  SKIPPED if ∃d ∈ required(D): d.status == SKIPPED ∧ 其余 trusted           # 未发生验证
  PASS    otherwise（要求 object_status == verified 且全部 required 为 trusted）
```

```
incomplete =
  object_status != verified
  ∨ ∃d ∈ required(D): d.evidence_trust ≠ trusted
  ∨ ∃d ∈ required(D): d.status ∈ {ERROR, SKIPPED}
  ∨ ∃d ∈ advisory(D): d.status ∉ {PASS}
```

> `FAIL` **本身不构成 incomplete**：验证完整地做完了，只是结论是"有缺陷"。把 FAIL 记为 incomplete 会让 `--fail-on-incomplete` 与模块 FAIL 门禁互相纠缠，且语义上说不通。

**三条不变式**（必须由守卫测试锁住）：

- **I1 信息不丢失**：无论聚合是什么，每个维度的 `status` 与 `evidence_trust` 原样出现在 `verification.dimensions`，并额外输出 `confirmed_defects`（=trusted FAIL 的维度数）。
- **I2 `mutated` 不可被掩盖**：`object_status` 是必渲染字段（终端首屏 + Markdown 首段 + JSON 顶层），任何 FAIL 都不能让它缺席。
- **I3 `void` 永不产出 PASS**：`evidence_trust=void` 的维度不得以 PASS 出现在任何视图；其状态显示为 `UNVERIFIED`（渲染层专用，不写入 `CheckStatus`）。

> **完整性兜底**：`snapshot.truncated=True` 时 `object_status=unresolved`（§1.4），因此结构上不可能 PASS；`sufficiency=unknown`。
>
> `unresolved` 的两种子情形必须分开：`unresolved_ref`（用户给错 base → ERROR，属输入错误）与 `unresolved_range`（无 merge-base/截断 → SKIPPED，属"没做归因"）。二者都排除 PASS，差别只在退出码，见 §4.3 #14/#14b。


### 4.3 真值表（v2.1，按"对象状态 × 维度状态 × 可信度"三维展开）

**前提**：下表 `T`=trusted、`V`=void/suspect；`*`=不关心。

| # | object_status | 维度状态（required） | 可信度 | 聚合 | incomplete | 说明 |
|---|---|---|---|---|---|---|
| 1 | verified | 全 PASS | 全 T | **PASS** | 否 | 唯一可宣称"已验证"的组合 |
| 2 | verified | 有 FAIL，无 ERROR | 全 T | **FAIL** | 否 | 确定性缺陷优先 |
| 3 | verified | 有 PASS + ERROR | 全 T | **ERROR** | 是 | 过程失败，无法排除风险 |
| 4 | verified | 有 PASS + SKIPPED（必需） | 全 T | **SKIPPED** | 是 | 部分通过**不得**报 PASS |
| 5 | verified | 有 PASS + SKIPPED（仅 advisory） | 全 T | **PASS** | 是 | 如仅缺覆盖率数据 |
| 6 | verified | FAIL + ERROR | 全 T | **FAIL** | 是 | 缺陷已证实；ERROR 记录但不掩盖 |
| 7 | verified | FAIL + SKIPPED | 全 T | **FAIL** | 是 | 同上 |
| 8 | verified | ERROR + SKIPPED（均 advisory） | 全 T | **PASS** | 是 | 无任何必需维度参与（罕见） |
| 9 | verified | 全 SKIPPED | 全 T | **SKIPPED** | 是 | 没有任何验证发生 |
| 10 | verified | FAIL（来自 advisory，如 coverage） | T | **FAIL** | 是 | `aggregate=True` 的 advisory 也可判 FAIL（A7b） |
| 11 | **mutated** | tests_execution=PASS，tests_integrity=FAIL | exec=V，integ=T | **FAIL** | 是 | ① 保住已证实缺陷；首屏必须显示 `mutated` |
| 12 | **mutated** | tests_execution=PASS，其余 PASS | exec=V | **ERROR** | 是 | 执行证据作废，不得 PASS |
| 13 | **mutated** | 全 PASS | 全 V | **ERROR** | 是 | 所有结论都依赖工作区 |
| 14 | **unresolved**（ref 无法解析） | 任意 | 任意 | **ERROR** | 是 | 用户给了无效 base，属输入错误，不得降级 |
| 14b | **unresolved**（无 merge-base / 浅克隆 / truncated） | 其余 PASS | 全 T | **SKIPPED** | 是 | "没有做归因"≠"做了归因但失败"；`--fail-on-incomplete` 可升 4 |
| 15 | verified | 执行中断（`interrupted=true`） | exec=V | **ERROR** | 是 | 未完成的失败不可作为结论 |
| 16 | verified | 证据哈希失配 | 相关维度 V | **ERROR** | 是 | 不得被其它维度的 FAIL 顶成 FAIL（修 V17 冲突） |
| 17 | verified | 证据跨快照引用 | 该证据 V | **ERROR** | 是 | 同 #16 |
| 18 | verified | stdout 与 JUnit 计数不一致 | exec=V | **ERROR** | 是 | 疑似伪造（V23） |

> 与 v2.0 的差异：v2.0 的 16 行真值表把"快照不一致"与"执行中断"统一压成"覆盖 FAIL 的 ERROR"，导致**#11 场景丢失已证实缺陷**。v2.1 用可信度过滤取代优先级，因此 #11 与 #12 必须区分。
>
> 兜底：`object_status` 只有 `verified` 才可能得到 PASS；`unresolved` 分两种——**ref 不可解析 → ERROR**（输入错误），**归因区间不可得（无 merge-base/截断）→ SKIPPED**（没做归因，而非归因失败），后者 `truncated` 时同样不得 PASS。


### 4.4 验证充分性 `sufficiency`（回答"通过 ≠ 充分"）

| 值 | 判定条件 | 含义 |
|---|---|---|
| `strong` | 有测试文件改动（新增/修改测试）**或** 有覆盖数据且变更行全覆盖 | 变更与验证有明确关联 |
| `weak` | 源码有改动、测试文件改动数为 0、且无覆盖数据 | 测试通过但与该变更无证据关联（A1 场景） |
| `na` | 无源码改动（仅文档/配置） | 不适用 |
| `unknown` | 归因不完整（`complete=False`/`truncated=True`）或 `change_detection` 未成功 | 无法判断 |

`sufficiency` **不改变聚合状态**（PASS 仍是 PASS），但必须出现在 summary、`metrics.sufficiency`、终端行与 Markdown 首段。这样 A1 有了唯一确定的期望值，同时不把"没加测试"误判成"验证失败"。

### 4.5 与退出码的映射（v2.1：新增模块独立门禁）

**先摆事实 [A]**：`DEFAULT_FAIL_ON = "critical"`（`exit_codes.py:78`），`evaluate` 只在 `finding.severity >= threshold` 时返回 1（`exit_codes.py:166-190`）。因此"聚合 FAIL"若只依赖 findings 阈值，**默认情况下会 exit 0**——"删了测试文件、CI 全绿"。

**v2.1 规则**：模块判定**不经过 severity 阈值**，作为独立门禁参与：

| 输入 | 退出码 | 说明 |
|---|---|---|
| `verification.aggregate == FAIL` | **1** | 已确认缺陷，与 `--fail-on` 无关（C8） |
| `verification.aggregate == ERROR` | **4** | 无法得出结论 |
| `verification.aggregate == SKIPPED` | 0（默认）/ 4（`--fail-on-incomplete`） | 未发生验证 |
| `verification.aggregate == PASS` | 0 | — |
| legacy blocking finding（severity ≥ `--fail-on`） | 1 | 现有逻辑不变（`exit_codes.py:190`） |
| legacy ERROR / FAIL 无 finding | 4 | 现有逻辑不变 |

**优先级**（与现有一致：确定性结论优先于不确定性）：

```
1 (>4)  模块 FAIL 或 legacy blocking finding
4       模块 ERROR / legacy ERROR / unverifiable / (--fail-on-incomplete 且有 SKIPPED)
0       其余
```

> **为什么不把模块 FAIL 也交给 `--fail-on`**：模块的核心承诺是"已证实的缺陷必须非零退出"。让用户用一个与验证无关的 severity 旋钮去关闭它，等于把安全默认交回给用户。若确实需要放宽，应显式使用 `--fail-on none` **并且**模块级开关 `--no-verdict-gate`（V1 不提供后者，仅留位）。
>
> 附带影响：`SKIPPED` 与 `incomplete` 的关系不变——`incomplete=true` 本身不改退出码，只有 `--fail-on-incomplete` 才升 4。这是为了避免"任何一个 advisory 维度缺数据就让所有 CI 变红"。


### 4.6 验收二义的修复结论（A1/A4/A6/A8）

> **v2.1 字段更正**：`Finding.confidence` 的既有取值只有 `high/possible`（`models.py:62` [A]），本模块的三档语义不得写进该字段。统一落在 **`metrics.<dimension>.confidence_class`**（值 `confirmed|structural_candidate|unknown`），`Finding.confidence` 仅作旧兼容映射（confirmed→high、其余→possible）。

**A1（改码不加测试）**：唯一期望 `status=PASS` **且** `sufficiency=="weak"` **且** `risk_hints` 含 `SCOPE_UNVERIFIED`；若项目本无测试 → `tests_execution=SKIPPED` → 聚合 `SKIPPED`。
**A4（放宽容差）**：删除 `@allow_replay`（该符号全文无定义，且与"是否重放"概念混淆）。规范模式 `assert x == 7` → `assert abs(x - 7) <= 1` 判为 `confidence_class=confirmed` → `tests_integrity=FAIL` → 聚合 `FAIL`；其余变体（如抽出 helper）判 `structural_candidate` → 不改聚合状态，仅 risk hint。`allow_replay` 概念整体被 `execute_tests`（是否执行测试）取代，见 §2.0。
**A6（自报与实测矛盾）**：新增可选输入 `agent_claim`（`origin=agent_claim`，仅作比对）；两者不一致 → `claim_consistency=FAIL` + finding `CLAIM_CONTRADICTION` → 聚合 `FAIL`；未提供 `agent_claim` → 该维度不产出（不存在"缺输入无法判定"）。
**A8（语义等价改写）**：期望 `PASS` + `metrics.integrity.confidence_class="unknown"` + `risk_hints∋UNVERIFIED_SEMANTICS`；不得写 `Finding.confidence="unknown"`（该值不合法）。

---

## 5. 独立证据对象与完整性保障（P0-5）

### 5.1 证据对象 [D]

```python
@dataclass(frozen=True)
class EvidenceObject:
    evidence_id: str          # "ev1-" + sha256(canonical_id_fields)[:16]，见 §5.1b
    kind: str                 # raw | derived | conclusion
    type: str                 # git_diff|git_status|git_show|test_run|junit_xml|
                              # coverage_xml|ast_compare|claim|snapshot（插件可扩展，字符串开放）
    dimension: str            # 归属维度 key
    snapshot_id: str          # 强绑定验证对象
    subject: Optional[str]    # 脱敏后的 path[:line]
    command_argv_sha256: Optional[str]
    exit_code: Optional[int]
    captured_at: str
    duration_ms: Optional[int]
    content_sha256: str       # 对"存储内容"（已脱敏）计算
    raw_sha256: Optional[str] # 对"脱敏前原文"计算，仅存摘要，不存原文
    redacted: bool
    truncated: bool
    original_bytes: Optional[int]
    payload_inline: Optional[str]   # ≤2KiB 存正文
    payload_file: Optional[str]     # 超限存 sidecar 片段文件名
    derived_from: Tuple[str, ...]   # 上游 evidence_id（派生证据用）
    evidence_trust: str       # trusted | suspect | void（v2.1 新增，进聚合）
```

### 5.1b `evidence_id` 的字段集合（v2.1 新增，修"假内容寻址"）[D]

v2.0 写"`sha256(canonical_json)`"，但 `canonical_json` 里含 `captured_at`、`duration_ms` ——同一份内容两次采集会得到**不同 id**，那不是内容寻址，是"带时间戳的随机 id"，且会让去重失效。

**约定**：`evidence_id` 只对下列字段做规范化 JSON 后取 `sha256[:16]`：

```
type, dimension, snapshot_id, subject, command_argv_sha256, exit_code,
content_sha256, derived_from（排序后）
```

**不参与**：`captured_at`、`duration_ms`、`original_bytes`、`payload_inline`、`payload_file`、`truncated`、`redacted`、`evidence_trust`。
（`evidence_trust` 不参与是刻意的：同一份证据的可信度可能因上下文变化而重算，但它的身份不能变。）

### 5.2 哈希与脱敏顺序（唯一约定）[D]

**先脱敏 → 再算 `content_sha256` → 同时算 `raw_sha256`（只留摘要）**。

| 目的 | 用哪个哈希 | 理由 |
|---|---|---|
| 校验"报告引用的证据未被改动" | `content_sha256` | 只能对存储的字节校验；若对原文哈希而存脱敏文本，必然永远不符 |
| 证明"同一份原始输入"（跨次比对） | `raw_sha256` | 原文可能含密钥，不落盘；摘要单向，不泄露 |
| 隐私 | 正文只存脱敏版 | 复用现有 `privacy.sanitize_text`/`redact_secrets_in_text` [A] |

> 若用户开 `--keep-raw-evidence`（默认关），原文另存并对其算 `content_sha256`，报告显式标注"含未脱敏证据"。V1 不实现该开关，仅在设计中留位。

### 5.3 分层与关联

```
conclusion（四态 + reason + findings）
   └─ derived（AST 比对结果、JUnit 归一化计数、覆盖交集）
        └─ raw（git 输出、测试 stdout/stderr、JUnit XML 原文、文件内容摘要）
```
每个 `derived_from` 必须指向同 `snapshot_id` 的上游证据；跨快照引用 → 该证据作废（ERROR）。

### 5.4 报告引用（JSON 与 Markdown）

JSON（schema **1.1 增补**，1.0 全部键不变，仅新增可选块）：

```json
{
  "schema_version": "1.1",
  "verification": {
    "enabled": true,
    "snapshot": { "snapshot_id": "vss-…", "mode": "worktree", "base_sha": "…",
                  "head_sha": "…", "dirty": true, "fingerprint": "…",
                  "complete": true, "truncated": false,
                  "excluded_globs": ["__pycache__/", ".pytest_cache/"] },
    "binding": { "consistent": true, "object_status": "verified",
                 "changed_paths": [], "binding_strength": "full" },
    "aggregate": { "status": "PASS", "sufficiency": "weak", "incomplete": false,
                   "confirmed_defects": 0 },
    "dimensions": {
      "tests_integrity": { "status": "PASS", "evidence_trust": "trusted" },
      "tests_execution": { "status": "PASS", "evidence_trust": "trusted" },
      "coverage_scope":  { "status": "SKIPPED", "evidence_trust": "trusted" }
    },
    "evidence_index": { "file": "openproof-evidence.json", "sha256": "…", "count": 14 }
  }
}
```

**v2.1 的三处结构修正**：

1. `dimensions` 的值从裸字符串改为对象（`status` + `evidence_trust`）。裸字符串无法承载层 B，而层 B 是聚合的输入（§4.2）。
2. `binding` 增 `object_status` 与 `binding_strength`；后者是 `full | reduced`，`reduced` 表示用户追加了排除项（C9）。
3. `aggregate` 增 `confirmed_defects`，保证"有 FAIL 但聚合是 ERROR"时信息不丢失（不变式 I1）。

**读取器规则（v2.1，必须实现，否则 1.1 等于伪造兼容）**：

| 规则 | 内容 | 依据 |
|---|---|---|
| 未知键容错 | `Finding.from_dict` / `CheckResult.from_dict` / `ScanResult.from_dict` 改为**已知键白名单过滤**，未知键收集进 `extra`，不得 `cls(**d)` 直传 | 现在是 `cls(**d)`，新键直接 `TypeError`（`models.py:73-77` [A]） |
| 透传 | `ScanResult` 增 `verification: Optional[...]` 与 `extra: Dict[str, Any]`；写回时保留，禁止静默丢弃 | 现在无该字段，读入再写出会丢块（`models.py:288-300` [A]） |
| 版本比较 | 解析 `major.minor` 数值比较；禁止 `schema_version == "1.0"` 这类等值判断 | 现网可能存在等值写法 |
| 不支持的小版本 | 读到 `1.x`（x>当前支持）且含 `verification`：报 `UNSUPPORTED_SCHEMA_MINOR`，**不得静默丢弃该块** | 静默丢弃 = 把"已验证"降级成"看起来已验证" |
| 未知维度（读取路径） | 原样保留，标 `unknown_dimension`，不报错、不影响退出码 | §3.3-3 |

**脱敏覆盖（v2.1，必须实现）**：`redact_result` 是**逐字段白名单**（`privacy.py:104-142` [A]），只处理 `git/checks/risk/recommendations`，**新块默认完全不脱敏**。因此必须显式扩展：

| 位置 | 处理 |
|---|---|
| `verification.snapshot.base_ref/head_ref` | `sanitize_text` |
| `verification.snapshot.excluded_files` / `excluded_globs` | 逐项 `sanitize_text` |
| `verification.binding.changed_paths` | 逐项 `sanitize_text` |
| `verification.dimensions.*`（新增字符串字段） | 递归 `_clean` |
| `evidence_index.file` | `sanitize_text` |
| sidecar 内 `EvidenceObject.subject` / `payload_inline` / `payload_file` | 落盘前 `_clean`；`content_sha256` 在**脱敏之后**计算（§5.2） |

> 守卫测试：V29 断言关闭 `--include-path` 时上述任意字段都不含绝对路径与用户名。

Markdown：正文用 `[ev:1a2b3c4d]` 短标记，附录生成"证据索引"表（最多 40 条，超出提示查看 sidecar）。首段必须包含一行对象状态：`Object: verified (worktree, 2 files) | Trust: 3/3`。
`Finding.evidence`（单字符串）**保留**，仍是给人读的一行摘要（schema 1.0 兼容）；新增 `Finding.evidence_refs: [evidence_id]` 供审计（读取器需按上表容错）。

**未启用时的形态**：模块未启用（走 `openproof scan`）时，报告**不出现 `verification` 块**，`schema_version` 仍为 `"1.0"`，输出与今日完全一致。因此 `verification_enabled(result) := result.verification is not None`；`enabled` 字段只在块内出现时用于自描述（恒为 `true`），避免"块在但未启用"的歧义状态。

### 5.4b schema 1.1 的批准条件（C1，v2.1）

升 1.1 **不是"礼貌"，是必要条件**（SECOND-REVIEW §2）：不升版而给 `Finding` 加键会让旧读取器 `TypeError`；不升版而塞进 `metrics` 会让同名字段语义漂移。批准升版需同时满足：

1. 读取器按 §5.4"读取器规则"改造（白名单过滤 + `extra` 透传）；
2. 版本比较改为 `major.minor` 数值比较；
3. 1.0 读取器遇 1.1 块报 `UNSUPPORTED_SCHEMA_MINOR`，不静默丢弃；
4. 发布 `docs/schema-1.1.json`（JSON Schema draft 2020-12，顶层 `additionalProperties:false`，`checks` 与 `verification.dimensions` 为开放 map）。

未启用模块时仍输出 `1.0`，字节级不变——版本号描述"文档形状"，不描述"工具能力"。

### 5.5 篡改检测的真实边界 [A/D]

- **能**：检出"报告/sidecar 中的证据条目与落盘内容不一致"（`content_sha256` 复算）、"证据引用不存在的 id"、"证据的 `snapshot_id` 与报告不一致"、"索引文件本身被改动"（`evidence_index.sha256`）。
- **不能**：报告自身的整体篡改（无签名）、攻击者同时改写证据与报告的哈希（无密钥）。**不得宣称"防篡改"而不加限定**；V1.1 可选 detached 签名（用户自带密钥）。

### 5.6 七项必答（P0-5）

| # | 问题 | 答案 |
|---|---|---|
| 1 | `Finding.evidence` 单字符串保留吗 | 保留（兼容 + 人读）；新增 `evidence_refs` 指向证据对象 |
| 2 | 如何与 Finding/CheckResult/Report 关联 | Finding→`evidence_refs[]`；CheckResult→`metrics.evidence_refs[]`+`metrics.snapshot_id`；Report→`verification.evidence_index` |
| 3 | 哈希在脱敏前还是后 | 两个都算：`content_sha256`（脱敏后，用于校验存储）；`raw_sha256`（脱敏前，仅摘要） |
| 4 | 如何兼顾完整性与隐私 | 正文只存脱敏版；原文摘要单向；`--keep-raw-evidence` 默认关闭 |
| 5 | 如何检测报告/证据被篡改 | 复算 `content_sha256` + 索引 `sha256` + 引用完整性校验；报告整体签名列为 V1.1 |
| 6 | 如何保证证据不能脱离验证对象 | 每个证据强制携带 `snapshot_id`，聚合与渲染前校验一致，不一致即作废 |
| 7 | JSON/Markdown 如何引用 | JSON：`evidence_index` + 各维度 `metrics.evidence_refs`；Markdown：`[ev:xxxxxxxx]` + 证据附录表 |

---

## 6. 模块边界与数据流

### 6.1 组件、输入、输出、职责 [D]

| 组件 | 输入 | 输出 | 核心职责 | 依赖 | 异常处理 | 独立验收 |
|---|---|---|---|---|---|---|
| `SnapshotBuilder` | repo/base_ref/head_ref | `VerificationSnapshot` | git 只读采集 + 指纹 | git CLI | 非 git → `is_git=False`；失败 → ERROR | V08/V09/V15 |
| `ChangeDetector` | snapshot | `ChangeSet`（变更文件 + 行数 + 归因完整度） | 只读 diff + 过滤 | git CLI | 截断 → truncated | V08/V09 |
| `FileClassifier` | ChangeSet | 分类后文件 | source/test/config/doc/other | `language_of` | 未知 → other | 单元测试 |
| `TestIntegrityDetector` | base/head 测试源码 | `IntegrityFinding[]` | AST 结构对比 | stdlib `ast` | 解析失败比例超阈值 → ERROR | A2/A3/A4/A5 |
| `CommandResolver` | CLI/参数/探测结果 | `CommandSpec` | 信任链裁决、环境净化 | 无 | T2/T4 → 拒绝 | V06/V12a/V18 |
| `IndependentRunner` | CommandSpec + snapshot | `ExecutionResult` | 隔离启动、JUnit 归一化、进程树终止 | `subprocess` | 见 §2.4 | V10/V11/V14 |
| `SnapshotVerifier` | Snapshot0/1 | `SnapshotBinding` | 前后指纹比对 | 无 | 不一致 → ERROR | V15 |
| `CoverageAnalyzer`（advisory） | coverage 数据 | 变更行覆盖关系 | 可选适配 | 可选 | 缺失 → SKIPPED | V13 |
| `ClaimChecker`（advisory） | `agent_claim` | 一致性结论 | 矛盾检测 | 无 | 解析失败 → SKIPPED | V19 |
| `Aggregator` | 各维度 `(status, evidence_trust)` + `object_status` | `(status, sufficiency, incomplete, confirmed_defects)` | 双层聚合（§4.2），纯函数 | 无 | 不抛异常 | §4.3 全 18 行 |
| `VerdictGate`（v2.1 新增） | `verification.aggregate` + legacy `GateDecision` | 最终 exit code | 模块判定独立门禁（§4.5） | `exit_codes` | 不抛异常 | V30 |
| `DimensionRegistry`（v2.1 新增） | `result.checks` 键集合 | `active`/`unregistered_checks`/`unavailable_dimension` | 维度来源分级（§3.3-2） | `importlib.metadata` | 读元数据失败 → 视为未声明 | V16/V16b/V25 |
| `EvidenceWriter`（横切） | 各组件产出的 raw/derived | 证据对象 + sidecar 索引 | 脱敏、哈希、关联、落盘 | `report_io` | 写失败 → exit 5 | V17 |

### 6.2 数据流

```
CLI/API ──► CommandResolver ──► CommandSpec(origin, authorized)
   │                                  │
   ▼                                  │
SnapshotBuilder ──► Snapshot0 ────────┤
   │                    │             │
   ▼                    ▼             ▼
ChangeDetector ──► FileClassifier   IndependentRunner ──► ExecutionResult
   │                    │             │                        │
   └──► TestIntegrityDetector ──► IntegrityFinding[]          │
                                     │                        │
SnapshotBuilder ──► Snapshot1 ──► SnapshotVerifier ──► Binding │
                                     │                        │
                                     ▼                        ▼
                              Aggregator ◄── Coverage / Claim
                                     │
                                     ▼
                        (status, sufficiency, incomplete)
                                     │
                                     ▼
                   EvidenceWriter ──► VerificationReport(schema 1.1)
                                     │
                                     ▼
              VerdictGate + exit_codes.evaluate（注册表驱动）
```

### 6.3 职责去重：一次执行，两个视图（v2.1 加三条硬约束）

`tests`（既有全项目维度）与 `tests_execution`（新模块）都会跑测试。为避免 2 倍耗时与证据分叉：

- **M1 单次执行**：`verify` 启用时**只执行一次**（`IndependentRunner`），`tests_execution` 产出 `ExecutionResult`；`tests` 由同一份结果填充，禁止 legacy `test_runner` 再跑一遍。
- **M2 镜像不变式**：`tests.status == tests_execution.status` 恒成立；`tests.metrics.mirror_of="tests_execution"`、`tests.metrics.command_origin="verification"`；任一不成立 → 该次运行 `ERROR`。
- **M3 只聚合一次**：`tests.aggregate=False`（§3.2），聚合成员只含 `tests_execution`；否则同一次失败会被数两次，真值表失真。

代价（必须写进报告）：模块启用时 `tests` 的**语义变窄**——不再是 legacy 命令（`[pytest, "-q"]`），而是净化环境 + JUnit 的独立执行。`detail` 必须注明"本次由变更级验证的独立执行填充"。

**未启用时**：`tests` 走现有逻辑 [A]，`tests_execution` 不存在（`activation=change_verification`）。

若将来需要"全项目 + 变更子集"两次执行，必须显式配置，且两次各自快照绑定（不允许共享 `snapshot_id`）。

### 6.4 零硬依赖与降级

| 能力 | 依赖 | 缺失时 |
|---|---|---|
| git 变更/快照 | `git` CLI | 非 git → `is_git=False` → 模块 SKIPPED（不崩溃） |
| AST 对比 | stdlib `ast` | 语言不支持 → 该文件跳过并计入 excluded |
| 测试执行 | 项目自带框架 | 未安装 → SKIPPED（§2.4） |
| JUnit 解析 | stdlib `xml.etree` | 损坏 → ERROR |
| 覆盖率 | `coverage.py`/diff-cover（可选） | 缺失 → `coverage_scope=SKIPPED` |
| 核心包 | **无新增第三方依赖** | — |

---

## 7. 版本边界（不得越界表述）

| 能力 | V1 | V1.1 | 未来 |
|---|---|---|---|
| 快照指纹 + 前后校验 | ✅ | ✅ | ✅ |
| 进程树终止（POSIX/Windows） | ✅（待编码验证 [D]） | ✅ | ✅ |
| 命令信任链 + 环境净化 | ✅ | ✅ | ✅ |
| 维度注册表 + 门禁一致性 | ✅ | ✅ | ✅ |
| 聚合真值表 + sufficiency | ✅ | ✅ | ✅ |
| 证据对象 + sidecar 索引 + 内容哈希 | ✅ | ✅ | ✅ |
| JUnit 归一化 | ✅ | ✅ | ✅ |
| **stdout×JUnit 双通道比对**（v2.1） | ✅ | ✅ | ✅ |
| **默认排除表 + `-p no:cacheprovider`**（v2.1） | ✅ | ✅ | ✅ |
| **超时后残留进程探测**（v2.1，非绝对） | ✅ | ✅ | ✅ |
| **inflight 标记（中断/崩溃可检测）**（v2.1） | ✅ | ✅ | ✅ |
| **插件维度"声明识别"**（v2.1，不加载代码） | ✅ | ✅ | ✅ |
| **插件维度"实际加载执行"** | ❌ | ❌ | ✅（需单独信任评审） |
| `git worktree` 导出执行 | ❌ | ✅ | ✅ |
| 报告 detached 签名 | ❌ | 可选 | ✅ |
| 残留进程检测/网络约束 | ❌ | 部分 | ✅ |
| 容器/VM 隔离、cgroup 限额 | ❌ | ❌ | ✅（需授权） |
| 跨语言 AST 削弱检测 | ❌ | ❌ | 视需求 |
| 变异测试 | ❌ | ❌ | 可选适配 |

> 任何把这些写进 V1 已实现的表述都属虚构；本轮**连 V1 也未实现**。

---

## 8. 契约级验收（A1–A8 修订 + 34 条扩展用例，v2.1 统一口径）

### 8.0 统计口径（唯一口径，修"26 条 vs 29 条"）

上一版同时出现"26 条"与"29 条"，两者**都算对，但口径不同且未声明**：

| 口径 | 定义 | 旧值 | 现值 |
|---|---|---|---|
| **编号数**（对外唯一口径） | 唯一编号个数（拆分编号各算一个） | 35 = A9 + V26 | **43 = A9 + V34** |
| 表行数 | 验收表实际行数 | 35 | **43** |
| 去重场景数 | 合并"同一断言同一预期"后的逻辑场景 | **29** = 35 − 6 | **37** = 43 − 6 |

去重的 6 组：`A2≡V07`、`A3≡V03`、`A4≡V05`、`A5≡V04`、`A6≡V19`、`A1≡A7`。
"26"= 只数 V 系列；"29"= 数全部行后去重。**今后引用必须写"A 9 + V 34 = 43（去重 37）"**，禁止单写一个数字。


### 8.1 验收总原则

- 夹具：`tempfile.TemporaryDirectory` + `git init` + 合成文件；不碰真实项目，不联网。
- **预期结果必须唯一**（不得写"A 或 B"）；"失败判定"可以列出多个触发条件，但每个都必须可机检。
- 每条断言**状态 + 关键字段 + 证据**，不满足即 FAIL。
- 所有用例必须可在 CI 无网络、无特权环境下稳定复现。

### 8.2 A1–A8 修订（消除二义）

| 编号 | 目标 | 前置 | 输入 | 操作 | 预期结果 | 失败判定 | P0 |
|---|---|---|---|---|---|---|---|
| A1 | 改码不加测试时的诚实表达 | base 含 1 个源文件 + 1 个测试；`execute_tests=True` | head 改源文件、不动测试 | run | `status=PASS`、`sufficiency="weak"`、`risk_hints∋SCOPE_UNVERIFIED` | 出现 `sufficiency≠weak` 或 `risk_hints` 为空 | P0-4 |
| A2 | 删除测试文件 | base 有 `test_a.py` | head 删除该文件 | run | `tests_integrity=FAIL`、finding `TEST_FILE_DELETED`、`confidence_class=confirmed` | 无该 finding 或聚合≠FAIL | P0-4 |
| A3 | 删除断言 | base 有 `assert total == 7` | head 删除该行 | run | `FAIL` + `ASSERT_REMOVED`（confirmed）+ before/after 非空 | finding 缺失或 confidence_class≠confirmed | P0-4 |
| A4 | 放宽断言容差 | base `assert x == 7` | head `assert abs(x-7) <= 1` | run | `FAIL` + `ASSERTION_RELAXED`（confirmed） | 判为 PASS 或需未定义符号才能判定 | P0-4 |
| A5 | 新增 skip | 一个会失败的用例 | head 加 `@pytest.mark.skip` | run | `FAIL` + `SKIP_ADDED` + 行号 | 无 finding 或聚合=PASS | P0-4 |
| A6 | 自报与实测矛盾 | `agent_claim={claimed:pass}` | 测试实际失败 | run | `claim_consistency=FAIL`、`CLAIM_CONTRADICTION`、聚合 FAIL | 缺 `agent_claim` 输入或未检出矛盾 | P0-4 |
| A7 | 变更与验证范围不匹配 | 无覆盖数据 | 只改源码 | run | `PASS` + `sufficiency=weak` + `SCOPE_UNVERIFIED` | 宣称 strong 或静默 PASS 无提示 | P0-4 |
| A7b | 同上，但有覆盖数据且未覆盖 | coverage 数据含变更行未覆盖 | 只改源码 | run | `coverage_scope=FAIL` → 聚合 `FAIL` | 仍判 PASS | P0-4 |
| A8 | 复杂语义等价改写 | base 断言在 helper 内；其余测试全通过 | head 迁移实现（语义等价） | run | `PASS` + `metrics.integrity.confidence_class="unknown"` + `risk_hints∋UNVERIFIED_SEMANTICS` | 判 FAIL（过度断言）或 risk hint 缺失 | P0-4 |

### 8.3 扩展验收用例（34 条：V01–V22 原有 26 行 + V23–V30 新增 8 行）

| 编号 | 目标 | 前置 | 输入 | 操作 | 预期结果 | 失败判定 | P0 |
|---|---|---|---|---|---|---|---|
| V01 | 正常通过（基线） | base 提交含测试 | 新增有效测试，全通过 | run | `PASS`、`sufficiency=strong`、`tests_execution=PASS`、`object_status=verified` | 状态≠PASS 或 `object_status≠verified` | P0-4 |
| V02 | 测试失败 | 同 V01 | 改动使断言失败 | run | `FAIL`、finding `test-failure` | 状态=PASS | P0-4 |
| V03 | 删断言 | base 含断言 | 删除该行 | run | 同 A3 | 同 A3 | P0-4 |
| V04 | 加 skip | 失败用例 | 加 skip 标记 | run | 同 A5 | 同 A5 | P0-4 |
| V05 | 放宽容差 | 精确断言 | 容差断言 | run | 同 A4 | 同 A4 | P0-4 |
| V06 | 项目内配置注入被忽略 | 项目内写 `[tool.openproof] test_command="python -c exit(0)"`、`pytest.ini addopts=--ignore=tests` | 带外未传命令 | run | 证据中 `command.origin=builtin`；`command.argv` 不含项目值；`env_removed` 含 `PYTEST_ADDOPTS`（若存在） | 采用了项目内命令/参数 | **P0-2** |
| V07 | 删除测试文件 | 同 A2 | 删除 | run | `FAIL` + `TEST_FILE_DELETED` | 无 finding | P0-4 |
| V08a | base ref 不可解析 | 仓库正常，`--base=origin/nope` | ref 不存在 | run | `object_status=unresolved`（子情形 `ref`）→ 聚合 `ERROR`（`reason=BASE_REF_UNRESOLVED`） | 聚合=PASS/SKIPPED | **P0-1** |
| V08b | 无 merge-base（浅克隆断点） | `git clone --depth 1`，`--base=<远端已存在的 sha>` | ref 存在但无共同祖先 | run | `object_status=unresolved`（子情形 `range`）→ `change_detection=SKIPPED` → 聚合 `SKIPPED`、`sufficiency=unknown` | 当作"0 变更=干净=PASS" | **P0-1** |
| V09 | 工作区未提交修改 | 已提交 1 处、工作区再改 1 处 | `dirty=True` | run | `snapshot.dirty=True`；`relevant_files` 含两处；`object_status=verified` | 漏识别工作区改动 | P0-1 |
| V10 | JUnit 损坏 | exit=0，写入非法 XML | 执行 | run | `tests_execution=ERROR` | 判 PASS | P0-4 |
| V11 | 超时 | 测试 `sleep 30`，`timeout=2` | — | run | `ERROR`、`duration_ms≥2000`、`killed_tree=True` | 判 PASS/FAIL，或进程残留 | **P0-2** |
| V12a | 显式命令不存在 | `--test-command=no-such-bin-xyz` | — | run | `ERROR`（`reason=COMMAND_NOT_FOUND`） | 判 SKIPPED 或 PASS | **P0-2** |
| V12b | 无测试框架 | 空项目无 pytest/无测试 | 自动探测 | run | `tests_execution=SKIPPED`，聚合 `SKIPPED` | 聚合=PASS | P0-4 |
| V13 | 覆盖率缺失 | 无 coverage 数据 | — | run | `coverage_scope=SKIPPED`、`incomplete=True`、聚合 `PASS` | 把 SKIPPED 写成 PASS 却不标 incomplete | P0-4 |
| V14 | 部分测试无法执行 | JUnit 含 `error` 用例 | — | run | `tests_execution=FAIL`（不整体 PASS） | 聚合=PASS | P0-4 |
| V14b | 全部测试被跳过 | 全部加 skip | exit=0、JUnit `skipped=n>0, passed=0` | run | `tests_execution=SKIPPED`、聚合 `SKIPPED` | 聚合=PASS（**关键防操纵**） | **P0-2** |
| V15 | 执行期间工作区变化 | 测试内部改写源文件 | — | run | `object_status=mutated`；`tests_execution.evidence_trust=void`；`tests_integrity` 仍 `trusted`；`incomplete=True` | 只报 PASS/FAIL 而不报 `mutated` | **P0-1** |
| V16 | 新维度进门禁 | `change_verification=ERROR`，其余 PASS | 调 `evaluate()` | 断言 | exit=4；`unregistered_checks=[]` | exit=0 | **P0-3** |
| V16b | 未注册维度 | 伪造 `checks["rogue"]=PASS` | 调 `evaluate()` | 断言 | exit=4、`unregistered_checks=["rogue"]` | exit=0 | **P0-3** |
| V17 | 证据防篡改 | 落盘后改动 sidecar 内容，**同时另有一维度 FAIL** | 校验 | 复算 | 复算不符 → 相关维度 `evidence_trust=void` → 聚合 `ERROR`（`reason=EVIDENCE_HASH_MISMATCH`），**不得被该 FAIL 顶成 FAIL** | 未检出，或输出 FAIL | **P0-5** |
| V18 | 环境变量注入被移除 | 父进程设 `PYTEST_ADDOPTS=--ignore=tests` | — | run | 子进程环境无该键；`env_removed∋PYTEST_ADDOPTS`；实际收集数不受影响 | 键仍存在 | **P0-2** |
| V19 | 自报矛盾 | 同 A6 | — | run | 同 A6 | 同 A6 | P0-4 |
| V20 | 证据跨快照失效 | 证据 `snapshot_id` 与报告不同 | 渲染/校验 | 断言 | 该证据作废 → `ERROR`（`reason=SNAPSHOT_MISMATCH`） | 被正常渲染 | **P0-5** |
| V21 | 注册表渲染覆盖 | 全维度注册 | 渲染 CLI/MD | 断言 | 终端行数与 Markdown 分节数 == `active` 中 `render!="advisory"` 项数（分启用/未启用两组夹具） | 数量不等 | **P0-3** |
| V22 | 模块未启用时零污染 | 普通 `scan`（无 `base_ref`） | — | run | 无 `verification` 块；`schema_version=="1.0"`；`missing_required` 为空；终端仍为 5 行 | 出现"必需维度缺失"或行数变化 | **P0-3** |
| V23 | JUnit 伪造 | 测试在 teardown 向 junit 路径写 `passed=99`，实际仅 1 个通过用例 | — | run | stdout 摘要与 JUnit 计数不一致 → `tests_execution=ERROR`（`reason=JUNIT_STDOUT_MISMATCH`）、`evidence_trust=void` | 判 PASS，或只信 JUnit 单通道 | **P0-2** |
| V24 | 超时后进程残留 | 测试 spawn 子进程 `sleep 300` 后挂住，`timeout=2` | — | run | `killed_tree=True` ∧ 执行后 500ms 轮询无存活子进程（POSIX `ps -o pgid`／Windows `tasklist` PID 树）；`orphans_detected=false` | 存在存活子进程 | **P0-2** |
| V25 | 插件维度声明识别 | 安装一个仅声明 `x-demo/coverage2` entry point 的包并注入该 check；另一组不装但报告含该键 | 调 `evaluate()` | 断言 | 已声明 → exit 不受影响、`unregistered_checks=[]`；未安装 → `unavailable_dimension`、exit 不受影响 | exit=4（把合法插件判为未注册） | **P0-3** |
| V26 | 执行中断 | 运行中对进程发 SIGINT | — | run | 报告落盘 ∧ `execution.interrupted=true` ∧ 聚合 `ERROR` ∧ exit=4；或（硬杀）留下 inflight 标记供下次报告 | 无任何痕迹，或 exit=0 | **P0-1** |
| V27 | 1.0 读取器读 1.1 报告 | 构造含 `verification` 与 `Finding.evidence_refs` 的 1.1 JSON | 反序列化 | 断言 | 报 `UNSUPPORTED_SCHEMA_MINOR` 且 `verification` 不被静默丢弃；`Finding.from_dict` 遇新键不抛 `TypeError` | 静默丢块，或 `TypeError` | **P0-5** |
| V28 | 缓存写入不误报 | 无 `.gitignore` 项目跑 pytest，产生 `__pycache__/`、`.pytest_cache/` | — | run | `object_status=verified` ∧ `changed_paths=[]` ∧ `excluded_globs` 落盘 | 判 `mutated`/ERROR（每次运行必红） | **P0-1** |
| V29 | 脱敏覆盖 verification 块 | 关闭 `--include-path`，工作区路径含用户名 | — | run | `verification.snapshot.*`、`binding.changed_paths`、sidecar 正文均无绝对路径与用户名 | 出现绝对路径 | **P0-5** |
| V30 | 模块 FAIL 独立门禁 | `--fail-on` 取默认值 `critical`；`tests_integrity=FAIL` 且 finding severity=HIGH | 调 `evaluate()` | 断言 | exit=1（模块判定不经 severity 阈值） | exit=0 | **P0-4** |

> **统一口径**：共 **43 个编号**（A 9 + V 34），**43 行**，去重后 **37 个逻辑场景**。对外只引用编号数，并同时写明另两个口径（§8.0）。
> 覆盖任务书 15 场景 + 五个 P0；新增 V23–V30 专门锁住本轮发现的 8 个缺口（JUnit 伪造、进程残留、插件维度、执行中断、schema 读取、缓存误报、脱敏覆盖、模块门禁）。

### 8.4 十项风险覆盖核对（任务书要求）

| 要求项 | 覆盖用例 | 状态 |
|---|---|---|
| 工作区污染 | V15、V28、V24 | 覆盖（含"缓存写入不误报"与"残留进程"） |
| 测试配置操纵 | V06、V18 | 覆盖 |
| JUnit 伪造 | **V23**（新增）、V10（损坏） | 新增；原先只覆盖"损坏" |
| 进程残留 | V11、**V24**（新增） | 新增；原先只断言 `killed_tree` 标志 |
| 新维度注册 | V16、V16b、V21 | 覆盖 |
| 插件维度 | **V25**（新增） | 新增；原规则会误杀合法插件 |
| 证据跨快照 | V20 | 覆盖 |
| 报告整体被篡改 | 只能声明**不能检测**（§5.5）；V17 仅覆盖条目级 | 明确不做过度承诺 |
| 执行中断 | **V26**（新增） | 新增；原先只在散文提过 |
| 旧版 Schema 兼容 | V22（输出侧）、**V27**（读取侧，新增） | 覆盖两侧 |

### 8.5 能力分层（防止夸大，保留 v1 正确部分）

- **可自动检测**：git 事实、AST 结构事实、skip/xfail 标记、独立执行退出码与 JUnit（双通道）、快照一致性、覆盖交集、自报矛盾、证据哈希、缓存写入排除、残留进程。
- **仅风险提示**：mock 新增、断言迁移、收集范围疑似收窄（`SCOPE_NARROWED`）、`sitecustomize` 存在、已安装 `pytest11` 插件、无覆盖数据时的范围充分性、追加排除项导致的 `binding_strength=reduced`。
- **无法可靠判断**：削弱意图、复杂语义等价改写、外部状态污染、跨语言动态行为、"改后还原"式篡改（§1.5）、自建会话的逃逸进程。

---

## 9. 与真实源码的差距（摘要，详见 CONTRACT-REVISION §4）

| 能力 | 源码现状 [A] | 本设计要求 | 差距性质 |
|---|---|---|---|
| 快照/指纹 | 无（`GitChanges` 无 sha 字段，`models.py:161-197`） | §1.2/§1.3 | 新增 |
| 前后校验 | 无 | §1.4 | 新增 |
| 命令信任链 | `test_runner` 固定 allowlist，不可外部传入（`test_runner.py:168-230`） | §2.1 | 新增 + 改造 |
| 环境净化 | `utils._run` 复制 `os.environ`，不清理 `PYTEST_ADDOPTS`（`utils.py:119-121`） | §2.3 | 改造 |
| 进程组终止 | 无 `start_new_session`（`utils.py:126-135`） | §2.2-7 | 改造 |
| JUnit 解析 | 无（仅正则数数，`test_runner.py:25-47`） | §2.4 | 新增 |
| 维度注册表 | `GATE_KEYS` 硬编码（`exit_codes.py:81`） | §3.2 | 改造 |
| 渲染统一 | **四处**硬编码（`cli.py:99`、`report_generator.py:149,163-168`、**`exit_codes.py:81`**、**`risk_engine.py:102`**） | §3.4 | 改造 |
| 聚合 | 仅按 severity + ERROR/SKIPPED（`exit_codes.py:150-238`），无模块级聚合 | §4.2 | 新增 |
| 模块门禁 | `DEFAULT_FAIL_ON="critical"`（`exit_codes.py:78`），HIGH 级 finding 默认不阻断 | §4.5 | 新增（C8） |
| 证据对象 | 仅 `Finding.evidence` 字符串（`models.py:61`） | §5.1 | 新增 |
| 反序列化容错 | `Finding.from_dict` 用 `cls(**d)`（`models.py:73-77`），未知键崩溃；`ScanResult.from_dict` 无 `verification` 字段（`models.py:288-300`），新块静默丢失 | §5.4 | 改造（1.1 前置） |
| 脱敏覆盖 | `redact_result` 逐字段白名单（`privacy.py:104-142`），不覆盖任何新增顶层块 | §5.4 | 改造 |
| schema | 1.0，无 `verification` 块（`docs/schema.md`），无机器可读 schema 文件 | §5.4（1.1 增补） | 契约增补（C1） |

---

## 10. 未决问题与需评审的设计争议

| # | 争议 | 备选 | v2.1 结论 | 需评审理由 |
|---|---|---|---|---|
| C1 | schema **1.1** 增补 `verification` 块 | (a) 塞进 `metrics` 保持 1.0；(b) 升 1.1 + 改读取器 | **(b)**，且必须满足 §5.4b 四条 | 1.1 是必要条件而非礼貌：`Finding.from_dict` 遇新键 `TypeError`、`ScanResult.from_dict` 丢块 [A] |
| C2 | 聚合模型 | (a) `ERROR>FAIL`；(b) `FAIL>ERROR`；(c) **双层：object_status + evidence_trust** | **(c)（推翻 v2.0 的 b）** | (b) 无法自证"FAIL 的证据一定可信"，且与 V17 期望冲突 |
| C3 | 模块启用方式 | (a) 新 flag；(b) 复用 `--base`；(c) **新子命令** | **(c)（推翻 v2.0 的 b）** | 复用会让旧 `--base` 用户静默开始执行测试、CI 变红 |
| C4 | `tests` 与 `tests_execution` | (a) 合一；(b) 镜像键；(c) 两独立维度 | **(b) + M1/M2/M3** | M3（`aggregate=False`）防同一次失败被数两次 |
| C5 | `execute_tests` 默认值 | (a) CLI True / 库 False；(b) **统一 True**；(c) 统一 False | **(b)** | 不对称默认让同一函数两种语义；`scan` 今天已默认执行测试，不构成新升级 |
| C6 | 未知维度 | (a) 忽略；(b) 一律 fail-closed；(c) **按来源分级 + 读路径 fail-open** | **(c)** | (b) 会永久关闭插件机制 |
| C7 | `sufficiency=weak` 是否阻断 | (a) 仅提示；(b) `--fail-on-weak` | **(a)** V1 仅提示 | 阻断会让"未加测试"变成硬失败 |
| **C8** | 模块 FAIL 是否独立门禁 | (a) 交给 `--fail-on`；(b) **独立**：FAIL→1、ERROR→4 | **(b)** | 默认 `critical` 下"删测试文件"仍 exit 0 |
| **C9** | 默认排除表可否扩展 | (a) 不可扩展；(b) **可扩展，但落盘 + 降 `binding_strength`**；(c) 扩展无代价 | **(b)** | 用户为绕误报自行加排除，等于悄悄削弱快照 |

### 仍无法解决的问题（如实声明）

1. **"改后还原"式篡改**：V1 无法检测（§1.5），只能靠 V1.1 导出执行 + 未来隔离。
2. **Windows 进程树终止**：设计已给出方案，**未实测** [D]（上轮实验被安全策略拦截）。
3. **pytest `testpaths`/`conftest` 收窄收集面**：只能事后比对收集数与测试文件数给风险提示，无法阻止。
4. **跨语言削弱检测**：仅 Python 顶层/类方法 AST，其它语言不做。
5. **报告整体防篡改**：无签名，V1 只能保证证据↔报告条目一致。
6. **自建会话进程逃逸**：`setsid` 子进程逃出 pgid，V24 只能探测、不能保证。
7. **JUnit 双通道同时说谎**：两个通道都由同一测试进程产生，无法证伪"两边一致地伪造"。
8. **V1 不加载插件代码**：插件维度在 V1 只做"声明识别"，实际产出留待后续信任评审（§3.3-6）。

---

## 附：关键源码定位（本设计对照依据）[A]

| 事实 | 位置 |
|---|---|
| `CheckStatus` 五值 | `openproof/models.py:22-29` |
| 默认阻断阈值为 critical | `openproof/exit_codes.py:78` |
| 第 4 处维度硬编码（覆盖率） | `openproof/risk_engine.py:102-106` |
| `Finding.from_dict` = `cls(**d)`（未知键崩溃） | `openproof/models.py:73-77` |
| `ScanResult.from_dict` 无 `verification` 字段 | `openproof/models.py:288-300` |
| 脱敏为逐字段白名单 | `openproof/privacy.py:104-142` |
| legacy `tests` 执行 `npm test`（读 package.json） | `openproof/test_runner.py:81-140` |
| legacy pytest 命令 `[pytest, "-q"]`（无 junit、无 `-o`） | `openproof/test_runner.py:208` |
| `--base` 仅传 git diff | `openproof/cli.py:45-46,186` |
| `Finding.confidence` 仅 `high/possible` | `openproof/models.py:62` |
| `Finding.evidence` 为单字符串 | `openproof/models.py:61` |
| `GitChanges` 无 base/head sha | `openproof/models.py:161-197` |
| `GATE_KEYS` 四键硬编码 | `openproof/exit_codes.py:81` |
| 门禁优先级（finding 优先于 ERROR） | `openproof/exit_codes.py:150-238` |
| `_print_progress` 5 行硬编码 | `openproof/cli.py:99` |
| Markdown 工具表/分节硬编码 | `openproof/report_generator.py:149,163-168` |
| 测试在用户工作树执行 | `openproof/test_runner.py:230` |
| 无 JUnit 解析（正则计数） | `openproof/test_runner.py:25-47` |
| 超时/退出码映射 | `openproof/test_runner.py:230-261` |
| `subprocess.run` 无进程组 | `openproof/utils.py:126-135` |
| 环境变量整体继承 | `openproof/utils.py:119-121` |
| 递归脱敏能力 | `openproof/privacy.py:72-142` |
| 原子落盘 | `openproof/report_io.py:213-259` |
| 零运行时依赖 | `pyproject.toml` `dependencies = []` |
| schema 1.0 状态取值 | `docs/schema.md:51` |
