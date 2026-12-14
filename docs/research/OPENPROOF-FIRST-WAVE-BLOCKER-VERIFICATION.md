# OpenProof 第一批接入阻塞项核验（U-1 ~ U-7）

- 文档类型：**接入可行性核验**——回答"今天能不能接、接哪个入口、传什么、拿到什么"
- 版本：v1.0（2026-12-14）
- 前置：`OPENPROOF-OPEN-SOURCE-CODE-AUDIT.md`（§9 未验证清单 U-1~U-7）
- 本轮方法：**读上游源码**（不是 README）+ **PyPI/npm 权威元数据** + **1 项本机 git 实测**
- 证据等级：**[A]** 源码直读 / 本机实际运行 / 注册表实际返回 · **[B]** 官方文档 · **[D]** 推断 · **[H]** 未验证

---

## 0. 结论速览

| # | 问题 | 结论 | 等级 |
|---|---|---|---|
| **U-1** | PR-Agent 能否审本地 diff | **能，且不需要 GitHub、不需要干净工作区——走 `plain-diff` 而非 `local`** | [A] |
| U-2 | MarkItDown 许可证 | **MIT，Microsoft Corporation**（README 无声明，LICENSE 文件有） | [A] |
| U-3 | Docling 首次模型下载 | **必须预取；依赖含 torch 全栈，属重装**；`docling-tools models` 命令组存在，体积未实测 | [A]+[H] |
| U-4 | Playwright MCP 兼容性 | 协议形态可接；但 `0.0.87` 依赖 **playwright 1.66.0-alpha**，未跑真服务 | [A]+[H] |
| U-5 | Windows 路径/编码/进程 | **两个必踩的坑已实测**（`core.quotepath` 转义、`core.autocrlf` 改写）；进程树终止仍未实测 | [A]+[H] |
| U-6 | diff-cover 无远端分支 | **有 `--diff-file`，可完全绕开 ref**；`--compare-branch` 接受任何可解析 ref | [A] |
| U-7 | Aider 真实版本 | **0.86.2**（先前 0.16.0 是镜像滞后）；**要求 Python <3.13，本机 3.13 跑不了** | [A] |

**三条改变计划的结论**：

1. **`review` 模块的接入契约已经可以写死了**（§1.4）：调 `pr-agent --diff-file <patch> --output <md> --json-output <json> review`，输出落 run_dir，**全程不碰网络（除 LLM 外）、不写用户仓库**。
2. **U-7 出现"被自己的工具骗过"的教训**：本地 `pip index versions` 返回 0.16.0，PyPI 实际 0.86.2。**以后版本判断一律以 PyPI/npm 的 JSON 元数据为准**，不再信任本地镜像。
3. **U-3 与 U-1 共同确认了一条架构判断**：第三方能力必须独立进程/独立 venv——PR-Agent 要 ≥3.12 且带 fastapi/uvicorn/litellm/langfuse 全栈，Docling 拖 torch 全栈。把这些塞进零依赖内核是不可能的事。

---

## 1. U-1：PR-Agent 本地模式（P0）

### 1.1 先纠正上一轮的措辞

上一轮说"`git_provider` 支持 `local` 与 `plain-diff`，所以能脱离 GitHub"。**方向对，但选错了 provider**。

读完两个 provider 的源码后，结论是：**`local` 不适合我们，`plain-diff` 才是正确入口。**

### 1.2 为什么 `local` 不可用（四条硬约束，全部 [A]）

源码：`pr_agent/git_providers/local_git_provider.py`

```python
def __init__(self, target_branch_name, incremental=False):
    self.repo_path = _find_repository_root()      # ① 仓库根来自 CWD，不能传参
    ...
def _prepare_repo(self):
    if self.repo.is_dirty():
        raise ValueError('The repository is not in a clean state. '
                         'Please commit or stash pending changes.')   # ② 工作区必须干净
    if self.target_branch_name not in self.repo.heads:
        raise KeyError(f'Branch: {self.target_branch_name} does not exist')  # ③ 必须是本地分支
```

| # | 约束 | 为什么对我们致命 |
|---|---|---|
| ① | 仓库根取自当前工作目录 | 无可传参，只能靠 `cwd=` 控制 |
| ② | **工作区必须干净** | 我们要审的恰恰是"Agent 改完还没提交"的 diff。要满足它就得先 commit —— 那是在用户仓库里造提交 |
| ③ | 目标分支必须是**本地分支**（`repo.heads`） | `origin/main` 这类远端跟踪引用会直接 KeyError |
| ④ | diff 由 `merge_base(HEAD, target_branch)` 计算 | 浅克隆/无共同祖先直接 `ValueError` |

另外两条次要但同样致命：

- **`repo.head.diff(...)` 走 GitPython**，纯 Python 依赖，且 `pr_pyproject` 里 GitPython 是核心依赖 [A]。
- **默认输出写到仓库根**：`review_path = repo_path / 'review.md'`、`description.md`、`improve.md` [A]。这正是我们承诺不做的事（"不在用户仓库里留垃圾"）。虽然可用 `local.review_path` 改，但已经说明这条路径的设计假设是"在你自己的仓库里工作"。

### 1.3 `plain-diff` 为什么正好（源码事实，[A]）

源码：`pr_agent/git_providers/plain_diff_provider.py`

```python
class PlainDiffGitProvider(GitProvider):
    def __init__(self, pr_url=None, incremental=False):
        diff_text = get_settings().get("plain_diff.content", None)   # ① diff 来自配置/文件
        if not diff_text or not str(diff_text).strip():
            raise ValueError("No diff content provided for the 'plain-diff' git provider")
        self.output_path      = get_settings().get("plain_diff.output_path", None)
        self.json_output_path = get_settings().get("plain_diff.json_output_path", None)
        get_settings().set("config.publish_output", True)             # ② 只为让它写输出
```

| 事实 | 对我们的意义 |
|---|---|
| diff 从 `plain_diff.content` 读入（CLI 用 `--diff-file` / `--stdin` 填） | 我们可以自己生成 patch，不必依赖分支/merge-base |
| **无工作区干净要求** | 直接审未提交改动，零前置条件 |
| 输出走 `print()` + `--output` 文件 | 不写进仓库；我们指定 run_dir 路径 |
| `pr_url` 是"被忽略的哨兵" | 不需要 PR、不需要 token、不需要 GitHub |
| 仓库根只用于**可选**的 working-tree 富化；找不到 `.git` 就 patch-only | 非 git 项目也能审 |
| 富化读取带路径穿越保护（`realpath` 必须在 repo root 内，跳过绝对路径） | 不会把我们机器上的无关文件读给模型 |
| **读不到仓库配置** | CLI 帮助原文："The local git provider and plain-diff mode read no repository configuration" → 被审项目不能用 `.pr_agent.toml` 影响我们的执行（这是安全收益） |

### 1.4 准确调用契约（可直接照抄进适配器）

CLI 源码（`pr_agent/cli.py`）确认：`--output` / `--json-output` **必须写在子命令之前**，且 diff 模式会自动把 provider 切成 `plain-diff`。

```bash
# 环境：独立 venv（Python >=3.12），pr-agent==0.51.0
OPENAI__KEY=<key>                                   # dynaconf：双下划线表示嵌套
# 可选：OPENAI__API_BASE / ANTHROPIC__KEY 等

pr-agent \
  --diff-file "<run_dir>/input/patch.diff" \
  --output    "<run_dir>/runs/<run_id>/review.md" \
  --json-output "<run_dir>/runs/<run_id>/review.json" \
  review
```

可选覆盖（写在子命令后，形如 `--config.<section>.<key>=<value>`）：

```bash
  review --pr_reviewer.extra_instructions="只报告会改变行为的缺陷，不要风格建议" \
         --config.model="gpt-4o-mini" \
         --config.fallback_models='["gpt-4o-mini"]'
```

**机器可读结果**（`--json-output` 落盘，结构由 `pr_reviewer_prompts.toml` 的 `Review` 模型定义 [A]）：

```jsonc
{
  "review": {
    "risk_level": "low | medium | high",
    "merge_recommendation": "no_concerns_found | needs_review | changes_required",
    "key_issues_to_review": [
      { "relevant_file": "src/a.py", "start_line": 12, "end_line": 14,
        "issue_header": "Possible Bug", "issue_content": "...",
        "confidence": 8,                       // 0-10，仅在开启 min_finding_confidence 时出现
        "existing_code": "...", "improved_code": "..." }
    ],
    "security_concerns": "No",
    "score": 72, "relevant_tests": "Yes"
  },
  "usage":   { "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0 },
  "coverage":{ "total_chunks": 1, "failed_chunks": 0,
               "files_not_reviewed": [], "files_partially_reviewed": [] }
}
```

**映射到 OpenProof 的 `Result`**：

| PR-Agent | OpenProof |
|---|---|
| `review.key_issues_to_review[]` | `rows[]`（`key=ext.review.pr_agent.issue`，`file/line/message`）→ 同时生成 `Finding`（`tool="pr-agent"`, `category="ai_review"`, `confidence` 由 0-10 折算） |
| `review.risk_level` / `merge_recommendation` | `metrics.risk_level` / `metrics.merge_recommendation`（**不作为裁决依据**，见下） |
| `review.confidence` | `Finding.confidence` = `high`(≥7) / `possible`(≤6) —— **必须映射**，现有 `Finding.confidence` 只有两档 [A] |
| `coverage.failed_chunks > 0` 或 `files_not_reviewed` 非空 | `metrics.incomplete_review=true` → 该维度 `WARNING` 而非 `PASS`（**看不全不能说没事**） |
| `usage` | `metrics.token_usage`（成本可审计） |
| `review.md` 全文 | `evidence`（`type=ai_review_markdown`），哈希进证据链 |

**裁决语义（关键，不可省）**：`pr-agent` 的结论是**模型意见**，不是事实。因此：

- `key_issues_to_review` 非空 → `status=WARNING`（不是 `FAIL`）。**AI 意见不得与规则型 finding 同级**。
- 只有 `coverage.complete==true` 且 `key_issues_to_review==[]` 才允许 `PASS`。
- 无 LLM key / 401 / 额度耗尽 → **`SKIPPED`**（不是 `ERROR`，不是 `PASS`）。
- 进程崩溃 / 超时 / JSON 不可解析 → `ERROR`。

### 1.5 patch 从哪来：一项本机实测（[A]）

`plain-diff` 要一段 unified diff。`git diff` **不含未跟踪文件**，而 Agent 新建的文件恰恰最需要审。本轮做了实测，结论：**只读、不改 index、不改仓库，就能造出含新建文件的合法 patch。**

```bash
G="git -c core.autocrlf=false -c core.quotepath=false"

# 1) 已跟踪改动
$G diff --binary HEAD -- .

# 2) 未跟踪文件（逐个，--no-index 会自动生成 "new file mode" 头）
while IFS= read -r -d '' f; do
  $G diff --no-index --binary -- /dev/null "$f"
done < <(git ls-files --others --exclude-standard -z)
```

实测结果（临时仓库，实验后已删除）：

| 检查项 | 结果 |
|---|---|
| `--no-index` 生成的头 | `diff --git a/untracked.py b/untracked.py` + `new file mode 100644` + `--- /dev/null` —— **与正常新增文件完全一致** |
| 合并后的 patch 是否合法 | 在干净副本上 `git apply --check` **通过**，`git apply` 后内容与工作区一致 |
| `--no-index` 退出码 | 有差异时返回 **1** —— 适配器**必须**把 1 当正常，不能当失败 |
| 是否改动仓库/index | **否**。全程只读，无需 `git add -N`、无需 commit |

### 1.6 剩余风险（不藏）

| # | 风险 | 等级 | 处置 |
|---|---|---|---|
| R-1 | pr-agent **`requires-python>=3.12`**；依赖含 fastapi/uvicorn/gunicorn/litellm/anthropic/openai/langfuse/opentelemetry/tiktoken 等数十个包 [A] | 高 | **独立 venv**，锁 `pr-agent==0.51.0`；不进内核依赖 |
| R-2 | 大 diff 分块审查 → 成本与耗时上升，可能漏文件 | 中 | 用 `coverage.failed_chunks` / `files_not_reviewed` 暴露；`max_llm_calls` 上限 |
| R-3 | PyPI 是 0.51.0，但仓库 `main` 的 pyproject 写 0.49.0 [A] | 低 | **以 PyPI 版本为准锁版本**，不跟 main |
| R-4 | `config.publish_output=True` 被强制 | 低 | 已核实：`plain-diff` provider **没有任何远端发布实现**，输出只有 stdout 与文件 [A]；不构成外发风险 |
| R-5 | 遥测（langfuse/otel）是否默认外发 | **未验证 [H]** | 首次接通时用 `pr-agent doctor` + 断网运行各验一次；必要时 `--config.telemetry.enabled=false`（键名待 `--help`/doctor 确认） |
| R-6 | 中文路径/空格路径 | 中 | 已实测：必须 `core.quotepath=false`（§5）；含空格的路径 `+++` 行尾会带 TAB，解析时必须 `rstrip("\t")` |

### 1.7 U-1 最终回答

> **能。** 通过一个 ~200 行的适配器（生成 patch → 子进程调用 → 解析 JSON/退出码 → 归一化 → 证据落盘），可以让 PR-Agent 审查 OpenProof 任务产生的本地 git diff（含未跟踪新文件），并把结果完整保存到本地 `run_dir`。**不需要 GitHub、不需要 PR URL、不需要干净工作区、不需要 commit。**
>
> 唯一必须接受的代价：**独立 Python 3.12+ venv + 一个 LLM API key**。

---

## 2. U-2：MarkItDown 许可证

| 事实 | 值 | 等级 |
|---|---|---|
| `LICENSE` 文件正文第 1 行 | `MIT License` | [A] |
| 版权行 | `Copyright (c) Microsoft Corporation.` | [A] |
| PyPI `license` 字段 | `None`（未填） | [A] |
| README | **无 license 章节**（上一轮的疑问来源） | [A] |

**结论**：**MIT，可商用、可再分发**，需保留版权与许可声明。后续 `third_party.json` 记录：

```json
{ "id": "markitdown", "license_spdx": "MIT",
  "copyright": "Copyright (c) Microsoft Corporation.",
  "license_file": "licenses/markitdown-LICENSE.txt",
  "license_sha256": "<落盘时计算>" }
```

> 注：**"README 没写"不等于"没有许可证"**。这是本轮的纪律教训——许可证以仓库 `LICENSE` 文件原文为准，不以 README 有无小标题为准。

---

## 3. U-3：Docling 首次模型下载与运行依赖

| 事实 | 值 | 等级 |
|---|---|---|
| 核心依赖 | `docling-core`、`docling-ibm-models>=4.0.2`、**`torch>=2.2.2`、`torchvision`**、`open-clip-torch` | [A] |
| `requires-python` | `>=3.10,<4.0` | [A] |
| CLI 入口 | `docling` → `docling.cli.main:app`；**`docling-tools` → `docling.cli.tools:app`** | [A] |
| `docling-tools` 子命令结构 | 挂载 `models` 子应用（`app.add_typer(models_app, name="models")`） | [A] |
| 另有 `docling-slim` 包（可只装 `[cli]`） | 源码里的安装提示明确提到 | [A] |
| 模型体积 / 缓存目录 / 离线开关 | **未实测**（不装依赖是本轮边界） | **[H]** |

**判断**：

- **必须预取模型**，且必须在 `doctor` 里把"模型是否就绪"作为独立检查项，否则用户第一次跑文档模块看到的是"跑不动"而不是"缺模型"。
- **装 Docling = 装 torch 全栈**。这是它必须独立 venv 的硬理由，而不是偏好问题。
- 可选优化（待验证 [H]）：`docling-slim[cli]` 可能显著缩小安装体积；若成立，可作为默认安装目标。

**编码时需要补的三件事**（明确写进 W3 任务）：① 实测 `docling-tools models --help` 的确切子命令；② 实测默认模型总体积与首次耗时（Windows/CPU）；③ 确认缓存目录与 `DOCLING_ARTIFACTS_PATH` 之类的环境变量名。

---

## 4. U-4：Playwright MCP 与真实客户端兼容

| 事实 | 值 | 等级 |
|---|---|---|
| 版本 | `0.0.87`（0.0.x，无稳定性承诺） | [A] |
| 许可证 | **Apache-2.0** | [A] |
| Node 引擎 | `>=20`（本机 22.23.4 满足） | [A] |
| 依赖 | `playwright: 1.66.0-alpha-2026-12-10`、`playwright-core` 同版本 | [A] |
| 是否依赖 `@modelcontextprotocol/sdk` | **没有该依赖**（自行实现协议） | [A] |
| 与真实内核客户端的联调 | **未做**（安装它会下载浏览器二进制，超出本轮边界） | **[H]** |

**两个被低估的风险**：

1. **它 pin 的是 Playwright 的 alpha 构建**。这意味着它的行为会随 alpha 漂移，而 `0.0.x` 版本号本身不提供兼容承诺。浏览器模块必须准备"随时换实现"的边界（manifest + 子进程隔离已经做到）。
2. **它不依赖官方 MCP SDK**，自行实现协议 → 协议版本/字段细节可能与官方 SDK 有偏差。我们那 60 行 stdlib 客户端**只在 mock 上验证过**，接真服务是第一次真实协议对抗。

**结论**：可以做首个浏览器适配器，但必须：① UI 标"实验性"；② 任何文案不得出现"沙箱/隔离/安全边界"；③ 联调失败即降级为 `SKIPPED` 并给出"缺 node / 缺浏览器"的具体指引；④ 联调列为 W4 的第一个任务（不是最后一个）。

---

## 5. U-5：Windows 路径、编码与进程

本轮做了实测，**两个坑确认存在**，一个仍未验证。

### 5.1 坑一：`core.quotepath` 默认把中文路径转义成八进制（[A]）

```
# 默认（quotepath=true）
diff --git "a/\344\270\255\346\226\207\345\220\215 \346\226\207\344\273\266.py" "b/\344\270\255..."
+++ "b/\344\270\255\346\226\207\345\220\215 \346\226\207\344\273\266.py"

# -c core.quotepath=false
diff --git a/中文名 文件.py b/中文名 文件.py
+++ b/中文名 文件.py
```

后果：路径在报告里变成八进制转义串，LLM 看到的文件名不可读，UI 里点不开文件。

**处置**：所有 patch 生成与 `git status` 调用固定加 `-c core.quotepath=false`。

### 5.2 坑二：`core.autocrlf` 在 Windows 上改写行尾（[A]）

生成 patch 时 git 反复告警 `LF will be replaced by CRLF the next time Git touches it`，说明本机 `core.autocrlf=true`。后果：**同一份代码在不同机器上产生不同字节的 patch**，`review` 的行号与内容可能对不上，快照指纹也不可比。

**处置**：所有 git 调用固定加 `-c core.autocrlf=false`（与 `quotepath` 一起放进一个常量 `GIT_SAFE_ARGS`）。

### 5.3 坑三：含空格的路径，`+++` 行尾会多一个 TAB（[A]）

```
+++ b/中文名 文件.py\t
```

`git` 在路径含空格时用 TAB 终止路径。**解析时必须 `rstrip("\t")`**，否则文件名带 `\t` 永远匹配不到真实文件。

### 5.4 未验证：进程树终止（[H]）

`utils.run_command` 目前是 `subprocess.run(timeout=)`，**超时只杀直接子进程，孙进程存活**（历史上已识别）。方案已知（POSIX `start_new_session` + `killpg`；Windows `CREATE_NEW_PROCESS_GROUP` + `taskkill /T /F /PID`），但**本轮未实测**。这条必须在 W0 落地并写测试，不能留到 W4。

### 5.5 stdout 编码问题在实践中被绕开了（[A]）

`pr-agent` 在 plain-diff 模式下会把结果**写文件**（`--output`/`--json-output`），并且它自己在 `_write_output` 里处理了 Windows cp1252 的 `UnicodeEncodeError` 回退。所以我们的适配器**不需要解析它的终端输出**——只读文件。这是选择文件输出而非 stdout 的一个实际收益。

---

## 6. U-6：diff-cover 在没有远端分支时怎么办

**结论：完全不是问题——它支持直接喂 diff 文件。**（[A]，源码 `diff_cover/git_diff.py` + `diff_cover/diff_cover_tool.py`）

```python
def diff_committed(self, compare_branch="origin/main"):
    diff_range = f"{compare_branch}{self.range_notation}HEAD"
    ... ["git", "-c", "diff.mnemonicprefix=no", "-c", "diff.noprefix=no",
         "diff", "--no-color", "--no-ext-diff", "-U0", diff_range]
    # except CommandError: if "unknown revision" → ValueError("Could not find the branch ...")
```

| 事实 | 值 | 等级 |
|---|---|---|
| `--compare-branch` 默认值 | `origin/main` | [A] |
| 接受什么 ref | 任何 git 能解析的 ref（分支、tag、**commit sha**）——不需要真存在"远端" | [A] |
| ref 不存在时 | 抛 `ValueError: Could not find the branch to compare to. Does '<x>' exist?` | [A] |
| **`--diff-file`** | 存在：直接读一段 patch，**完全不需要任何 ref** | [A] |
| `--diff-range-notation` | `...`（默认，三点）或 `..`（两点） | [A] |
| 其他有用开关 | `--include-untracked`、`--ignore-staged`、`--ignore-unstaged`、`--json-report`、`--markdown-report`、`--fail-under`、`--format` | [A] |

**推荐用法（与 review 模块共用同一份 patch，避免第二套 diff 语义）**：

```bash
diff-cover coverage.xml \
  --diff-file "<run_dir>/input/patch.diff" \
  --json-report "<run_dir>/runs/<run_id>/diff-cover.json"
```

**收益**：`verify` 与 `review` 共用同一个 patch 生成器，**两处看到的"变更集"必然一致**——否则"审查了 A 却测了 B"这种错配会静默发生。

---

## 7. U-7：Aider 真实版本与是否重新纳入

| 事实 | 值 | 等级 |
|---|---|---|
| PyPI 最新 | **0.86.2** | [A] |
| 最近五个版本 | 0.85.4 / 0.85.5 / 0.86.0 / 0.86.1 / 0.86.2 | [A] |
| `requires_python` | **`<3.13,>=3.10`** | [A] |
| 许可证 | Apache-2.0（classifier） | [A] |
| 上一轮"0.16.0"的来源 | 本机 `pip index versions` 的**过期镜像** | [A] |

**结论：不纳入第一批，且理由比上一轮更强。**

1. **它跑不了我们的 Python 3.13**（`requires_python <3.13`）。要用就得再建一个 3.10–3.12 的 venv——这不是"轻量适配"。
2. 它**会改工作区**，必须 `git worktree` 副本 + 前后双快照。而快照机制（`verify` 的 Snapshot）本身还没实现。
3. 版本线明码在 PyPI，**不需要"待核实"了**：这条从 [H] 降级为已确认的 [A] 排除理由。

**顺带一条流程改进**：**不再用 `pip index versions` 判断版本**。本次它给出 0.16.0 vs 真实 0.86.2 的偏差，说明本机 pip 源是镜像且可能严重滞后。统一改用 `https://pypi.org/pypi/<pkg>/json` 与 `npm view`。

---

## 8. 对上一轮结论的更正

| # | 上一轮说法 | 本轮结论 | 依据 |
|---|---|---|---|
| C-1 | "`git_provider=local` 可脱离 GitHub，关键待验证是入参" | **`local` 不可用**（要干净工作区 + 本地分支 + 写仓库根），正确入口是 **`plain-diff`** | [A] 两个 provider 源码 |
| C-2 | "`--pr_url` 填什么待验证" | **不需要 `--pr_url`**；用 `--diff-file` 或 `--stdin`，diff 模式自动切 provider | [A] `cli.py` |
| C-3 | "MarkItDown 许可证待核实（README 未标）" | **MIT / Microsoft**，LICENSE 文件为准 | [A] |
| C-4 | "aider-chat 索引 0.16.0，疑镜像滞后" | **确认为镜像滞后，真实 0.86.2**；且它不支持 3.13 | [A] |
| C-5 | "diff-cover 需要先有 `coverage.xml` + compare-branch" | 仍需 coverage.xml，但**不需要 compare-branch**，用 `--diff-file` 即可 | [A] |
| C-6 | "Playwright MCP 只提供 MCP 形态" | 仍成立；补充：它 pin 了 **playwright alpha** 且不依赖官方 MCP SDK | [A] |

---

## 9. 剩余未验证（进入编码前必须补，共 6 条）

| # | 事项 | 何时补 | 不补的后果 |
|---|---|---|---|
| V-1 | 真实调用一次 `pr-agent --diff-file ... review`（需 LLM key） | **W2 第一天** | 契约只到"源码级正确"，未证明端到端 |
| V-2 | pr-agent 遥测是否默认外发 | W2 第一天（断网跑一次） | 可能静默上传使用数据 |
| V-3 | `docling-tools models <sub>` 确切子命令 + 模型体积 | W3 第一天 | doctor 无法给准确指引 |
| V-4 | `@playwright/mcp` 与 stdlib 客户端真实握手 | W4 第一天 | 浏览器模块可能整体不可行 |
| V-5 | Windows 进程树终止（`taskkill /T /F`） | **W0**（不是 W4） | 超时后残留进程会污染后续快照 |
| V-6 | 非 ASCII 路径在 `pr-agent` 的 unidiff 解析中是否正确 | W2 第一天（用中文名文件做夹具） | 中文项目路径对不上 |

---

## 10. 一句话总结

> U-1 不再是阻塞项：**`plain-diff` + 自生成 patch + 文件输出**这条链路，每一环都已在源码或本机实测层面站得住。剩下的都是"装上跑一次"就能关掉的验证项，而不是需要重新设计的问题。
