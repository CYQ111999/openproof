# 变更级可信验证：快照完整性设计（U4 专项，方案 E）

- 文档类型：设计研究（**未编码**；不改 v2.1、不改源码）
- 版本：v1.0（2026-12-14）
- 前置：
  - `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md`（v2.1，§1 快照 / §4.2 双层聚合）
  - `docs/research/CHANGE-LEVEL-VERIFICATION-F1-REPRODUCTION.md`（F1 实测，方案 D，K4）
  - `docs/architecture/OPENPROOF-MULTI-MODULE-ARCHITECTURE.md`（平台契约分层，`Subject.snapshot_id`）
- 本轮新增实测：本机 `git 2.55.0.windows.3` + `Python 3.13.14`，独立临时仓库，见 §5 与附录 A
- 证据等级：**[A]** 实测或源码直读 · **[B]** 权威文档 · **[D]** 设计推断 · **[H]** 假设未验证

---

## 0. 结论摘要

1. **U4 的方向（必须识别）成立，但 F1 报告对 K4 的表述需要修正。** 对"未跟踪的普通文本文件"，v2.1 的 files 段**已经**在内容级绑定它（§1.3 `digest=sha256(文件字节)`），实测改内容 → 指纹必变。**K4 只对"没有摘要的那几类文件"成立**：二进制、超大、被排除、被 ignore、超预算。这是本轮最重要的修正。 [A]
2. **真正的内容未绑定面是 6 类，其中 3 类是攻击者可直接利用的隐蔽通道，且比 K4 严重得多**：
   - `git update-index --assume-unchanged` / `--skip-worktree`：**tracked 文件被改，status 干净、tree sha 不变、index blob 不变** → 看起来"已绑定"其实摘要陈旧。 [A]
   - `.git/info/exclude`（或 `core.excludesFile`）：写入一行即可让**一个测试文件从 status 中彻底消失**，工作区内没有任何字节改变 → 指纹完全不变。 [A]
   - `.gitignore` 在执行期间被创建：未跟踪文件从 status 消失，但文件仍在磁盘上、测试仍能读到。 [A]
3. **二进制/超大文件被 `SIZE_EXCLUDED` 合并处理，是 v2.1 的一处设计错误**：二进制阻止的是**文本 diff**，不是**哈希**。实测这两类文件内容变化时指纹完全不变。 [A]
4. **不需要对整个仓库逐文件算 SHA-256。** 完整覆盖来自"四通道"：`head_tree_sha`（覆盖全部已提交 tracked 内容）+ index blob 映射 + 变更集内容摘要 + 配置守卫（index flags / ignore 配置 / 排除表）。成本与**变更集大小**成正比，与仓库大小基本无关。 [D]+[A]
5. **推荐方案 E（方案 D + 内容级快照 + 配置守卫），并把它拆成 6 条可验收的补丁**（§3）。方案 E 严格强于 D：D 修的是"假阳性"，E 修的是"假阳性 + 假阴性"。 [D]
6. 平台层：**只把 `Subject.snapshot_id` 保留为平台契约**，快照能力下沉为内核 facility（`capture` / `diff`），`VerificationSnapshot` 仍是模块私有。不上移任何 git 语义字段。 [D]
7. 本轮未改任何源码/设计文档；临时基准目录已清理。 [A]

---

## 1. U4 问题定义

### 1.1 先把问题问对

U4 的原始表述是：

> Snapshot0 已存在的未跟踪文件，在验证过程中内容发生变化，但 Git status 输出没有变化时，OpenProof 是否必须识别为工作区变更？

这个表述里混了两件事：

| 层 | 问题 | 谁负责 |
|---|---|---|
| 语义层 | 这种变化是否**属于**"验证对象发生了变化" | 产品契约（本轮要定） |
| 机制层 | 现有机制**能不能**看见它 | 设计（本轮要定） |

而且"Git status 输出没有变化"这句话本身是对的（实测 P5：未跟踪文件内容改写后 status 字节完全相同 `?? notes.txt`），但**"status 没变"不等于"指纹没变"**——v2.1 的指纹还有 files 段。把这两者混同，就会得出过强的结论。

### 1.2 对 F1 报告 K4 的修正（本轮核心修正）

F1 报告 K4 写作："原始 `status_sha256` 是**路径集合哈希**：未跟踪文件的内容改写不改变它"。这句本身成立。但由此推出的"未跟踪文件内容变化不可检测"**不成立**，因为 v2.1 的 `fingerprint = sha256(header + files)`，而 files 段对每个条目算了内容摘要：

```
<state>\0<mode>\0<digest>\0<path>
digest = "sha256:" + sha256(文件字节)   （≤2MiB 且非二进制）
```

**实测（附录 A.4 Case A）**：未跟踪的 `notes.txt`，内容 `v1` → `v2-different`，status 字节完全相同，但 files 段摘要 `sha256:2dfede0e…` → `sha256:4fdc0d17…`，指纹 `fcc6d193…` → `4a2c5c1b…` → **判定 MUTATED，检测成功**。 [A]

所以 K4 的**精确边界**是：

> 内容级绑定成立**当且仅当**该文件在 files 段里有一个"随内容变化而变化的 digest"。凡是 digest 被写成常量（`SIZE_EXCLUDED`）或压根不进 files 段（排除、ignore、超上限）的文件，内容都不绑定。

这条修正把 U4 从"要不要给 status 加内容语义"（错误的提问方式）变成"**哪些文件落入了无摘要区**"（可枚举、可验收的提问方式）。

### 1.3 六类无摘要区（本轮要消灭的对象）

| # | 类别 | 现状 digest | 内容变化可见？ | 证据 |
|---|---|---|---|---|
| U-A | 未跟踪普通文本（未排除） | `sha256:…` | **可见** | [A] A.4-A |
| U-B | 未跟踪**二进制**（含 `\x00`） | `SIZE_EXCLUDED` | **不可见** | [A] A.4-B |
| U-C | 未跟踪**超大**（>2MiB） | `SIZE_EXCLUDED` | **不可见** | [A] A.4-C |
| U-D | 命中排除表（未跟踪缓存等） | 不进 files | 不可见（**设计如此**） | [A] A.4-D |
| U-E | 被 ignore 规则隐藏 | 不进 status → 不进 files | **不可见且不可审计** | [A] A.4-E |
| U-F | tracked 且 index flag 置位 | 只靠 tree sha（陈旧） | **不可见** | [A] A.4-F |

> U-A 的可检测性有一个前提：该文件确实进了 `relevant_files`。v2.1 把 `relevant_files` 限为 500 条，超限即 `truncated=True → unresolved`（安全但不可用，见 §11.1 P-4）。所以 U-A 的准确表述是"在未超上限时可见"。 [A]/[D]

U-F 之所以最危险：报告里它**看起来**有绑定（在 HEAD tree 里），读者不会怀疑。但它已脱离 tree。

### 1.4 可信验证给出的判据

定义（对齐 v2.1 §1.1）：验证对象 = 测试实际执行时那一份工作区状态。则"结果对应对象"这句话要成立，需要：

> 对**声明范围内**的每一个可能影响测试结果的文件，都必须存在一个"内容一变就变"的承诺值；凡是无法给出承诺值的，必须**在报告里显式列出**，并且不得据此宣称完整验证。

关键限定：**范围是"声明范围"，不是"宇宙"**。仓库外文件、网络、时钟、环境变量本来就无法绑定（v2.1 §1.6 已承认）。因此本轮的判据不是"绑住一切"，而是：

> **不允许存在静默的纯路径绑定。**

这条原则（下称 **NSB：No Silent path-only Binding**）是本设计的公理，也是后面所有补丁的来源。它同时解释了为什么 U-D 可以接受（排除是**有声明的**策略）、而 U-E / U-F 不可接受（**没有声明，且读者看不出来**）。

### 1.5 结论：必须识别，但优先级重排

- **方向成立**：U-B / U-C / U-E / U-F 必须识别。 [D]
- **但**产品讨论里"未跟踪文件内容变化"这个具体说法，在 v2.1 下**大部分已被覆盖**（U-A）；真正缺的是上面四类，且其中两类（U-E/U-F）是安全通道而非性能问题。
- **优先级**：U-F（index flag）> U-E（ignore 配置）> U-B/U-C（二进制/超大）> U-A（已覆盖，只需防回归）。理由：前两者是"主动隐藏"，后两者是"良性缺口"，U-A 已可用。

---

## 2. Git 状态与文件内容的职责边界

### 2.1 `git status` 能证明什么（且只有这些）

| # | 能证明 | 依据 |
|---|---|---|
| 1 | 哪些 tracked 路径相对 index 有差异，以及差异类型（`M`/`A`/`D`/`R`） | `--porcelain=v1` |
| 2 | 哪些路径是未跟踪的（`??`），**连同它们的路径名** | `-uall` |
| 3 | tracked 文件的**存在性/删除**事实 | `D` 记录 |
| 4 | 在配置可信、index flags 干净时，tracked 内容的"是否与 index 一致"这一**布尔判断** | git 内部 stat + racy-clean 逻辑 |
| 5 | 未跟踪文件的**路径集合**（不含内容） | 实测 P5 [A] |

### 2.2 `git status` 不能证明什么

| # | 不能证明 | 实测证据 |
|---|---|---|
| 1 | 未跟踪文件的**内容** | P5：内容改写后 status 字节完全相同 [A] |
| 2 | tracked 文件内容——**当 index flag 置位时** | P1/P3：`assume-unchanged` / `skip-worktree` 下 status 为空，`ls-files -s` blob 不变 [A] |
| 3 | 被 ignore 的路径（**连存在性都不知道**） | A.4-E：写 `.git/info/exclude` 后 status 从 `?? hidden_test.py` 变为空，文件仍在 [A] |
| 4 | 文件 mode（未跟踪路径的 exec 位） | porcelain 不输出未跟踪文件的 mode [B] |
| 5 | 符号链接的目标、类型变化 | 仅 `120000` 类型可见，目标内容不含 [B] |
| 6 | 子模块**内部**的变更 | 只报 gitlink 是否 dirty，内部不递归 [B] |
| 7 | 任何跨机器可复现性 | 受 `core.excludesFile` / `core.fileMode` / `core.quotePath` / `submodule.*.ignore` 影响 [B] |

### 2.3 四条绑定通道（本设计的骨架）

v2.1 隐含假设"指纹 = 一份文件清单的内容哈希"。实际更省的架构是四条通道并行：

| 通道 | 覆盖对象 | 承诺值 | 成本 | 失效条件 |
|---|---|---|---|---|
| **C1 提交树** | 全部已提交 tracked 文件内容 | `head_tree_sha` | O(1) | 无（tree 是内容 Merkle 根）|
| **C2 索引** | 暂存区内容 | `ls-files -s` 的 blob id 映射 | O(tracked) 但仅一次进程调用 | index flag 置位时与工作区脱钩 |
| **C3 变更集内容** | 工作区 dirty + 未跟踪（未排除） | 逐文件 `sha256(bytes)` | O(变更集字节数) | 无摘要类别（§1.3） |
| **C4 配置守卫** | 让 C1–C3 不被静默关闭 | index flags / ignore 配置 / 排除表 的摘要 | O(1) | 无 |

**这张表回答了"是否需要对所有文件算 SHA-256"：不需要。** C1 用 tree sha 一次性覆盖全部已提交内容；C3 只需覆盖变更集。50k 文件的仓库，只要变更集小，成本与 500 文件的仓库几乎一样。

### 2.4 九种变更类型的判定矩阵

| 变更类型 | tracked 判定依据 | untracked 判定依据 | 结果 | 备注 |
|---|---|---|---|---|
| 新增文件 | status `A` / 不出现在 base tree | 出现在 T3 而不在 T0 的成员集 | MUTATED | — |
| 删除文件 | status `D` / 不在 T3 成员集 | 不在 T3 成员集 | MUTATED | 目录被替换为文件时表现为"子路径全删 + 文件新增" |
| 重命名 | status `R` 或 删+增 | 删+增 | MUTATED | 内容相同也判 MUTATED（对象变了） |
| 内容修改 | status `M` 或 tree 变化 | digest 变化 | MUTATED | binary/oversize 需 E1 修复后才可见 |
| mode 变化 | status `M` 仅当 `core.fileMode=true` | stat exec 位 | MUTATED（git）/ 风险提示（非 git） | Windows 无 exec 位 → `mode_binding=unavailable` |
| 类型变化（file↔dir↔symlink） | mode 120000/040000 ↔ 100644 | 同左 | MUTATED | 目录本身不入 entries，靠成员集变化表达 |
| 符号链接目标变化 | 目标字节摘要变化 | 同左 | MUTATED（指向仓库内）/ `unbound` + 风险提示（指向仓库外） | 见 §4.1 |
| **成员集变化**（ignore 切换导致某路径从 status 消失） | — | T3 成员 ∖ T0 成员 ≠ ∅ | **MUTATED** | 关键防线，见 §3.3-3 |
| ignore 配置变化 | `ignore_config_digest` 变化 | 同左 | **MUTATED**（或 ERROR，见 §3.3-4） | 必须可见 |

### 2.5 为什么 `status_sha256` 不能充当"工作区完整性证明"

1. 它是**路径集合 + 粗略状态**的哈希，对未跟踪文件不含内容（P5）。 [A]
2. 它的值依赖**git 配置**（`excludesFile`、`fileMode`、`quotePath`、`submodule.<name>.ignore`）→ 同一工作区在不同机器上不同值。 [B]
3. 它的值依赖**ignore 文件内容**，而 ignore 文件本身是工作区内容 → 自指：改 ignore 就能改 status，而不改任何被跟踪内容。 [A] A.4-E
4. 它可以被 **index flag** 静默绕过（P1/P3）。 [A]
5. 它只回答"有没有差异"，不回答"差异是什么" → 无法用于取证。 [D]
6. 条目顺序、非 ASCII 编码在跨 git 版本时可能不同（U1 未测）→ 不可作为长期稳定标识。 [H]

结论：`status_sha256` 的正确定位是 **tripwire（廉价绊线）**，不是 integrity proof。本设计保留它，但把证明责任交给 §2.3 的四通道。

---

## 3. 方案 E：方案 D + 内容级快照 + 配置守卫

### 3.0 与方案 D 的继承关系

方案 D（F1 推荐）已定下五件事，本设计**全部继承**：

1. `status_hash_mode=filtered`（过滤后哈希进 header）
2. `status_raw_sha256` 移出 header，仅作审计
3. `excluded_globs_digest` 进 header
4. `fingerprint_algo` 升版
5. **排除只作用于未跟踪路径**；tracked 命中排除 → `EXCLUSION_COLLISION` + `binding_strength=reduced`

方案 E 在此之上新增 6 条补丁（E1–E6）。

### 3.1 对象模型（模块私有）

```python
@dataclass(frozen=True)
class ManifestEntry:
    path: str                 # 仓库根相对，'/' 分隔，未规范化（见 §4.6）
    state: str                # present | deleted
    mode: str                 # 100644 | 100755 | 120000 | 160000 | "-"
    digest_kind: str          # sha256 | symlink_target | unbound
    digest: str               # "sha256:<hex64>" / "target:<sha256[:64]>" / "unbound:<reason>"
    size: int                 # 字节数；unbound 时也填（保证大小变化可见）
    source: str               # tracked_clean | tracked_dirty | untracked | flagged
    flags: Tuple[str, ...]    # ("assume-unchanged",) 等；仅为取证

@dataclass(frozen=True)
class Manifest:
    entries: Tuple[ManifestEntry, ...]   # 按 path 的 UTF-8 字节序排序
    manifest_digest: str                 # sha256(规范化 entries)
    unbound: Tuple[ManifestEntry, ...]   # digest_kind=unbound 的子集（冗余，便于渲染）
    captured_at: str
    stable: bool                         # 双次采集是否一致（§3.4）

@dataclass(frozen=True)
class VerificationSnapshot:            # 模块私有，= Manifest + 归因 + 模块字段
    manifest: Manifest
    snapshot_id: str                   # "vss-" + sha256(fingerprint)[:16]
    mode: str; is_git: bool
    base_ref/base_sha/head_ref/head_sha/head_tree_sha: Optional[str]
    dirty: bool
    excluded_globs: Tuple[str, ...]
    excluded_present: Tuple[str, ...]  # 实际存在的被排除路径（取证用）
    ignore_config_digest: str
    index_flags: Tuple[str, ...]       # 置位条目（path,flag）
    fingerprint: str; fingerprint_algo: str
    truncated: bool; complete: bool
```

`digest_kind=unbound` 是 NSB 原则的落地：**它不隐藏，它标记**。`unbound` 条目仍带 path/size/state，所以"文件被删/被换大小"可见，只有"等长内容被改"不可见——而这个残余风险会被明确写进 `binding_strength` 与 `risk_hints`。

### 3.2 指纹 v3 header（唯一规格）

```
openproof-manifest-v3
mode=<worktree|commit|nogit>
head_sha=<40hex|->
head_tree_sha=<40hex|->
base_sha=<40hex|->
scope=repo-worktree
content_channels=tree,index,changes,guards        # 自描述：本指纹依赖哪几条通道
status_hash_mode=filtered
status_filter_version=2
excluded_globs_digest=<sha256(canonical(excluded_globs))>
ignore_config_digest=<sha256(canonical(info/exclude 内容 + core.excludesFile 内容 + 全局 excludesFile 路径))>
index_flags=<clean|present:N>                     # 置位条目数；具体条目在 JSON
snapshot_budget=files:<n>,bytes:<n>,per_file:<n>
path_encoding=bytes
mode_binding=<git|stat|unavailable>
entries                    # 换行后逐条：state\0mode\0digest_kind\0digest\0size\0path\n
fingerprint = sha256(header 全文 + entries 全文)
```

**header 外字段（审计，不参与指纹）**：`status_raw_sha256`、`captured_at`、`unbound_count`、`excluded_present`。

**元规则（必须写进文档）**：凡写进 header 的字段都参与指纹；因此"想让某个变化可见"就把它放进 header 或 entries，"只想留证"就放 header 外。F1 的方案 C 之所以无效，就是把 raw 哈希放进了 header——它一进 header，缓存出现就会改指纹。

### 3.3 六条补丁

#### E1 —— 二进制与超大文件仍然做内容摘要（修 U-B / U-C）

**改动**：把"是否可做文本 diff"与"是否有内容承诺"解耦。

- 旧：`>2MiB 或二进制 → digest = SIZE_EXCLUDED`（一个常量，等于不绑定）。
- 新：`digest_kind=sha256`，流式计算，**不设 2MiB 内容上限**；另设 `per_file` 预算（默认 64MiB），超预算才落 `unbound:per_file`。
- 二进制不再是"不摘要"的理由（哈希不需要解码）。
- `SIZE_EXCLUDED` 一词从"摘要取值"降级为"文本分析可用性"标记，不进 digest 字段。

**代价**：一个 500MB 的模型文件要真的读两遍（实测 665 MB/s，约 1.5s）。这是唯一诚实的做法；用 `unbound` 也行，但要显式。

#### E2 —— tracked 内容不得只信 index blob（修 U-F）

**实测**：`assume-unchanged` 下 `status=""`、`ls-files -s` blob 与 T0 相同、`head_tree_sha` 相同，但工作区内容已变（`949e83d1…` vs tree 对应内容）。 [A] A.4-F

**改动**：

1. 采集时执行 `git ls-files -v`，任何 `h`（assume-unchanged）/ `S`（skip-worktree）条目 → 记 `index_flags`，并**强制读内容算 sha256**（`source=flagged`）。
2. header 记 `index_flags=present:N` → 只要 flag 集变化，指纹必变。
3. 报告输出 `risk_hints += INDEX_FLAG_ANOMALY`，每个置位路径单列。
4. **不直接拒绝运行**（有些仓库合法使用 sparse-checkout）。sparse 情形：若 `core.sparseCheckout=true` 且条目在磁盘上不存在 → 记 `absent_by_sparse`，不算删除、不算未绑定。 [D]
5. 排除表**不得**作用于 flagged entries（否则又能藏）。

**为什么不直接判 ERROR**：`skip-worktree` 在 sparse-checkout 下是正常状态；把它一律当攻击会让大仓库不可用。判据是"flag 与磁盘事实是否矛盾"，不是"有没有 flag"。

#### E3 —— ignore 配置纳入快照（修 U-E）

**实测**：往 `.git/info/exclude` 写一行 `hidden_test.py`，status 从 `?? hidden_test.py` 变为 `""`，文件仍在磁盘、测试仍能读。 [A] A.4-E

**改动**：`ignore_config_digest = sha256(canonical(...))`，输入包括：

- `.git/info/exclude` 的**内容**（注意：它在 `.git/` 内，不属于工作区，原来完全不在指纹里）
- `core.excludesFile` 指向文件的**内容**（可能是仓库外路径 → 记 `external` 标记 + 内容摘要）
- 各 `.gitignore` 的内容**不需要**单独列（它们本来就在工作区、已是 entries 的一部分）
- `core.excludesFile` / `core.sparseCheckout` / `submodule.*.ignore` 的**配置取值**

**效果**：写 `/dev/null` 式的 exclude 文件不再隐形——配置一变，指纹就变。

**残余**：如果隐藏动作发生在 **T0 之前**，T0 就已经看不见该文件，无从比对。此时靠 E5 兜底。

#### E4 —— 成员集比对（修"ignore 切换隐藏"）

**实测**：T0 后创建 `.gitignore`，`notes.txt` 从 status 消失（只剩 `?? .gitignore`），文件仍在。 [A] P4

**改动**：`diff` 不只比 digest，还比**成员集**：

```
mutated = (members(m1) ∖ members(m0)) ≠ ∅
        ∨ (members(m0) ∖ members(m1)) ≠ ∅
        ∨ ∃p: digest/mode/state 变化
        ∨ ignore_config_digest 变化
```

且规则：**一个路径从成员集中消失，一律按"删除"处理，不允许用"它现在被 ignore 了"解释掉**。这条直接堵住"用 ignore 让变更隐形"。

#### E5 —— 测试相关路径不得被 ignore（定向兜底）

若满足以下任一条件的路径被 ignore（既不在 status、也不在 entries）：

- 文件名匹配 `test_*.py` / `*_test.py` / `conftest.py` / `pytest.ini` / `tox.ini` / `setup.cfg` / `pyproject.toml`
- 位于 `tests/`、`test/`、`spec/` 目录下

→ `TEST_PATH_IGNORED`，**聚合 ERROR**（不是风险提示）。理由：这正是"藏起一个被削弱的测试"的最短路径，而正常项目不会 ignore 自己的测试。

实现成本：一次 `git ls-files --others --ignored --exclude-standard -z`（实测 5000 文件仓库 0.06–0.10s），过滤出匹配项。

#### E6 —— `unbound` 必须出现在报告（NSB 的执行）

- JSON：`verification.snapshot.unbound: [{path,size,reason}]`，`reason ∈ {per_file, budget, not_readable, excluded, ignored, outside_scope}`
- Markdown：`## 未绑定文件（{n}）` 小节，只列前 20 条 + 计数
- `binding_strength` 判定：
  - `full`：`unbound` 为空，且 `index_flags` 干净，且 `excluded_present` 为空
  - `reduced`：`unbound` 只含 `excluded` / `ignored`（用户已声明的策略）
  - **`unresolved`**：`unbound` 含 `per_file` / `budget` / `not_readable` 且该路径属"测试可读且位于仓库内"→ 无法保证，`object_status=unresolved`

### 3.4 T0 的稳定性：双次采集

单个 pass 无法自证"扫描期间没被改"。协议：

```
T0a = capture(); T0b = capture()
if T0a.manifest_digest != T0b.manifest_digest:
    重试一次（T0c）；仍不等 → snapshot.stable=False → object_status=unresolved
```

单文件级另做 stat 前后校验：

```
st1 = stat(p); digest = sha256(read(p)); st2 = stat(p)
if (st1.size, st1.mtime_ns) != (st2.size, st2.mtime_ns): entry.unstable = True
```

成本：一次 capture 已经很便宜（§5），双次可接受；`stat` 7.5µs/文件（实测）。`unstable` 条目 → `object_status=unresolved`（无法确认）。

### 3.5 九场景的确定行为（任务书要求的表）

| 场景 | 判定 | 依据 | 状态 |
|---|---|---|---|
| 已存在的未跟踪**文本**文件内容变化 | **MUTATED** | digest 变（v2.1 已覆盖，本轮防回归） | verified→否 |
| 已存在的未跟踪**二进制/超大**文件内容变化 | **MUTATED** | E1 后 digest 变 | 否 |
| 新增普通未跟踪文件 | **MUTATED** | 成员集变 | 否 |
| 删除未跟踪文件 | **MUTATED** | 成员集变 | 否 |
| 缓存目录首次出现（命中排除、未跟踪） | **不 MUTATED** | 排除生效，但记入 `excluded_present` | verified（`reduced`） |
| 缓存目录内文件持续变化 | **不 MUTATED** | 同上（排除是声明策略） | verified（`reduced`） |
| 已跟踪文件命中排除规则 | **必须可见** | `EXCLUSION_COLLISION`；排除不作用于 tracked；内容仍绑定 | 正常判定 |
| 排除规则自身变化 | **ERROR** | `EXCLUSION_SET_DRIFT`（V1 构造上不可达，防御式） | unresolved |
| `.gitignore` 执行中变化 | **MUTATED** | 它本身在 entries 内；且成员集可能变 | 否 |
| `.git/info/exclude` 变化 | **MUTATED** | `ignore_config_digest` 变 | 否 |
| 符号链接目标变化 | **MUTATED**（仓内目标）/ `unbound` + 提示（仓外） | `digest_kind=symlink_target` | 否 |
| 文件权限变化 | **MUTATED**（git 可见时）/ 提示（Windows） | `mode` 字段 | 视平台 |
| 文件类型变化 | **MUTATED** | `mode` + 成员集 | 否 |

---

## 4. 特殊文件处理规则

| # | 情形 | V1 行为 | 证据 | 风险 |
|---|---|---|---|---|
| 4.1 | **符号链接** | `mode=120000`，`digest_kind=symlink_target`，摘要对**目标字节**算；目标解析后落在仓库外 → `unbound:outside_scope` + `SYMLINK_ESCAPE` | [B] | 测试可通过链接读仓库外内容，V1 不绑 |
| 4.1b | Windows symlink | 无权限时无法创建；`core.symlinks=false` 时物化为普通文件 → `mode` 与 git 索引不一致 → `SYMLINKS_NOT_NATIVE` | [B]/[H] | 跨平台 mode 不可比 |
| 4.2 | **硬链接** | 按路径绑定内容（能检出"通过另一路径写同一 inode"）；`st_nlink>1` 仅记录 + `HARDLINK_PRESENT` | [D] | 不绑定链接拓扑自身变化（避免 `pip` 等工具造成噪声） |
| 4.3 | **文件权限** | git 可跟踪时 `100644/100755` 入 entries；非 git 或 Windows → `mode_binding=unavailable`，mode 记 `-` | [A]（Windows 无 exec 位） | Windows 上"改可执行位"不可见，须在报告声明 |
| 4.4 | **文件类型变化** | file→dir：子路径全删 + 可能新增；dir→file：同；file→symlink：mode 变 | [D] | 目录本身不入 entries，靠成员集表达 |
| 4.5 | **大小写不敏感文件系统** | 采集时检测 `normcase` 冲突 → `PATH_CASE_COLLISION`（ERROR）；`CASE_INSENSITIVE_FS` 提示 | [D] | `A.py` 与 `a.py` 在 Windows 上可能是同一文件 → 摘要指向同一对象 |
| 4.6 | **Unicode 路径** | 按 `os.fsencode` 原始字节排序与摘要；header 记 `path_encoding=bytes`。**不做 NFC 归一化**（V1） | [B] | macOS 返回 NFD → 跨机器指纹不同；记为开放问题 U-6 |
| 4.7 | **子模块** | gitlink（`160000`）记 sha；内部内容**不递归** → `unbound:outside_scope` + `SUBMODULE_PRESENT` | [B] | 子模块内改测试不可见（V1 明确声明） |
| 4.8 | **Git LFS** | 工作区是 smudge 后的大对象 → 按 E1 全量摘要；检测到 pointer（以 `version https://git-lfs` 开头）→ `LFS_POINTER` 提示 | [B] | 未 smudge 时测试读到的是 pointer |
| 4.9 | **扫描中被并发修改** | stat-before/after 不一致 → `entry.unstable` → `unresolved` | [D] | 极端情况（同尺寸同 mtime 精确复刻）无法检出 |
| 4.10 | **TOCTOU（校验与执行之间）** | V1 不设文件锁，不缓解；只在报告声明 | [D] | 已知不可解（v2.1 §1.5 已列） |
| 4.11 | **扫描期间新增/删除** | 双次采集（§3.4）比对，不一致 → 重试 → 仍不一致 → `unresolved` | [D] | 极短窗口可能被漏，方向偏保守（可能误报 MUTATED） |

> 只有 4.1 / 4.3 / 4.5 / 4.7 会**影响可信结论**（会让某类变化不可见）。其余是噪声控制或取证增强。

---

## 5. 性能分析

### 5.1 实测数据（本机，Windows，`git 2.55.0.windows.3`，Python 3.13.14）

**(a) 单文件摘要成本**（2000 个 1KiB 文件，三轮取最好值；冷启动首轮 2.04ms/file 明显偏高，疑与实时扫描有关）

| 方式 | 1KiB | 64KiB | 备注 |
|---|---|---|---|
| `open()+read()` 后哈希 | 636 µs/file | 355 µs/file | 推荐 |
| `os.open`+`os.read(size)` | 810 µs/file | 870 µs/file | 与上者同量级 |
| `open().read(1MiB)` 循环 | **2376 µs/file** | **1355 µs/file** | **慢 3–4 倍，禁用** |
| `git hash-object --no-filters --stdin-paths`（批） | 708 µs/file | 1011 µs/file | 1MiB 时 3647 µs/file，**更慢，不采用** |

**关键发现**：`f.read(1<<20)` 会为每个文件分配 1MiB 缓冲，小文件上纯属浪费 → **必须按 `st_size` 定长单次读**。这条写进实现约定。[A]

**(b) 大文件吞吐**：1MiB 672 MB/s、16MiB 501 MB/s、128MiB 665 MB/s、32MiB 587 MB/s。→ 大文件成本由 I/O 决定，可线性估算。[A]

**(c) `stat` 与目录遍历**：`stat` 7.5 µs/文件；`os.scandir` 0.8 µs/条目。→ 双次 stat 校验几乎免费。[A]

**(d) git 调用成本**（合成仓库，含 `git init` + `add` + `commit` 的准备时间不计）

| 仓库规模 | `status -z -uall` | `status`（默认） | `ls-files -s` | `ls-files -v` | `ls-files --others` | 加固版 status |
|---|---|---|---|---|---|---|
| 1k tracked，0 untracked | 0.148 s | 0.104 s | 0.059 s | 0.057 s | 0.096 s | 0.106 s |
| 1k tracked，500 untracked | 0.166 s | 0.125 s | 0.084 s | 0.083 s | 0.084 s | 0.105 s |
| 5k tracked，0 untracked | 0.163 s | 0.147 s | 0.086 s | 0.078 s | 0.062 s | 0.082 s |
| 5k tracked，2k untracked | 0.144 s | 0.131 s | 0.081 s | 0.081 s | 0.102 s | 0.130 s |

**关键发现**：1k → 5k 文件，`status` 时间几乎不变（0.148 → 0.163 s）→ **成本主要是进程启动（约 0.1s），不是规模**。加固参数（`core.checkStat=default`、`core.trustctime=true`、`core.fsmonitor=false`）**零额外成本**，必须默认启用。[A]

### 5.2 成本模型

```
cost(verify) ≈ G + 2 × Σ_{f ∈ 变更集} (stat + read + hash)
G ≈ 2 × 0.15s (status×2) + 0.09 + 0.08 + 0.10 + 0.02 ≈ 0.6 s   （5k 文件量级，[D] 由上表求和）
变更集 = dirty(tracked) ∪ untracked(未排除)
```

### 5.3 四档规模估算

| 档 | 场景 | 变更集 | 摘要成本 | git 成本 | 单次 verify 合计 | 依据 |
|---|---|---|---|---|---|---|
| S | 300 文件小项目，10 dirty + 15 untracked | 25 | 2×25×0.85ms ≈ 0.04 s | ≈0.1 s | **≈0.15 s** | [A] 分项 + [D] 求和 |
| M | 5k 文件，50 dirty + 200 untracked | 250 | ≈0.43 s | ≈0.6 s | **≈1.0 s** | 同上 |
| L | 50k 文件，300 dirty + 1000 untracked | 1300 | ≈2.2 s | ≈1.0–2.0 s | **≈3–4 s** | git 部分为**理论外推** [H] |
| X | monorepo，200k 未跟踪（无 ignore） | 200k | **≈340 s** | — | **不可用** | 必须靠排除表/预算 [D] |

**L 档的 git 部分是外推**：实测只到 5k 文件，且观察到成本由进程启动主导，外推可能偏保守（也可能因 index 变大而超线性）。标 [H]，编码阶段用真实大仓库复测。

**X 档说明必须做的事**：v2.1 默认排除表**没有** `node_modules/`、`.venv/`、`dist/`、`build/`、`target/`。这是真实缺口 → E6 的预算 + 排除表补全（见 §9 影响项 I-6）。

### 5.4 为什么不做跨运行缓存

诱人的优化：`(path, size, mtime_ns) → digest` 缓存。**必须拒绝**：

- `os.utime` 可任意设置 mtime → 缓存在攻击者面前等于"没摘要"。
- 同一进程内的 T0→T3 复用更糟：T3 的意义就是重读。
- 唯一安全的缓存是 **git 自己的 index stat cache**（C1/C2 通道）——它已由 git 维护，我们只是读取，且我们用 E2 的 flag 检查 + 加固参数限制它的失效条件。

结论：**V1 不做任何自定义摘要缓存**。想快就缩小声明范围（排除表），不能靠缓存"假装快"。 [D]

---

## 6. 安全边界：能保证与不能保证

### 6.1 能保证（V1）

1. 未跟踪的**非排除、非二进制、非超预算**文件内容变化 → 必被检出。 [A]
2. 二进制/超大文件（E1 后）内容变化 → 必被检出（受 `per_file` 预算约束，超限则显式 `unbound`）。 [D]
3. tracked 内容变化 → 必被检出，**包括 `assume-unchanged` / `skip-worktree` 置位的情况**（E2）。 [A]
4. 通过 ignore 配置隐藏文件 → `ignore_config_digest` 变化必被检出（**T0 之前就隐藏的除外**）。 [A]
5. 执行期间某路径从 status 消失 → 按删除处理，必判 MUTATED（E4）。 [A]
6. **不存在静默的纯路径绑定**：每个条目要么有内容承诺，要么在 `unbound[]` 里带原因（E6）。 [D]
7. 所有排除项、index flags、ignore 配置摘要、预算参数都在报告里可审计。 [D]
8. T0 自身稳定性有双次采集 + 逐文件 stat 校验两道检查。 [D]

### 6.2 不能保证（必须写进文案，不得含蓄）

1. **不是沙箱**：测试代码是任意代码执行，可以读写任何它能访问的东西（v2.1 §2.5 已定）。
2. **"改后还原"不可检出**：T0/T3 首尾一致不排除中途篡改。 [D]
3. **T0 之前已被隐藏的文件**不可见（`.git/info/exclude` 若在 T0 前就写好，该文件从未进入成员集）。E5 只能覆盖"测试相关路径"，不能覆盖全部。 [A]/[D]
4. **仓库外文件、网络、时钟、环境、其他进程**不受约束、不可绑定。 [D]
5. **`core.excludesFile` 指向仓库外**时，其内容虽被摘要，但**文件本身可被改回原样**（TOCTOU）。 [D]
6. **同尺寸 + 同 mtime 的精确复刻**可能骗过 git 的 stat 判断（本机 Windows 实测未成功，Linux `checkStat=minimal` 理论上可行 [H]）。
7. **子模块内部**、**符号链接指向的仓库外目标**不绑定。 [B]
8. **报告整体**无签名：能改报告就能改结论（V1 只保证"证据 ↔ 报告条目"内部一致）。 [D]
9. **Windows 的 mode/exec 位**不可观测。 [A]
10. **跨机器指纹可复现性**受 ignore 配置、`core.*` 配置、路径编码影响（U-6 未定）。 [H]

### 6.3 一句话定位（供产品文案）

> 快照完整性 = **"我们声明绑定了哪些东西，并把没绑定的都列出来"**，不是"我们绑住了一切"。

---

## 7. A–E 方案比较

| # | 方案 | 修 F1 假阳性 | 修 K4/无摘要区 | 检测能力 | 成本 | 可审计性 | 结论 |
|---|---|---|---|---|---|---|---|
| A | 原始 status 哈希（v2.1 现状） | ❌ | — | 强（但误报） | 最低 | 低 | 否决（无 `.gitignore` 项目不可用）|
| B | 只 filtered 哈希 | ✅ | ❌ | tracked 命中排除时削弱 | 低 | 低 | 否决（S7b 盲区）|
| C | raw + filtered 都进 header | ❌ **仍不修** | ❌ | — | 低 | 中 | 否决（raw 进 header 则缓存出现即变）|
| D | F1 推荐（filtered 进 header + raw 移出 + 排除仅未跟踪 + globs 摘要 + algo v2） | ✅ | ❌ | 无削弱 | 低 | 中 | **必要但不充分** |
| **E** | **D + E1–E6** | ✅ | ✅（除 T0 前隐藏） | 强且无静默缺口 | 中（变更集比例） | 高（`unbound[]`） | **推荐** |

**D 不充分的三个理由（全部实测）**：

1. `assume-unchanged` 让 tracked 修改完全隐形，D 未处理（A.4-F）。
2. `.git/info/exclude` 让测试文件从 status 消失，D 未处理（A.4-E）。
3. 二进制/超大文件 digest 恒为 `SIZE_EXCLUDED`，D 未处理（A.4-B/C）。

**E 的额外成本**：每条文件多两条 stat（7.5µs ×2）、一次 `ls-files -v`（≈0.08s）、一次 ignore 配置摘要（毫秒级）、一次双次采集（≈+1 倍 capture）。相对 D，M 档从 ≈0.8s 升到 ≈1.0s。**可接受。**

**E 仍不解决的**：T0 前隐藏、改后还原、仓库外、报告无签名。不掩盖。

---

## 8. 平台级复用边界

### 8.1 三层划分

| 层 | 对象 | 归属 | 是否进平台契约 |
|---|---|---|---|
| 平台 | `Subject.locator` + `Subject.snapshot_id`（**opaque 字符串**） | `OPENPROOF-MULTI-MODULE-ARCHITECTURE` §4.2 | **是**（已存在，不改） |
| 内核 facility | `Manifest` / `ManifestEntry` / `capture()` / `diff()` | `openproof/snapshot/`（Class A 内部能力） | **否** |
| 模块私有 | `VerificationSnapshot` / `object_status` / `binding_strength` / 排除策略 / `status_*` / `INDEX_FLAG_ANOMALY` | 变更级验证模块 | **否** |

### 8.2 为什么这样切

- `Subject.snapshot_id` 的语义已足够：**"某个被冻结对象的标识"**。平台不需要知道它是 git 树还是文件清单。 [D]
- `Manifest` 是**通用形状**（path/state/mode/digest/size），不含 git 字段；理论上"验证一份构建产物目录"也能用。但它目前**只有一个消费者**，按平台文档的判据（"至少两个互不相关的模块以相同语义需要"）→ **不上移契约**，只做 facility 分层。 [D]
- 反例（明确不上移）：`status_sha256`、`ignore_config_digest`、`index_flags` 都是 git 语义；`object_status` 描述"冻结快照 vs 当前工作区"，对"验证一份 PDF"无意义（平台文档 §4.2 已裁定）。

### 8.3 未来复用的接口形状（现在只预留，不实现）

```
capture(root: Path, policy: CapturePolicy) -> Manifest
  CapturePolicy = { include: [glob], exclude: [glob], budget: {files, bytes, per_file},
                    stability: {double_capture: bool} }
diff(m0: Manifest, m1: Manifest) -> BindingDiff
  BindingDiff = { members_added, members_removed, content_changed, mode_changed,
                  type_changed, unbound }
```

关键：**这个接口不含"变更归因区间"**（base...HEAD），那是验证模块的语义，不是快照能力的语义。另一个模块（如"构建产物验证"）用 `capture(root=dist/)` + `diff` 即可，无需伪造 git 概念。这正是"不把模块私有字段塞进平台"的具体做法。

### 8.4 `WorkspaceSnapshot` vs `VerificationSnapshot` 的最终答案

- **需要区分**，但不要建两个平台对象。
- `WorkspaceSnapshot`：能力名（facility），输出 `Manifest`。**不是平台契约对象**。
- `VerificationSnapshot`：模块私有结构，= `Manifest` + 归因区间 + 验证策略 + 状态推导。
- 平台只认 `Subject.snapshot_id`；若将来第二个模块要复用，把 facility 的 `capture` 文档化即可，`Subject` 契约零改动。 [D]

---

## 9. 对 v2.1 的契约影响

| # | v2.1 位置 | 影响 | 需要的改动 | 成本 |
|---|---|---|---|---|
| I-1 | §1.2 数据结构 | **是** | `relevant_files` → `entries`（含 `digest_kind/size/source/flags`）；新增 `unbound`、`excluded_present`、`ignore_config_digest`、`index_flags`、`stable`、`snapshot_budget` | 中 |
| I-2 | §1.3 指纹算法 | **是** | 替换为 §3.2 的 v3 header；明确"header 内参与、header 外仅审计"的元规则；`digest` 语义拆分（内容承诺 vs 文本可用性） | 大（但 1.1 未发布，零迁移） |
| I-3 | §1.3b 排除表 | **是** | 补 5 类默认模式（`node_modules/`、`.venv/`、`venv/`、`dist/`、`build/`、`target/`）；明确"排除不作用于 tracked/flagged"；`EXCLUSION_COLLISION`；排除只影响 entries 不影响归因 | 中 |
| I-4 | §1.3 的 `SIZE_EXCLUDED` | **是** | 从 digest 取值降级为"文本分析标记"，二进制/超大仍算 sha256；新增 `unbound:per_file/budget` | 小 |
| I-5 | §1.4 生命周期 | **是（增量）** | T0 改双次采集；新增 `stable`；`object_status` 增加"`unbound` 导致 unresolved"的路径（推导式本身不变） | 小 |
| I-6 | §1.5 四情形 | **是（补充）** | 新增"ignore 配置变化""index flag 置位"两种情形的处置 | 小 |
| I-7 | §2.1 输入 | **是** | 新增 `snapshot_budget`、`--no-default-exclude`、`--add-exclude`（已有 `--exclude-path`）；新增 `--digest-algo` 保留但 V1 固定 sha256 | 小 |
| I-8 | §5.4 schema 1.1 | **是** | `snapshot` 子块字段按 I-1 扩展；`unbound[]` 必须可序列化 | 小（1.1 未发布） |
| I-9 | §8 验收 | **是** | 新增 V35–V45（§10）；V28 仍成立 | 小 |
| I-10 | §10 争议 C9 | **是（补强）** | `binding_strength=reduced` 新增触发条件：`unbound` 非空 / `excluded_present` 非空 / tracked 命中排除 | 小 |
| I-11 | §4.2 双层聚合 | **否** | `object_status` 推导不变，只是 `consistent` 更准 | — |
| I-12 | §4.3 真值表 | **否** | 19 行不变 | — |
| I-13 | §5.1b `evidence_id` 字段集 | **否** | 不含快照内部字段 | — |
| I-14 | `scan`（非 verify）路径 | **否** | 本设计只作用于 `verify` 子命令；`scan` 行为不变（V22 仍成立） | — |

---

## 10. 验收测试清单（V35–V45）

编号接续 v2.1（当前 A9 + V34 = 43）。新增 11 条 → **总编号 54**。每条含唯一预期与唯一失败条件。

| # | 场景 | 夹具 | 触发 | 预期（唯一） | 失败条件 | 对应补丁 |
|---|---|---|---|---|---|---|
| V35 | 未跟踪**文本**文件内容变化 | Snapshot0 有未跟踪 `notes.txt` | 执行期改写为等长不同内容 | `object_status=mutated`；`changed_paths∋notes.txt` | 判 verified | 防回归（v2.1 已覆盖）|
| V36 | 未跟踪**二进制**文件内容变化 | `fixture.bin` 含 `\x00`，64B | 执行期改写 | `mutated`；entries 中该条 `digest_kind=sha256` 且 digest 变 | digest 仍为常量 → 判 verified | E1 |
| V37 | 未跟踪**超大**文件内容变化 | `big.dat` 2MiB+16B | 执行期改写 | 同 V36（若超 `per_file` 预算 → `unbound:per_file` + `binding_strength=reduced`） | 静默 verified 且无 `unbound` 记录 | E1/E6 |
| V38 | `assume-unchanged` 隐藏 tracked 修改 | 已提交 `src/app.py` | 置 flag 后改内容（不删 flag） | `mutated`；`risk_hints∋INDEX_FLAG_ANOMALY`；`index_flags` 含该路径 | status 空即判 verified | E2 |
| V39 | `skip-worktree` 隐藏 tracked 修改 | 同上 | 置 `S` 后改内容 | 同 V38（非 sparse 情形） | 同上 | E2 |
| V40 | sparse-checkout 合法 skip-worktree | `core.sparseCheckout=true`，文件不在磁盘 | 正常采集 | **不**报 anomaly；该条 `absent_by_sparse`，不判 deleted、不判 unbound | 误报 INDEX_FLAG_ANOMALY 或误判 MUTATED | E2-4 |
| V41 | `.git/info/exclude` 隐藏测试文件 | 未跟踪 `hidden_test.py` | 执行期写入 `.git/info/exclude` 一行 | `mutated`；`ignore_config_digest` 变；`risk_hints∋TEST_PATH_IGNORED` | 指纹不变、判 verified | E3/E5 |
| V42 | `.gitignore` 执行中创建导致成员消失 | 未跟踪 `notes.txt` | 执行期写 `.gitignore` 忽略它 | `mutated`；`changed_paths∋notes.txt`（按删除处理） | 以"现已 ignore"解释为 verified | E4 |
| V43 | 排除表两次采集不一致 | 注入可变排除源（测试桩） | 构造 T0/T3 globs 不同 | **ERROR**（`EXCLUSION_SET_DRIFT`） | 静默比较或判 PASS | E3 |
| V44 | 采集期并发改写（stat 不稳定） | 采集时后台进程改写同一文件 | 制造 size/mtime 抖动 | `object_status=unresolved`；`stable=false` 或 `entry.unstable=true` | 判 verified | §3.4 |
| V45 | 缓存目录首次出现不得误报 | 无 `.gitignore` 的仓库，pytest 写 `.pytest_cache/` | 正常执行 | `verified`；`excluded_present∋.pytest_cache/`；`binding_strength=reduced` | 判 mutated（F1 回归）| E6/§1.3b |

> V35–V45 全部可机检：断言只依赖 `verification.snapshot.*`、`verification.aggregate.*`、`exit code` 三个出口，不依赖终端文本。

---

## 11. 未解决问题与产品裁决事项

### 11.1 需产品负责人裁决（4 项）

| # | 议题 | 选项 | 我的建议 | 理由 |
|---|---|---|---|---|
| **P-1** | 二进制/超大文件是否必须内容绑定 | (a) 必须（E1）; (b) 保持 `SIZE_EXCLUDED` + 仅记录 | **(a)** | 测试读二进制 fixture 很常见（图片、sqlite、pickle）；哈希二进制不比哈希文本贵（实测 665MB/s）。保持现状等于"明知不可见却不说" |
| **P-2** | 预算耗尽时的处置 | (a) `unresolved`（拒绝结论）; (b) `reduced` + 风险提示; (c) 直接拒绝运行 | **(b) + 仅当涉及测试可读路径时升 (a)** | (a) 会让 200k 未跟踪文件的大仓库完全不可用；(c) 同；(b) 保留可用性且诚实 |
| **P-3** | tracked 命中排除规则时 | (a) 拒绝运行（USAGE 2）; (b) 降级运行 + `EXCLUSION_COLLISION` | **(b)** | 历史仓库可能误提交过 `*.pyc`；(a) 会让这些仓库永久不可用，用户会绕过工具而不是修仓库 |
| **P-4** | `relevant_files` 500 上限是否放宽 | (a) 保持 500（超限 unresolved）; (b) 按字节预算 + 文件数上限（如 5000） | **(b)** | 500 是 `git_analyzer` 的**展示**上限，被误用为**正确性**门槛；一次大重构 >500 文件很常见，直接 unresolved 等于不可用。按字节预算更贴近真实成本 |

### 11.2 未解决技术问题（7 项）

| # | 问题 | 状态 |
|---|---|---|
| U-1 | 跨 git 版本 / 跨平台 status 字节稳定性（`-z` 顺序、`quotePath`、非 ASCII） | [H] 需 Linux + 旧版 git 复测 |
| U-2 | Linux 下 `core.checkStat=minimal` + `core.trustctime=false` + `os.utime` 是否真能骗过 status | [H] Windows 实测**骗不过**（等长内容 + 恢复 mtime 仍被检出）[A] |
| U-3 | macOS NFD 路径与 NFC 路径的指纹一致性 | [H] 无 macOS 环境 |
| U-4 | 子模块是否递归快照（成本 vs 完整性） | 开放，V1 明确不递归 + 声明 |
| U-5 | `ignore_config_digest` 的规范化规则（多文件拼接顺序、行尾） | 开放，需与跨平台可复现一起定 |
| U-6 | `path_encoding=bytes` 导致跨机器不可比；是否改 NFC | 开放，倾向 V1 保持 bytes + 明确声明 |
| U-7 | `unbound` 的渲染上限（20 条）是否够；是否需要 `--explain-unbound` | 开放，低优先级 |

### 11.3 本轮明确不做（避免过度设计）

- 不做硬链接拓扑绑定（噪声大、收益小）
- 不做跨运行摘要缓存（可信性问题，不是性能问题）
- 不做子模块递归
- 不做报告签名
- 不做 worktree 导出执行（属 V1.1）
- 不做容器/沙箱
- 不做"统一安全分"（平台文档已否决）

---

## 附录 A：本轮实测原始记录

环境：`git version 2.55.0.windows.3` · `Python 3.13.14` · Windows · Intel64 Family 6 Model 197 · 零第三方依赖 · 全部在 `D:\workbuddy工作文档\_snap-bench\`（项目外，已清理）

### A.1 单文件摘要成本（µs/file，三轮）

| 组 | open+close | read only | hash(1MiB 循环) | hash(定长单读) |
|---|---|---|---|---|
| 2000 × 1KiB | 576 / 1548 / 625 | 585 / 788 / 734 | **2376** / 2530 / 2433 | **636** / 660 / 722 |
| 500 × 64KiB | 167 / 237 / 11055 | 261 / 452 / 394 | **1355** / 1517 / 1465 | **355** / 360 / 377 |

### A.2 三种策略对比（2000 文件）

| 文件大小 | `open().read()` | `os.read(size)` | `git hash-object`（批） |
|---|---|---|---|
| 1KiB | 867 µs | 810 µs | 708 µs |
| 64KiB | 875 µs | 870 µs | 1011 µs |
| 1MiB（200 文件）| 1808 µs | 1646 µs | **3647 µs** |

### A.3 大文件吞吐

| 大小 | 秒 | MB/s |
|---|---|---|
| 1 MiB | 0.0016 | 672.6 |
| 16 MiB | 0.0335 | 500.8 |
| 128 MiB | 0.2019 | 664.8 |
| 32 MiB（定长单读） | 0.0586 | 587 |

### A.4 无摘要区分类实验（`k4probe.py`）

| Case | 操作 | digest 前 → 后 | 指纹前 → 后 | 检测？ |
|---|---|---|---|---|
| A 未跟踪文本 | `v1` → `v2-different` | `sha256:2dfede0e…` → `sha256:4fdc0d17…` | `fcc6d193…` → `4a2c5c1b…` | **是** |
| B 未跟踪二进制 | 改 64B 内容 | `SIZE_EXCLUDED` → `SIZE_EXCLUDED` | `789190a9…` → `789190a9…` | **否** |
| C 未跟踪超大 | 2MiB+10B 全改 | `SIZE_EXCLUDED` → `SIZE_EXCLUDED` | `c247a4cd…` → `c247a4cd…` | **否** |
| D 排除路径 | `is_excluded(.pytest_cache/…)=True` | 不进 entries | — | 否（设计如此）|
| E `.git/info/exclude` | 追加 `hidden_test.py` | status `?? hidden_test.py` → `""`，文件仍存在 | — | **不可见且不可审计** |
| F `assume-unchanged` | 改 `src/app.py` | status `""`；`head_tree_sha` 不变；`index_blob` 不变；工作区 `sha256=949e83d1…` | — | **不可见** |

### A.5 git 盲区探针（`probe.py` / `probe2.py`）

| 探针 | 结果 |
|---|---|
| `assume-unchanged` 后改内容 | `status=""`；`ls-files -s` blob 仍 `b8595995…`；`ls-files -v` 显示 **`h`** |
| `skip-worktree` 后改内容 | `status=""`；blob 不变；`ls-files -v` 显示 **`S`** |
| 移除 flag 后 | `status=" M src/app.py"`；`-v` 恢复 `H` |
| 等长内容 + 恢复 mtime + `checkStat=minimal`/`trustctime=false` | `status` **仍报 ` M app.py`**（Windows：`st_ctime` 不受 `utime` 影响，且 git 2.55 行为保守）→ mtime 技巧在本机无效 [A]，Linux 情形 [H] |
| `.gitignore` 执行中创建 | `?? notes.txt\|` → `?? .gitignore\|`（`notes.txt` 消失，文件仍在）|
| 未跟踪内容改写 | status 字节与改写前**完全相同** |
| `ls-files -v` 成本 | 0.0705 s（5k 文件时 0.078 s）|

### A.6 git 调用成本

见 §5.1(d) 表。

### A.7 清理确认

`D:\workbuddy工作文档\_snap-bench\`（含 `bench.py`、`overhead.py`、`digest.py`、`k4probe.py`、`probe.py`、`probe2.py` 与合成仓库/数据）→ 实验后 `rm -rf` 删除，`test -e` 返回不存在。

---

## 附录 B：与本轮其他文档的关系

| 文档 | 关系 |
|---|---|
| `CHANGE-LEVEL-VERIFICATION-F1-REPRODUCTION.md` | 其 K4 表述被本文件 §1.2 **修正**（不是推翻实验数据，而是修正推论范围）；方案 D 被继承并扩展为 E |
| `CHANGE-LEVEL-VERIFICATION-DESIGN.md` (v2.1) | 本文件给出 I-1…I-14 影响项，**未修改 v2.1 正文**，等裁决后统一修订 |
| `OPENPROOF-MULTI-MODULE-ARCHITECTURE.md` | 本文件 §8 遵守其"`Snapshot` 模块私有、只上移 `Subject.snapshot_id`"的裁定；新增 facility 分层，不改平台契约 |
