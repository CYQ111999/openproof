# F1 复现报告：排除表与 `status_sha256` 是否存在算法矛盾

- 文档类型：独立验证（**不是编码任务**）
- 验证日期：2026-12-14
- 验证对象：`docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md` v2.1 §1.3 指纹算法、§1.3b 排除表、§4.2 聚合
- 证据等级定义：[A] 实测；[B] 官方一手；[D] 文本推断；[H] 未验证假设
- 结论摘要：**F1 成立**（针对 v2.1 所定义的算法，实测证据 [A]）；但**当前源码尚未实现该算法，因此今天不存在实害**（[A]，grep 为空）。一旦按 §1.3 原文实现，第一天就会踩中。

---

## 0. 三个必须分开的对象（先分清，否则结论会被误读）

| 层 | 是什么 | 本报告的地位 | 证据 |
|---|---|---|---|
| **(a) 设计文档定义** | v2.1 §1.3 写明 `status_sha256 = sha256(git status … 的**原始字节**)`，且它是 `fingerprint` 的 header 组成部分；§1.3b 规则 1 写明"排除表**只影响指纹**与 `mutated_paths` 的计算" | 矛盾就出在这一层 | [D] 文本内证 + 本报告 [A] 实测复现 |
| **(b) 当前源码实际行为** | `grep -rn "status_sha256\|fingerprint\|snapshot_id\|excluded_globs" openproof/ tests/` → **仅命中 `baseline.py` 的无关"行指纹"**。`git_analyzer.py:92` 只调用了同一条 `git status` 命令来构建变更清单，没有任何哈希、没有快照、没有排除表 | **该算法尚未实现**，所以 F1 目前**不是线上 bug** | [A] 源码直读 |
| **(c) 本次模拟算法行为** | 本次用独立脚本**严格按 §1.3 伪代码**实现 fingerprint，在临时 git 仓库上跑 10 个快照点 | 用来判定"若照文档实现会怎样" | [A] 实测 |

> 因此本报告的正确读法是：**F1 是设计缺陷（会在实现时变成 bug），不是已发生的故障。** 把它当"线上事故"或当"只是措辞问题"都是错的。

---

## 1. 实验环境与版本

| 项 | 值 |
|---|---|
| OS / 平台 | Windows（`sys.platform == "win32"`） |
| Git | `git version 2.55.0.windows.3` |
| Python | `3.13.14` |
| 依赖 | **无**（仅 `hashlib` / `subprocess` / `fnmatch` / `pathlib` 标准库） |
| 实验根目录 | `D:\workbuddy工作文档\_f1-repro\`（**项目目录之外**，实验后已删除） |
| 测试仓库 | `…\_f1-repro\work`，`git init -b main`，初始提交 `README.md` |
| Git 参数 | `-c core.autocrlf=false`（避免 Windows 换行转换干扰）；`status --porcelain=v1 -z --untracked-files=all` |
| 最终 HEAD | `e798bdb0efb7536111b9e0164ff041e8d7670042` |

**未覆盖的环境**：Linux / macOS、非 ASCII 路径、submodule、symlink、case-insensitive 与 case-sensitive 差异、不同 git 版本之间的字节级差异（见 §10）。

---

## 2. 实验方法

### 2.1 严格按 §1.3 构造 fingerprint

```
header（每行 '\n' 结尾，固定顺序）：
  openproof-manifest-v1
  mode=worktree
  head_sha=<40hex>
  head_tree_sha=<40hex>
  base_sha=-
  status_sha256=<sha256(status 字节) 或 ->
files（按 path 的 UTF-8 字节序排序）：
  <state>\0<mode>\0<digest>\0<path>\n
fingerprint = sha256(header + files)
```

`files` 的构造：`git ls-files -s -z`（tracked，取 mode）+ `git ls-files --others --exclude-standard -z`（未忽略的未跟踪）+ `git status` 里的 `D`（deleted）→ 每个 present 文件取 `sha256(字节)`。

### 2.2 三个方案并行计算（同一快照、同一 files 清单）

| 代号 | header 里的 `status_sha256` 取什么 | 对应哪种主张 |
|---|---|---|
| **A. raw** | `sha256(git status 原始字节)` | **v2.1 现行文本** |
| **B. filtered** | `sha256(过滤掉排除项后的 status 字节)` | "修好排除表" |
| **C. naive（对照）** | raw 哈希 + **不做排除**的 files 清单 | 证明排除表本身有用（否则 S2 也会因 files 清单变化而变） |

过滤实现了**两种独立路径**，用于交叉验证：

1. **tokens**：解析 `-z` 流（含 `R`/`C` 的双路径情形），丢弃命中排除模式的条目后重建字节流；
2. **pathspec**：让 git 自己过滤 —— `git status … -- . ':(exclude,glob)**/.pytest_cache/**' ':(exclude,glob)**/*.pyc' …`。

两种过滤在每个快照点上给出**完全一致**的 `status_sha256`（见 §3 表），说明"过滤"这一动作本身不依赖实现技巧。

### 2.3 十个快照点（每点与上一点比较）

S0 干净 → S1 新增普通未跟踪文件 → S2 新增未跟踪缓存目录 → S3 改写缓存内文件 → S4 删除缓存目录 → S5a 新增 `.gitignore` → S5b 在 `.gitignore` 生效后再建缓存 → S6a 提交源码 → S6b 修改源码（阳性对照）→ S7a `git add -f` 把缓存文件**纳入跟踪** → S7b 修改这个**已被跟踪**的缓存文件。

---

## 3. 每组原始数据

`status_sha256` / `fingerprint` 均为完整 sha256 的前 8 位（完整值见本节末"完整哈希"表）。`nF/nU` = 过滤后/未过滤的 files 条数。

| # | 场景 | status 原始输出（`\0`→`\|`） | sha raw | sha filtered | fp(A) raw | fp(B) filtered | nF/nU | 判定 A | 判定 B |
|---|---|---|---|---|---|---|---|---|---|
| S0 | 干净 | *(空)* | `-` | `-` | `6d0f5b02` | `6d0f5b02` | 1/1 | — | — |
| S1 | 新增 `notes.txt` | `?? notes.txt\|` | `7a6cd1db` | `7a6cd1db` | `814e4acc` | `814e4acc` | 2/2 | **MUTATED** ✓ | **MUTATED** ✓ |
| **S2** | **新增 `.pytest_cache/v/cache/lastfailed`** | `?? .pytest_cache/v/cache/lastfailed\|?? notes.txt\|` | **`3d08e091`** | **`7a6cd1db`** | **`0706f2b4`** | **`814e4acc`** | 2/3 | **MUTATED ✗ 假阳性** | **consistent ✓** |
| S3 | 改写缓存内文件 | 同上（**字节完全相同**） | `3d08e091` | `7a6cd1db` | `0706f2b4` | `814e4acc` | 2/3 | consistent | consistent |
| S4 | 删除缓存目录 | `?? notes.txt\|` | `7a6cd1db` | `7a6cd1db` | `814e4acc` | `814e4acc` | 2/2 | **MUTATED ✗ 假阳性** | consistent ✓ |
| S5a | 新增 `.gitignore` | `?? .gitignore\|?? notes.txt\|` | `3d3a1bc9` | `3d3a1bc9` | `dba11e44` | `dba11e44` | 3/3 | MUTATED ✓ | MUTATED ✓ |
| S5b | `.gitignore` 生效后再建缓存 | `?? .gitignore\|?? notes.txt\|`（缓存**不出现**） | `3d3a1bc9` | `3d3a1bc9` | `dba11e44` | `dba11e44` | 3/3 | consistent ✓ | consistent ✓ |
| S6a | 提交源码 | *(空)* | `-` | `-` | `6d8d55de` | `6d8d55de` | 4/4 | MUTATED ✓ | MUTATED ✓ |
| S6b | **修改源码（阳性对照）** | ` M src/app.py\|` | `143d1f6d` | `143d1f6d` | `f24854ca` | `f24854ca` | 4/4 | **MUTATED ✓** | **MUTATED ✓** |
| S7a | `add -f` 纳入跟踪缓存 | ` M src/app.py\|` | `143d1f6d` | `143d1f6d` | `56205613` | `56205613` | 4/5 | MUTATED ✓ | MUTATED ✓ |
| **S7b** | **修改已跟踪的缓存文件** | ` M .pytest_cache/v/cache/lastfailed\| M src/app.py\|` | **`84d32ee0`** | **`143d1f6d`** | `f47ab285` | **`56205613`** | 4/5 | **MUTATED ✓** | **consistent ✗ 盲区** |

`mutated_paths`（未过滤口径，仅作取证对照；v2.1 要求过滤后计算，过滤后 S2/S4/S7b 应为空）：

- S1: `[notes.txt]` · S2: `[.pytest_cache/v/cache/lastfailed]` · S3: `[.pytest_cache/…]` · S4: `[.pytest_cache/…]` · S5a: `[.gitignore]` · S5b: `[]` · S6a: `[.gitignore, notes.txt, src/app.py]` · S6b: `[src/app.py]` · S7a: `[.pytest_cache/v/cache/lastfailed]` · S7b: `[.pytest_cache/v/cache/lastfailed]`

### 关键原始证据（逐字）

**S2（F1 的判定性证据）**

```
$ git status --porcelain=v1 -z --untracked-files=all | tr '\0' '|'
?? .pytest_cache/v/cache/lastfailed|?? notes.txt|
$ git status --porcelain=v1 -z --untracked-files=all -- . ':(exclude,glob)**/.pytest_cache/**' ... | tr '\0' '|'
?? notes.txt|
```

即：**同一时刻、同一工作区，原始 status 含缓存文件、过滤后不含**；两者 sha256 必然不同（`3d08e091…` vs `7a6cd1db…`），而 `fingerprint = sha256(header + files)` 把 header 整个吃进去 → fingerprint 必然不同。

**S3（意外发现：原始 status 哈希对"未跟踪文件内容变化"完全不敏感）**

S2 与 S3 的 status 字节**逐字节完全一致**（`3d08e091…`），尽管 `lastfailed` 的内容从 `{"tests/test_a.py::test_x": true}` 改成了 `{… "t": 2}`。原因：`--porcelain` 对未跟踪文件只输出 `?? <path>`，不含内容摘要。**所以 `status_sha256` 本质是"路径集合哈希"，不是"内容哈希"。**

**S7b（意外发现：过滤会掩盖"已跟踪文件"的真实变化）**

```
$ git status --porcelain=v1 -z --untracked-files=all | tr '\0' '|'
 M .pytest_cache/v/cache/lastfailed| M src/app.py|
```

该文件已被 `git add -f` 提交，`.gitignore` 对它无效；它出现在 ` M ` 里，是**仓库内容的一部分**。过滤把它删掉 → 过滤后 status 与 S6b 完全相同 → fingerprint 不变 → 判定 `consistent`。**这是过滤方案唯一的真实盲区。**

### 完整哈希（前 8 位 → 全文对照，便于复核）

| 快照 | status_sha256 (raw) | status_sha256 (filtered) | fingerprint (A) | fingerprint (B) |
|---|---|---|---|---|
| S0 | `-` | `-` | `6d0f5b0288c31c829eda80045bf344cd91c455db5e9c610004b869d948273d90` | 同左 |
| S1 | `7a6cd1dbe1316d1a49aeb75ce5dd96ea1c68d113610130bdf4e0e8fd89d86f7e` | 同左 | `814e4accddeff0a25668a5d175d7f7d8cda6be0bf11f6efef55bd82c3541d505` | 同左 |
| S2 | `3d08e091a05f5fd819ebdaf28e02f7d6a8844475b42a13ec3b8e1ffc5d0037f3` | `7a6cd1db…`（同 S1） | `0706f2b4dc324240f36a7868eb0aff1a5cc43568de1748bc4caf614f1baeaa07` | `814e4acc…`（同 S1） |
| S3 | `3d08e091…`（同 S2） | `7a6cd1db…` | `0706f2b4…` | `814e4acc…` |
| S4 | `7a6cd1db…` | `7a6cd1db…` | `814e4acc…` | `814e4acc…` |
| S5a | `3d3a1bc938bca69a28e7f8fbed62e744050f5bba78b08be6abdefca8dc1ea0b8` | 同左 | `dba11e444df47b976f2a103134cc3b4229055e9bbf0a45d7c8a3c71bee6e40a7` | 同左 |
| S5b | `3d3a1bc9…` | `3d3a1bc9…` | `dba11e44…` | `dba11e44…` |
| S6b | `143d1f6d4c40cfbc927d5d707a243f6130b315835504caa452410f975cb0564a` | 同左 | `f24854ca60441095ce1d29a99f090b8d2c452914784d93944d29517c2bc2b66f` | 同左 |
| S7b | `84d32ee02491695f99fbe108250fd81d2f65b4c38e761d5a8800a6b674d4c2ee` | `143d1f6d…`（同 S6b） | `f47ab2852188104fa1f4169f31d18eb45188735fd909add385288151ea32fa53` | `56205613…`（同 S7a） |

---

## 4. 可复现的关键命令

```bash
# 1) 独立临时仓库（项目目录之外）
mkdir -p /d/workbuddy工作文档/_f1-repro/work && cd /d/workbuddy工作文档/_f1-repro/work
git init -q -b main && git config user.email f1@local && git config user.name f1
printf 'seed\n' > README.md && git add README.md && git commit -q -m init

# 2) 造一个未跟踪缓存目录（模拟 pytest 首次运行）
mkdir -p .pytest_cache/v/cache && echo '{}' > .pytest_cache/v/cache/lastfailed

# 3) 对比：原始 status vs 过滤后 status（两条命令是 F1 的全部内容）
git -c core.autocrlf=false status --porcelain=v1 -z --untracked-files=all \
  | tr '\0' '|' | tee /tmp/raw.txt ; sha256sum /tmp/raw.txt

git -c core.autocrlf=false status --porcelain=v1 -z --untracked-files=all -- . \
  ':(exclude,glob)**/.pytest_cache/**' ':(exclude,glob)**/__pycache__/**' \
  ':(exclude,glob)**/*.pyc' \
  | tr '\0' '|' | tee /tmp/filt.txt ; sha256sum /tmp/filt.txt

# 4) 盲区复现：把缓存文件纳入跟踪后再改它
git add -f .pytest_cache/v/cache/lastfailed && git commit -q -m "track cache"
echo '{"x":1}' > .pytest_cache/v/cache/lastfailed   # 真实内容变化
git status --porcelain=v1 -z --untracked-files=all | tr '\0' '|'   # 出现 " M .pytest_cache/…"
# 过滤版则看不到它 → 指纹不变 → 误判 consistent
```

指纹核心（与 §1.3 一致，供复核）：

```python
def fingerprint(root, status_sha, rows):
    header = "\n".join([
        "openproof-manifest-v1", "mode=worktree",
        f"head_sha={git(root,'rev-parse','HEAD')}",
        f"head_tree_sha={git(root,'rev-parse','HEAD^{tree}')}",
        "base_sha=-", f"status_sha256={status_sha}",
    ]) + "\n"
    body = "".join(f"{s}\x00{m}\x00{d}\x00{p}\n" for s, m, d, p in rows)
    return hashlib.sha256((header + body).encode()).hexdigest()
```

> 临时目录按任务要求已在实验后删除（§11 有清理确认）。上述命令与函数足以重建全部数据。

---

## 5. 结果与结论

| 结论 | 内容 | 证据 |
|---|---|---|
| **K1** | 未跟踪缓存目录一出现，**原始** `status_sha256` 必变（`7a6cd1db`→`3d08e091`），进而 fingerprint 必变（`814e4acc`→`0706f2b4`） | [A] S2 |
| **K2** | 同一时刻，**过滤后** `status_sha256` 与 fingerprint 均**不变** → 过滤确实能修掉这个假阳性 | [A] S2/S4 |
| **K3** | 缓存目录被**删除**时，原始哈希**再次翻转**（回到 `7a6cd1db`）→ 一次缓存生命周期会造成**两次**假阳性（出现、消失各一次） | [A] S4 |
| **K4** | 原始 `status_sha256` 是**路径集合哈希**：未跟踪文件的内容改写（S2→S3）**不改变**它 | [A] S3 |
| **K5** | `.gitignore` 生效时，缓存完全不进 status，**两种方案都不误报** | [A] S5b |
| **K6** | 真实源码修改（tracked）在**两种方案下都**被判 MUTATED → 过滤**没有**削弱常规检测能力 | [A] S6b |
| **K7** | 但**已跟踪**的缓存文件被修改时，过滤版**看不见**（`143d1f6d` 与 S6b 同值）→ 过滤存在真实盲区 | [A] S7b |
| **K8** | 两种过滤实现（token 解析 / git pathspec）在全部 10 个快照点上哈希**完全一致** → 过滤动作本身可稳定复现 | [A] S1–S7b |

---

## 6. F1 是否成立

### 6.1 逐条核验四个前提

| # | 前提（任务书原文） | 实测 | 结论 |
|---|---|---|---|
| 1 | `status_sha256` 对原始 Git status 输出字节计算 SHA-256 | §1.3 原文明确写"原始字节"；模拟按此实现后 S2 哈希必变 | **成立** [D]+[A] |
| 2 | `status_sha256` 参与整体 fingerprint | header 含该行，`fingerprint = sha256(header + files)` | **成立** [D] |
| 3 | 排除表只影响 fingerprint 的其他部分以及 `mutated_paths` | §1.3b 规则 1 原文；**但** `status_sha256` 就是 fingerprint 的一部分，规则 1 与前提 1 在算法上互斥 | **成立且自相矛盾** |
| 4 | 因此未被 Git 忽略的缓存目录即使被排除，也可能改变 `status_sha256`，导致误报 | S2：excluded 生效（files 清单 3→2），但 fp(A) 仍变 → MUTATED | **成立** [A] |

### 6.2 结论

**F1 成立。证据等级：**
- 对 **v2.1 所定义的算法**：**[A]**（在真实 git 仓库上实测复现，非文档推理）；
- 对 **当前源码**：**不适用**（算法未实现，`grep` 为空 [A]）→ 今天没有实害，但**实现第一天即触发**；
- 对 **"是否只是措辞问题"**：**不是**。§1.3b 自述要解决的正是"每次运行都 ERROR"，而按 §1.3 原文实现后该症状依然存在。这是**算法定义冲突**，不是描述不清。

### 6.3 误报会以什么形态出现（比 F1 原文更严重的一点）

按 §1.4 / §4.2，`binding.consistent=False` → `object_status=mutated` → 依赖工作区的维度 `evidence_trust=void` → 聚合 **ERROR**（真值表 #12/#13）。再按 §4.5 的 C8 独立门禁，**ERROR → exit 4**。

用户的观感是：**在一个干净的、刚初始化的项目上第一次跑 `verify`，得到"无法确认（exit 4）"。** 而且：

- 第二次跑反而**通过**（S3 表明缓存已存在时路径集合不再变化，内容改写不改变 status 哈希）→ "第一次红、第二次绿"，比稳定失败更难诊断；
- v2.1 §1.3b 规则 4 的 `-p no:cacheprovider` **只堵住 `.pytest_cache`**；`__pycache__` 由解释器在 import 测试模块时创建，仍然会翻转 status（本次未单独构造该场景，属**未验证推断 [H]**）。

---

## 7. 三种（实际四种）修复方案比较

> 关键前提：`fingerprint = sha256(header + files)`，**凡写进 header 的字段都参与哈希**。这是下面所有分析的支点。

### 方案 A：维持原始 status 哈希（v2.1 现状）

| 维度 | 评价 |
|---|---|
| 修 F1 | ❌ 完全不能 |
| 检测能力 | 最强（任何路径集合变化都可见，含"Agent 动了无关文件"） |
| 可复现性 | 好（不含过滤逻辑，字节直取） |
| 用户可用性 | ❌ 无 `.gitignore` 的项目首跑必 ERROR |
| 结论 | **不可接受** |

### 方案 B：过滤后 status 哈希（只此一项）

| 维度 | 评价 |
|---|---|
| 修 F1 | ✅ S2/S4 均 consistent |
| 检测能力 | 常规场景无损（S6b），但**已跟踪的被排除路径形成盲区**（S7b） |
| 可复现性 | 好（两种过滤实现哈希一致） |
| 新风险 | ① 排除表本身变化会改变哈希语义（两个不同排除表产出的 fingerprint 不可比）；② 用户 `--exclude-path` 可能排除掉真实目录，等于悄悄削弱快照 |
| 结论 | **方向正确，但不完整** |

### 方案 C：把"原始"与"过滤后"两个哈希都写进 header

| 维度 | 评价 |
|---|---|
| 修 F1 | ❌ **仍然不修**。raw 哈希进了 header，S2 时 header 变 → fingerprint 变 → 照样 MUTATED |
| 直觉与实际的差距 | 这是最容易误选的一项："双保险"直觉上更稳妥，实际是把假阳性原封不动保留，还多存一个字段 |
| 结论 | **不采用**（本报告最有价值的负面结论） |

### 方案 D（推荐）：过滤哈希进 header + 原始哈希**移出 header** 作审计字段 + 排除仅作用于未跟踪路径 + 排除表摘要进 header + 算法版本升 v2

| 维度 | 评价 |
|---|---|
| 修 F1 | ✅（过滤哈希决定一致性） |
| 保留取证 | ✅ `snapshot.status_raw_sha256` 仍在报告里，可回答"当时整仓变更面长什么样" |
| 关闭 S7b 盲区 | ✅ 排除**只对未跟踪路径**生效；tracked 路径即使命中排除模式也照样进指纹，并记 `EXCLUSION_COLLISION` 风险提示 + `binding_strength=reduced` |
| 排除表可审计 | ✅ `excluded_globs_digest` 进 header → 排除表一变，fingerprint 就变，不会被误读成"工作区变了" |
| 可复现性 | ✅ 由 git pathspec 过滤（或等价 token 过滤，实测一致） |
| 代价 | header 多两个字段；实现要区分 tracked/untracked；`fingerprint_algo` 需升版 |

**header 建议形状（v2）**：

```
openproof-manifest-v2
mode=worktree
head_sha / head_tree_sha / base_sha
status_hash_mode=filtered
excluded_globs_digest=<sha256(规范化后的排除模式列表)>
status_sha256=<sha256(过滤后 status 字节)>
files …
```

`snapshot.status_raw_sha256`（**在 header 之外**，不参与 fingerprint）= 原始 status 的 sha256，仅供取证。

---

## 8. 必须回答的六个问题

### Q1 F1 是否在 v2.1 当前算法定义下成立？
**成立**，[A]（S2 定证），且属**算法定义冲突**而非措辞问题。详见 §6。

### Q2 是否会导致缓存文件产生错误的 mutated 或 ERROR？
**会，且是结构性、必然的**：只要 Snapshot0 时缓存目录不存在、执行后存在（这正是正常流程），就会 `mutated` → `ERROR` → `exit 4`。
**但有个反直觉的细节**：只在**首次创建/删除**时触发；缓存目录持续存在时，pytest 反复改写内容**不会**触发（S3），因为 status 只记路径不记内容。所以表现是"首跑红、次跑绿"。

### Q3 `.gitignore` 能否规避？什么条件下不能？
**能规避**（S5b 实测：两种方案都不误报）。不能规避的六种条件：
1. 项目根本没有 `.gitignore`（v2.1 §1.3b 自己承认的场景：新项目、临时夹具）；
2. `.gitignore` 在**验证过程中**被创建或修改 —— 这本身是真实变更（S5a 判 MUTATED 是对的），但会把"补 gitignore"误读为"验证期间被篡改"；
3. 该路径**已被跟踪**（S7b）—— `gitignore` 对 tracked 文件完全无效，而过滤会把它藏起来；
4. CI 机器没配全局 `core.excludesFile`，本地配了 → 同仓库不同机器 status 不同 → 跨机不可复现；
5. `.gitignore` 里存在否定模式（`!*.pyc`）把缓存重新纳入；
6. 缓存目录被写进**子模块**（本次未测，[H]）。

> 结论：`.gitignore` 是"用户侧的缓解"，不能作为"模块正确性"的前提。模块必须自己在算法上正确。

### Q4 过滤后再计算哈希，是否会削弱对真实工作区变化的检测能力？
**分三种情况，不能一概而论**：
- **常规 tracked 源码改动**：**不削弱**（S6b：A/B 同为 MUTATED）[A]。
- **已跟踪但命中排除模式的路径**：**削弱**（S7b：B 判 consistent，A 判 MUTATED）[A]。这是唯一真实盲区，必须用"排除仅作用于未跟踪"堵住。
- **未跟踪且命中排除模式**：按设计本就应忽略，不算削弱。
- 另需注意：方案 A 保留的"整仓变更面"能力（§1.3 明说"Agent 改一个不相关文件 → status_sha256 变"）在方案 B/D 下**依然成立**，因为不相关文件通常是 tracked 或未被排除的 untracked。

### Q5 是否需要增加 `status_filter_version`？
**需要"等价物"，但单独一个 version 字段不够**，理由：
- 哈希值本身**不可自证**：同一个 `status_sha256` 字段可能是 raw 也可能是 filtered，读报告的人无法区分；只加 version 而不加 mode，等于给两套语义共用一个名字（与 v2.1 C1 反对的"塞进 metrics 导致语义漂移"是同一类错误）。
- 建议三件套一起进 header：`status_hash_mode=filtered`（语义）+ `excluded_globs_digest`（输入摘要）+ `fingerprint_algo=openproof-manifest-v2`（算法版本）。这样任何指纹都可回答"用哪种口径、排除什么、第几版算出来的"。
- 单独的 `status_filter_version` 可作为 `status_hash_mode` 的细化（未来若过滤语义再变，升 `v2→v3`），但**不能替代** mode 与 globs 摘要。

### Q6 是否存在比修改 `status_sha256` 更稳妥的方案？
有两条，但都不如方案 D：

| 备选 | 思路 | 为什么不选 |
|---|---|---|
| **E. 状态哈希只作风险提示，不进指纹** | 指纹只由 files 清单构成 | 会丢掉 §1.3 明确依赖的"整仓变更面"双保险（假设 `relevant_files` 只覆盖相关文件）；且"不相关文件被改"将完全不可见。**降级能力，不是修 bug** |
| **F. 执行前后各做一次 `git stash create` 比对** | 用 git 自身对象比对 | `stash create` 会向 `.git/objects` 写对象，**违反只读约束**（§1.3 已明确拒绝 `write-tree` 的同理）[A]；且更重 |
| **G. 执行前把缓存目录设成只读 / 用临时 cwd** | 从源头不产生写入 | 方向对（属 V1.1 worktree 导出），但**不能覆盖 `__pycache__` 写在源码树旁**、也不能覆盖 conftest 主动写文件；属"减少噪声"而非"保证正确"。可作为方案 D 的补充，不能替代 |

**推荐：方案 D。** 理由排序：① 它是唯一同时修掉 F1 与 S7b 盲区的选项；② 保留取证能力（raw 哈希仍在报告里，只是不参与指纹）；③ 排除表变化可被指纹感知（globs 摘要），关闭"悄悄放宽排除 = 悄悄削弱快照"的后门；④ 实测两种过滤实现哈希一致，可复现性有据。

---

## 9. 对 v2.1 其他契约的影响

| v2.1 章节 | 是否受影响 | 需要的改动 |
|---|---|---|
| §1.2 快照结构 | **是** | `status_sha256` 语义改为 filtered；新增 `status_hash_mode`、`excluded_globs_digest`、`status_raw_sha256`（header 外）；`fingerprint_algo` → `v2` |
| §1.3 指纹算法 | **是** | header 模板重写；明确"凡进 header 者皆参与哈希"这条元规则 |
| §1.3b 排除表 | **是** | 规则 1 改为"影响 status 哈希与 files 清单"；新增"**排除只作用于未跟踪路径**"；新增"tracked 命中排除 → `EXCLUSION_COLLISION` + `binding_strength=reduced`" |
| §1.4 生命周期 / §4.2 聚合 | **否** | `object_status` 推导逻辑不变（只是 `consistent` 的计算更准） |
| §4.3 真值表 | **否** | 18 行全部不变 |
| §5.1b `evidence_id` 字段集 | **否** | 不含 status 哈希，不受影响 |
| §5.4 schema 1.1 | **是（低成本）** | `snapshot` 子块字段变化；**1.1 尚未发布，零迁移成本** |
| §8 验收 | **是** | V28（缓存写入不误报）**保留且现在可实现**；新增 3 条：V31 首跑无 `.gitignore` 必须 consistent、V32 tracked 命中排除必须可见且降级、V33 排除表变更必须改变指纹 |
| §10 争议 C9 | **是（补强）** | `binding_strength: reduced` 的触发条件不止"用户追加排除"，还包括"排除命中 tracked 路径" |

**不影响**：CLI 契约、退出码语义、`scan` 行为、五态枚举、Baseline。

---

## 10. 未解决的问题

| # | 问题 | 状态 |
|---|---|---|
| U1 | **跨 git 版本 / 跨平台字节稳定性**：只测了 git 2.55.0.windows.3 + Windows。`-z` 下条目顺序、非 ASCII 路径（`core.quotePath`）、大小写敏感性是否一致，**未测** | [H] 需 Linux + 旧版 git 复测 |
| U2 | **`__pycache__` 场景未单独构造**（S2 用的是 `.pytest_cache`）。推断它同样翻转 status，但未实测 | [H] |
| U3 | **submodule / symlink / 文件 mode 变化（100644→100755）** 在 filtered 哈希下的表现未测 | 未验证 |
| U4 | **`status_sha256` 对未跟踪文件"内容变化"不敏感**（K4/S3）——这是"设计如此"还是"遗漏"？若认为应能检测，则需另加"未跟踪文件摘要"，但那会让指纹随缓存内容变化 → 与排除表冲突。**需产品决断** | 开放 |
| U5 | **tracked 命中排除时的处置**：拒绝运行（USAGE 2，与 §1.3b 规则 5 一致）还是降级运行（`reduced`）？前者更安全，但会让部分历史仓库（误提交过 `*.pyc`）无法使用 | 开放，倾向"降级 + 风险提示" |
| U6 | **`excluded_globs_digest` 的规范化规则**（排序、大小写、分隔符）未定，需与"跨平台可复现"一起设计 | 开放 |
| U7 | 本实验的 harness 是**一次性脚本**，未纳入仓库也未加测试；方案 D 落地时需重写为正式实现 + 正式用例 | 待编码阶段 |

---

## 11. 安全与执行边界核查

| 约束 | 状态 |
|---|---|
| 只在独立临时目录实验 | ✅ `D:\workbuddy工作文档\_f1-repro\`，项目目录之外 |
| 不修改 OpenProof 源码 | ✅ `find openproof tests -newermt` 零结果 |
| 不修改 v2.1 设计文档 | ✅ 未编辑 `CHANGE-LEVEL-VERIFICATION-DESIGN.md` |
| 不修改平台架构文档 | ✅ 未编辑那两份 |
| 不安装新依赖 | ✅ 仅标准库 + 系统 git |
| 不重新克隆仓库 | ✅ 本地 `git init` |
| 不重复既有实验 | ✅ 未触碰 agentplay 相关产物 |
| 清理临时目录并确认 | ✅ 已删除 `_f1-repro`，见下方确认输出 |
| 不 Push / Tag / Release | ✅ 未执行任何远端操作 |
