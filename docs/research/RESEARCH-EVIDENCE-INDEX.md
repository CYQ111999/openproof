# 研究证据与来源索引

审计日期：**2026-12-13**　本索引服务于 `FINAL-RESEARCH-AUDIT.md` 等本轮审计报告。

> 目的：让后续开发者从任一结论追溯到具体证据。所有关键结论标注证据级别：
> **[A]** 已由源码 / 官方文档 / 实际运行验证；**[B]** 可信公开资料或实测，但未完成完整源码验证；
> **[C]** 分析推断或待验证假设。
> 本轮为独立审计，**未修改任何产品代码**，未执行第三方代码，未复制第三方源码。

---

## 1. 证据级别定义

| 级别 | 含义 | 本轮示例 |
|------|------|----------|
| [A] | 直接读到源码行 / 官方原文 / 本机实跑可复现 | gitleaks `detect.go:115` 函数签名；`EXCLUDE_DIRS` 不含产物目录；265 测试 OK |
| [B] | GitHub API / 第三方调查 / 文档站，未做完整源码或独立复现 | Stars/Forks；Veracode 45% 漏洞率；Claude Code hooks 官方文档 |
| [C] | 基于 [A]/[B] 的推断、架构建议、优先级判断 | "平台宜选独立进程架构"；"统一配置差异化为时过早" |

---

## 2. GitHub 元数据（采集 2026-12-13 20:21 GMT+8，GitHub REST API）

### 2.1 本轮重新采集（[B]，API 快照，会变化）

| 项目 | Stars | Forks | Open Issues | License(SPDX) | pushed_at | 采集方式 |
|------|-------|-------|-------------|---------------|-----------|----------|
| mksglu/context-mode | 38,416 | 2,749 | 26 | NOASSERTION(ELv2) | 2026-12-13 | API |
| gitleaks/gitleaks | 31,765 | 2,477 | 599 | MIT | 2026-12-09 | API |
| continuedev/continue | 36,667 | 5,634 | 877 | Apache-2.0 | 2026-12-09 | API |
| Aider-AI/aider | 50,456 | 5,178 | 2,044 | Apache-2.0 | 2026-05-22 | API |
| All-Hands-AI/OpenHands | 95,463 | 12,827 | 1,387 | MIT | 2026-12-13 | API（本轮新增） |
| cline/cline | 72,219 | 8,109 | 1,893 | Apache-2.0 | 2026-12-13 | API（本轮新增） |

### 2.2 上一轮采集、本轮未重复请求（受 API 配额限制，[B]）

来源：`GITHUB-OPEN-SOURCE-LANDSCAPE.md`（同为 2026-12-13 采集）。
semgrep 18,323★/LGPL-2.1；osv-scanner 11,766★/Apache-2.0；trivy 40,180★/Apache-2.0；
zizmor 7,301★/MIT；scorecard 5,921★/Apache-2.0；reviewdog 9,799★/MIT；opengrep 3,496★/LGPL-2.1。

### 2.3 关键数据矛盾（本轮独立发现，[A]）

| 项目 | 文档记录的"最近提交" | 权威 `/commits?per_page=1` | 本地 git log -1 | 结论 |
|------|---------------------|---------------------------|-----------------|------|
| gitleaks | 2026-12-09（`GITHUB-OPEN-SOURCE-LANDSCAPE.md`） | **2026-10-23** (5f6ec56c) | 2026-10-23 | **文档错误**：把 `pushed_at` 当提交时间；真实代码提交停滞约 2 个月 |
| continue | 2026-12-09（同上） | **2026-07-21** (5522c6f4) | 2026-07-20 | **文档错误**：真实默认分支提交停滞约 5 个月 |
| scorecard | 2026-12-11（同上） | **2026-12-08** (315fcf48) | 2026-12-08 | 文档偏差 3 天；pushed_at 非提交时间 |
| aider | 2026-05-22 | （未重复请求，配额） | 2026-05-22 | 一致：确认停滞约 7 个月 |

> 证据文件：`final-verification/audit2/`（本轮临时输出，gitignored）。
> 方法：GitHub `/commits?per_page=1` 返回默认分支最新提交；本地 `git -C <clone> log -1 --format=%ci`。
> **教训**：`pushed_at` 会被分支/tag/其他操作更新，不可作为"最近代码提交"指标。

### 2.4 生态地图遗漏（本轮独立发现，[B]）

前期 19 项目清单**遗漏两个高度相关项目**：
- **OpenHands 95,463★**（MIT）：AI 软件 Agent 平台，规模超过所有已研究对象。
- **Cline 72,219★**（Apache-2.0）：VS Code AI 编程 Agent，与"Agent Integration"直接相关。
二者均为 Agent 类而非"增强模块"类，是否纳入深度研究需决策（见 `MARKET-NEEDS-AND-USER-PAIN-POINTS.md`）。

---

## 3. 源码级证据（克隆副本，2026-12-13，[A]）

克隆位置：D 盘独立研究目录（未污染 OpenProof）。抽查复现如下：

| 项目 | 文件:行 | 前期文档声称 | 本轮抽查结果 | 判定 |
|------|---------|-------------|-------------|------|
| gitleaks | `detect/detect.go:115` | `NewDetector` | `func NewDetector(cfg config.Config) *Detector {` | ✅ 准确 |
| gitleaks | `detect/detect.go:208` | `DetectSource` | `func (d *Detector) DetectSource(...)` | ✅ 准确 |
| gitleaks | `detect/detect.go:270/371/580/823` | `Detect`/`detectRule`/`processRequiredRules`/`checkFindingAllowed` | 全部行号匹配 | ✅ 准确 |
| trivy | `pkg/fanal/artifact/artifact.go:87` | `type Artifact interface` | `type Artifact interface {` | ✅ 准确 |
| trivy | `pkg/scan/langpkg/scan.go:32`、`ospkg/scan.go:15` | `Scanner` 接口 | 均为 `type Scanner interface {` | ✅ 准确 |
| aider | `aider/repomap.py:42` | `RepoMap`（前期写"类定义"） | `class RepoMap:` 在 42 行 | ✅ 准确 |
| semgrep | `cli/tests` 文件数 | 2,332 | 2,332 | ✅ 准确 |
| opengrep | `tests` 文件数 | 12,906 | 12,906 | ✅ 准确 |

### 3.1 原文关键判断（[A]）

- **gitleaks feature-complete**：`README.md:12` 原文
  *"Gitleaks is feature complete. I'm not merging new features... security patches only. I'm shifting focus to Betterleaks"*。
- **context-mode 许可**：`README.md:23` 原文
  *"The plugin is free forever... under a source-available license"*；`LICENSE` 首行 `Elastic License 2.0 (ELv2)`；
  `README.md:9/606-616` 明确 Gateway 是独立订阅服务，plugin 本地免费。→ 前期"Source Available 非真正 OSS"判断准确。
- **MCP 架构 / Claude Code hooks / Cursor Plugins**：前期依据官方文档（WebFetch/WebSearch），本轮未重复抓取，
  标记为 [B]（文档站证据，未逐字复现），**不作为 [A]**。

---

## 4. OpenProof 当前状态证据（本机实跑，2026-12-13，[A]）

| 结论 | 证据/命令 | 结果 |
|------|-----------|------|
| 版本 0.1.0rc1 | `python -c "import openproof;print(openproof.__version__)"` | `0.1.0rc1` |
| dist 哈希未变 | `sha256sum dist/*` | wheel `e9762efa…f9f87`；sdist `46ecf8db…c33638` |
| 核心代码未改 | `ls -la openproof/scanner.py` | mtime `Dec 10 19:55`（secrets_scanner `Dec 10 16:44`） |
| 无 Git 仓库 | `ls -d .git` | No such file |
| 无 CI | `ls .github/workflows/` | No such file |
| 测试通过 | `python -m unittest discover -s tests >…` | `Ran 265 tests in 86.941s / OK (skipped=3)`，退出码 0 |
| 工具链缺失 | `command -v gitleaks/pytest/ruff/…` | 全部 MISSING；仅 `.tools/` 内有 gitleaks.exe/osv-scanner.exe |

### 4.1 D-1~D-5 独立复核（详见 `FINAL-RESEARCH-AUDIT.md` §4）

| 缺陷 | 当前状态 | 直接证据 | 判定 |
|------|----------|----------|------|
| D-1 fallback 截断/污染 | **仍存在** | `discover_source_files()` 实跑 300 文件：`final-verification/` 197、`audit-real-scan/` 12、`openproof/` **0**、`tests/` **0**；`EXCLUDE_DIRS` 18 项无产物目录 | ✅ 确认（高） |
| D-2 baseline 漂移 | **仍存在（设计特性）** | baseline 31 条 `rule=None`；内置认 31 / gitleaks 认 22（前期实测）；本轮工具缺失未重测 gitleaks | ✅ 确认（中，需治理） |
| D-3 osv 参数 | **仍存在** | `dependency_scanner.py:76/104` ERROR 路径；前期实测 `pyproject.toml` 输出非 JSON | ✅ 确认（中） |
| D-4 本机路径硬编码 | **仍存在** | `tests/test_phase3_safety.py:156/162/178/186/192/203` 含开发机绝对路径（形如 `<盘符>:/<用户目录>/工作文档/openproof/...`）及断言 | ✅ 确认（中，公开红线） |
| D-5 gitleaks 静默失败 false PASS | **证据不足，降级** | `_gitleaks_scan()` 有 rc∈{0,1} 检查、`report.is_file()`、JSON 解析、`not readable→SKIPPED`、`ERR|error=` 正则五重防护（`secrets_scanner.py:238-336`） | ⚠️ 仅为残余理论风险：工具返回合法空 JSON 且无 ERR 字样时才 false PASS |

> **本轮推翻/降级**：D-5 原报告称"理论 false PASS"，独立审计确认已有五重防护，
> 应将严重度从"中/低"降为"残余风险，需 10 类夹具验证后才能定级"。

---

## 5. 市场证据（WebSearch，采集 2026-12-13，[B]）

| 结论 | 来源 | 证据级别 |
|------|------|----------|
| 45% AI 生成代码样本含漏洞；XSS 失败率 86%、日志注入 88% | Veracode《GenAI 代码安全报告》2025/2026，经 tmtpost、unite.ai 转述 | [B] 转述，未读原报告 |
| AI 共同编写的 PR 安全问题最多 2.74 倍、问题多 1.7 倍 | CodeRabbit 470-PR 观察研究（320 AI 共写 / 150 纯人工），经 dromeas.ai/unite.ai 转述 | [B] 转述 |
| 仅 24% 开发者对 AI 高度信任（DORA 2025）；84% 使用/计划使用 AI 工具（SO 2025） | unite.ai 转述 Stack Overflow / Google Cloud DORA | [B] |
| 26.9% 生产代码由 AI 编写（LinearB/DX, 2026-02）；85% 开发者常用 AI 工具（JetBrains 2025, n=24,534） | dromeas.ai 转述 | [B] |
| 隐私泄露引发社区强烈反应：Grok Build 被曝静默上传仓库（含密钥）至云存储，HN/Reddit 热议 | xinstall.com / fxw.com.cn 报道 | [B] 媒体转述，非一手 HN 原帖 |
| 统一多工具配置痛点真实存在，但已有成熟方案 | CSDN `agents`（"One config to rule them all"）、MCP Gateway / MCP2Skill、GitHub paseo#5819 | [B] 有真实用户讨论，说明该赛道已有竞争 |

> 市场数据全部标注为 [B]：**未编造用户反馈/付费意愿/市场规模**；转述来源非一手报告，
> 若未来对外宣传必须回到一手报告核实。

---

## 6. 结论—证据映射表（供决策者快速定位）

| 结论 | 证据编号 | 级别 |
|------|----------|------|
| Gitleaks 已进入维护期，不宜作为长期核心依赖 | §3.1 README:12 | [A] |
| context-mode 为 source-available(ELv2)，不可复制代码 | §3.1 LICENSE/README:23 | [A] |
| 前期 GitHub 元数据把 pushed_at 误作提交时间 | §2.3 | [A] |
| 生态地图遗漏 OpenHands / Cline | §2.4 | [B] |
| D-1 扫描范围缺陷真实且严重 | §4.1 | [A] |
| D-5 证据不足，应降级 | §4.1 | [A] |
| 自检仅 1/4 检查执行，不可作安全证明 | `SELF_AUDIT_LIMITATIONS.md` §0-1；本轮 `command -v` | [A/B] |
| AI 代码可信验证存在真实需求 | §5 Veracode/CodeRabbit/DORA | [B] |
| "统一管理器"差异化主张证据不足（已有竞品） | §5 CSDN agents / MCP Gateway / paseo#5819 | [B] |
| 推荐"独立进程 + 轻量管理器 + 可选 MCP"架构 | `MODULAR-ARCHITECTURE-PROPOSAL.md` §2-4；本轮复核 | [C] |

---

## 7. 本轮验证命令汇总（可复现）

```bash
# GitHub 元数据
curl -s https://api.github.com/repos/<repo>            # stars/forks/license/pushed_at
curl -s https://api.github.com/repos/<repo>/commits?per_page=1   # 权威最近提交

# 本地 git 提交时间
git -C <clone> log -1 --format=%ci

# 源码行号抽查
sed -n '115p' gitleaks/detect/detect.go
sed -n '87p'  trivy/pkg/fanal/artifact/artifact.go

# OpenProof 状态
python -m unittest discover -s tests
sha256sum dist/*
grep -nE 'EXCLUDE_DIRS|MAX_FALLBACK_FILES' openproof/scanner.py
grep -nE 'D:[\\/]|workbuddy' tests/test_phase3_safety.py
```

> 注：GitHub API 有 60 次/小时未认证配额；本轮因配额仅 11 次剩余，对部分项目复用上一轮同日快照并明确标注（§2.2）。
