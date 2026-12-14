# OpenProof 公开发布准备报告

[English summary](#english-summary)

- 日期：2026-12-13
- 目标（已由项目所有者正式确认）：公开开源、公开宣传、让全球开发者免费获取/安装/使用。
- 本轮范围：**仅评估 + 必要的本地文档准备**。项目仍为纯本地，未初始化 Git。
- 项目路径：`<project-root>`（原交付说明中的机器专属绝对路径已脱敏；不影响任何结论）。

## 0. 严格限制遵守情况（外部操作）

| 操作 | 本轮状态 |
|---|---|
| 创建 GitHub 仓库 | 否 |
| 初始化项目 Git（git init） | 否 |
| Push / Tag / Release | 否 |
| PyPI 上传 | 否 |
| 社区宣传 / 发帖 | 否 |
| 上传文件到外部平台 | 否 |
| 付费行为 | 否 |

所有检查均在本地完成。未创建 `.git`，未联网发布。

---

## 1. 9 份 RC 审计档案逐份评估

评估对象为 `docs/RELEASE-0.1.0rc1/` 下 9 份档案。此前因"审计档案默认排除"的旧假设未充分评估；本轮逐份判断。

评估维度：① 适合公开 ② 隐私/本机信息 ③ 内部工作记录 ④ 公开价值 ⑤ 需否脱敏/改写 ⑥ 建议保留。

| # | 档案 | 适合公开 | 隐私/本机信息 | 内部工作记录 | 公开价值 | 需改写 | 建议 |
|---|---|---|---|---|---|---|---|
| 1 | `BILINGUAL-CONSISTENCY-AUDIT.md` | 是 | 无（仅 2026-12-13 日期、版本号） | 少量（审计方法描述） | 中：证明中英语义一致、未验证项对称标注 | 否 | 保留 |
| 2 | `FINAL-PACKAGE-VERIFICATION.md` | 是 | 仅 mtime `2026-12-13 16:52:28` 与 Windows 11 / CPython 3.13.x 环境描述，非个人信息 | 少量 | **高**：诚实披露"内容可复现但字节级不可复现"，反夸大 | 否 | 保留 |
| 3 | `KNOWN-LIMITATIONS.md` | 是 | 无（CPython 3.13.14 为版本标识，非隐私） | 无 | **很高**：完整列出未验证/未实现项，直接服务外部用户 | 否 | 保留，并建议在 README 显著链接 |
| 4 | `PACKAGE-INTEGRITY.md` | 是（已标 superseded） | 仅构建日期/系统/Cpython 版本 | 少量 | 中：历史构建证据 + 可复现性教训 | **是**：superseded 注记中 sdist 写成 `224,795 B`（实际 `224,784 B`）、权威来源指向已被取代的 `FINAL-PUBLIC-RELEASE-REPORT.md` | 本轮已修正 |
| 5 | `PRE-PUBLICATION-DECISION.md` | 是（已加注记） | 无真实隐私；含"A/B/C/D 门"评级措辞 | 较多（授权门、私有仓优先策略） | 中：解释各步骤为何独立授权 | **是**：旧"私有仓优先"策略已被用户新目标（直接公开）取代 | 本轮已加 supersession 注记 |
| 6 | `PUBLIC-FILE-MANIFEST.md` | 是 | 仅占位符路径 `C:\Users\<name>` 与合成凭据，已验证 | 中（审计方法、快照计数） | **高**：说明哪些文件公开/排除、隐私扫描口径 | 否（计数已在本轮前修正为 14,046/126/13,920） | 保留 |
| 7 | `RELEASE-CHECKLIST.md` | 是 | 无 | 中（STATUS 清单、外部操作授权清单） | 中：逐项 VERIFIED/STATIC/NOT VERIFIED 区分 | **是**：旧的 `.git` 夹具描述已过时；链接数 70 已过时 | 本轮已修正两处 |
| 8 | `SECURITY-BOUNDARIES.md` | 是 | 无 | 无 | **很高**：面向新用户的能力边界说明 | 否 | 保留，并建议在 README 显著链接 |
| 9 | `TEST-RESULTS.md` | 是 | 无（测试机为 Windows 11 / CPython 3.13.14，公开诚实） | 低 | 高：265 unittest / 262 pytest 等真实结果 | **是**：声称日志在"source repository"但 `audit-real-scan/` 已被 gitignore，外部 clone 看不到 | 本轮已修正措辞 |

### 结论

- **9 份全部建议保留在公开仓库**。无真实凭据、无真实个人身份信息、无本机绝对路径外泄；均有透明度价值（尤其 `KNOWN-LIMITATIONS`、`SECURITY-BOUNDARIES`、`FINAL-PACKAGE-VERIFICATION`、`PUBLIC-FILE-MANIFEST`）。
- 不因"审计档案"身份而删除：它们解释了契约（退出码、报告写入、baseline、隐私）为何如此设计，是贡献者的有效证据。
- 明确区分：含"历史审计过程/授权门"叙述 ≠ 不适合公开；只要不泄露真实隐私、不误导外部读者，即可保留并加注记。

### 本轮对 9 份档案的实际修改（仅本地）

1. `PACKAGE-INTEGRITY.md`：superseded 注记的 sdist 尺寸 `224,795 B` → `224,784 B`；权威来源改指 `FINAL-PACKAGE-VERIFICATION.md`。
2. `PRE-PUBLICATION-DECISION.md`：顶部加 supersession 注记，说明旧私有仓优先门已被"直接公开"新目标取代，A–E 独立方案见本报告。
3. `RELEASE-CHECKLIST.md`：过时的 `fixtures/sample-project/.git/` 行改为 RESOLVED；链接数 `70` → `205`（注明为不同快照）。
4. `TEST-RESULTS.md`：澄清 `audit-real-scan/final/` 为 gitignored 本机证据、不在公开仓库/sdist/wheel 中，命令与 `tests/` 才是可复现真相。

上述 4 份均位于 `MANIFEST.in` 的 `prune docs/RELEASE-0.1.0rc1` 范围内，**不影响 dist 哈希**（已复核：wheel `e9762efa…06f9f87`、sdist `46ecf8db…33638` 未变）。

---

## 2. 公开发布前 10 项检查

| # | 检查项 | 结论 | 证据 / 说明 |
|---|---|---|---|
| 1 | README 中英是否让陌生开发者快速理解 | **通过** | README 20 节 × 中英；`## English` / `## 简体中文` 顶部导航；概览/特性/安装/快速开始/退出码/限制齐备。 |
| 2 | 安装步骤可在干净环境执行 | **通过** | 本轮新建干净 venv 安装 wheel 成功；`openproof --version` = `0.1.0rc1`。sdist 需 `--no-build-isolation`（离线场景），已如实标注。 |
| 3 | 快速开始示例真实可运行 | **通过** | 实跑：写入合成 AWS key → `openproof scan . --output reports` 退出 1 / CRITICAL / BLOCK，两份报告写出；默认报告路径为 `<redacted-project-path>`，无真实路径。 |
| 4 | CLI 参数 / 退出码 / 风险等级准确 | **通过** | 实测 `--help` 与文档逐项一致：`--base --format --output --no-report --fail-on --fail-on-incomplete --no-baseline --include-path --no-path`；退出码 0–5 与 `exit_codes.py` 一致；风险等级 CRITICAL/HIGH/MEDIUM/LOW。 |
| 5 | CI/CD 示例完整 | **部分通过，有真实发现** | README §14 与用户指南中英版均含完整、可解析的 workflow 示例（捕获 0–5 退出码、上传报告、原码重抛）。但 **仓库内无 `.github/workflows/` 实际文件**。另发现：`scan . --fail-on high` 在无 base 的 push 场景会扫到审计文档中引用的合成 key（未入 baseline）而退出 1；git-diff（`--base`）与包级扫描退出 0。详见方案 B。 |
| 6 | License / CONTRIBUTING / SECURITY 齐全 | **通过** | Apache-2.0 `LICENSE` 全文；`CONTRIBUTING.md`、`SECURITY.md` 双语；`LICENSE-DECISION.md` 说明选型。 |
| 7 | Issue / PR 模板适合外部开发者 | **通过** | `.github/ISSUE_TEMPLATE/{bug_report,feature_request}.md`、`config.yml`（`blank_issues_enabled: false`）、`.github/PULL_REQUEST_TEMPLATE.md`（含"无测试被删/削弱""无绝对路径/凭据"勾选项）。模板未在真实仓库演练，如实标注。 |
| 8 | 清晰版本号与变更记录 | **通过** | `0.1.0rc1` 在 `pyproject.toml`/`__init__.py`/CLI/README/CHANGELOG/ROADMAP 一致；`CHANGELOG.md` 双语含 `[0.1.0rc1] - 2026-12-10` 与 `[0.1.0] - unreleased`。 |
| 9 | 公开演示与宣传材料 | **已准备，未发布** | `docs/launch/` 12 文件（简介/topics/发布说明/社区帖/demo/FAQ/贡献者说明，中英）+ `demo.sh` 可执行；用词政策禁止夸大。状态为 prepared-not-published。 |
| 10 | 明确说明未验证平台与功能 | **通过，且突出** | README §17/用户指南/`KNOWN-LIMITATIONS.md`/`SECURITY-BOUNDARIES.md` 均列明：仅 Windows 11 + CPython 3.13 实测；Linux/macOS、Python 3.9–3.12、PyPy、GitHub Actions 在线、ESLint 未验证；无第三方安全审计。 |

### 补充核验

- 相对链接：205 条，0 断链（本轮重算）。
- 9 份档案隐私扫描：真实凭据 0、真实用户名 0、电话/密码字面量 0、非占位符 Windows 路径 0。命中的均为合成测试数据或占位符。
- 干净 venv 的 unittest 全量通过（退出 0）。
- dist 产物哈希复核未变。

---

## 3. 发布策略：五个独立方案（不捆绑）

每一步都需**单独授权**；前一步完成不代表后一步获授权。

### A. GitHub 公开仓库创建与首次提交

- **前置条件**：用户明确授权"创建公开仓库 + 首次提交"；本轮评估结论（无阻断性隐私/安全缺陷、9 份档案已处理、10 项检查通过或有据可查的缺口）。
- **风险**：
  - 公开瞬间即对外可见：必须提交前再扫一次暂存内容。
  - 缓存增长：`total/excluded` 为时点诊断值，唯一稳定规划数是公开文件集；本轮新增本报告后公开集为 **127**（126 + 本报告），此前 9 份档案的内容修改不改变文件数。
  - `fixtures/sample-project/.git/` 须保持移出状态（否则 gitlink 破坏夹具）。
- **步骤**：
  1. 用户授权后，本地 `git init`（本轮未做）。
  2. `git status --short` 确认仅预期文件出现、无 `final-verification/`。
  3. `git add -A` 确认无 "embedded git repository" 警告。
  4. `git diff --cached --stat` 核对文件数 ≈127，并对暂存内容再扫真实密钥/本机路径。
  5. 首次提交；**先不 push**（push 归入方案 B 的 CI 验证前置）。

### B. GitHub Actions 真实 CI 验证

- **前置条件**：A 完成并 push 默认分支；用户授权"配置并运行真实 CI"；决定 workflow 扫描口径（见风险）。
- **风险**：
  - README 中的示例采用 `scan . --fail-on high`；在 push（无 `github.base_ref`）时会全仓扫描，命中审计文档里引用的合成 key（这些字符串是文档示例、未入 baseline），**退出 1 导致 CI 失败**。本轮实测：全仓 `--fail-on high` 退出 1（8 项有效发现，均在文档/临时目录）；`--base` git-diff 扫描与 `scan openproof` 包级扫描退出 0。
  - 首次真实在线运行从未做过；Linux 上路径脱敏、CRLF（无 `.gitattributes`）、Python 版本差异均为未验证项。
  - 6/22 wheel 条目时间戳导致归档字节不可复现（不影响 CI，影响 Release）。
- **步骤（建议，待授权后落地）**：
  1. 先以 `pull_request` + `--base origin/${{ github.base_ref }}` 触发（diff 模式，规避文档示例命中）。
  2. 或新增独立 job 仅 `openproof scan openproof --fail-on high`（包级，退出 0）。
  3. 保留 README 示例的 0–5 退出码捕获 + `if: always()` 上传报告 + 原码重抛结构。
  4. 首次真实运行通过后再谈 Tag/Release；若不通过，先修口径而非放宽阈值或删测试。
  5. 本报告不落地 `.github/workflows/*.yml`：它会改变已审计的公开文件集，应作为方案 B 授权后的独立动作。

### C. v0.1.0rc1 Release

- **前置条件**：B 的首次真实 CI 通过；用户授权创建 Tag 与 Release；版本签字确认。
- **风险**：
  - 字节级可复现未实现：发布归档 SHA 每次构建不同；下游只能按逐文件哈希核对。需在 Release Notes 明示。
  - 归档哈希 `e9762efa…06f9f87` / `46ecf8db…33638` 绑定当前 `dist/`；若重新构建需重算。
- **步骤**：
  1. 用 `README`/`docs/launch/05-first-release-notes.md` 作为 Release Notes 基础，保留 Limitations。
  2. 建 Tag `v0.1.0rc1`（仅在授权后）。
  3. 附加当前 wheel + sdist，附 SHA-256 与"按文件哈希核验"说明。
  4. 不在 Release 中宣称多平台/第三方审计。

### D. PyPI 发布

- **前置条件**：C 完成；用户授权；PyPI 账号与发布方式（Trusted Publishing 或 API token）决定。
- **风险**：
  - PyPI 名称可用性、是否已被占用**未核查**（本轮不联网）。
  - Trusted Publishing 需在仓库端配置 OIDC，属外部动作。
  - sdist 在在线环境的正常构建（`--no-build-isolation`）未实测，仅在离线 + 本地依赖下装成。
  - RC 版本（`0.1.0rc1`）会出现在 PyPI；需确认是否接受。
- **步骤**：
  1. 授权后先查名称可用性。
  2. 用 `twine check dist/*` 校验元数据。
  3. 先在 TestPyPI 试发（若用户接受该外部动作），再正式发布。
  4. 发布后核对安装：`pip install openproof==0.1.0rc1` 与 `--version`。

### E. 社区宣传

- **前置条件**：用户明确授权"对外宣传"；建议 A–D 至少完成到 C。
- **风险**：
  - 夸大风险：`docs/launch/` 已有用词政策，禁止"发现所有漏洞/保证安全/生产就绪/多平台/被 N 人使用"等。
  - 未验证平台须同步说明，否则易被社区质疑。
- **步骤**：
  1. 从 `docs/launch/` 选用已准备稿（简介、社区帖、FAQ、贡献者说明），按实际发布状态替换"尚未发布"措辞。
  2. 只陈述可追溯事实：纯标准库、零运行时依赖、本地优先、记录实际运行过的检查、稳定退出码。
  3. 发布渠道与时间由用户逐项授权，不自动发帖。

---

## 4. 当前状态与等待事项

- 项目状态：**本地完成，未发布**。9 份 RC 档案已逐份评估并保留；4 份做了最小必要修正；10 项检查完成（CI 真实运行是唯一未闭环项，已归入方案 B）。
- 下一步需用户明确授权的具体动作（可单选/多选，互不捆绑）：
  - A：创建公开仓库 + 首次提交
  - B：push + 配置并运行真实 GitHub Actions CI
  - C：Tag + Release
  - D：PyPI（含名称核查/TestPyPI）
  - E：社区宣传
- 本报告本身为本地新增文档，公开集由 126 增至 **127**；若用户不希望本报告随首次提交公开，可在 A 步骤中将其加入 `.gitignore`（届时公开集回到 126）。

---

<a id="english-summary"></a>

## English summary

Goal confirmed by the owner: **public open-source repository, public promotion, free global access/install/use**. This round was evaluation + necessary local doc prep only — **no repo, git init, push, tag, release, PyPI, announcement, upload, or paid action** occurred.

- **9 RC audit archives**: all kept. No real credentials, personal identifiers, or leaked local paths. Four given minimal fixes (stale sdist size + pointer in `PACKAGE-INTEGRITY`; supersession note in `PRE-PUBLICATION-DECISION`; stale `.git` fixture + link count in `RELEASE-CHECKLIST`; gitignored-log wording in `TEST-RESULTS`). Archive edits are pruned from packages, so dist hashes are unchanged.
- **10 pre-publication checks**: 9 pass; CI item has a real gap — no `.github/workflows/` file, and whole-repo `scan . --fail-on high` exits 1 on synthetic keys quoted in audit docs (git-diff/package scans exit 0). Handled in plan B.
- **Five independent plans** A–E with prerequisites, risks and steps; none bundled. Each needs separate authorization.
- Public file set is now **127** (126 + this report) unless this report is gitignored at commit time.

Awaiting user review and per-step authorization.
