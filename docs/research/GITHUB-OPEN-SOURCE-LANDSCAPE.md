# GitHub 开源生态地图与项目分级

研究日期：**2026-12-13**　证据级别：[A] 源码/官方仓库文件；[B] GitHub API/公开数据；[C] 分析推断
研究范围：第一批 8 个项目 + AI 上下文/Agent 接入/测试/审查补充候选，共 **19 个仓库**。
所有第三方仓库克隆在 D 盘独立研究目录，**未污染 OpenProof 项目**；本轮未执行第三方代码、未复制任何第三方源码。

> 数据采集方法：GitHub REST API（stars/forks/license/pushed_at/created_at/releases/commits），
> 采集日 2026-12-13；本地 `git clone --depth 1` 后阅读 README/LICENSE/目录/核心文件/CI。
> commits_30d 通过 API `since` 参数取数；`100` 表示达到 `per_page=100` 上限（实际更多），
> `0` 表示 API 返回空（与 pushed_at 矛盾处已标注，见 §3 数据局限）。

---

## 1. 第一批重点项目分级（用户指定 8 个）

| 项目 | Stars | Forks | License | 最近提交 | 最新 Release | 30d提交 | 分级 | 核心技术与研究价值 |
|------|-------|-------|---------|----------|--------------|---------|------|-------------------|
| gitleaks/gitleaks | 31,765 | 2,477 | MIT | 2026-12-09 | v8.30.1 (2026-03-21) | 0¹ | **A** | Go 正则检测引擎；`Detector.DetectSource`、熵值、baseline.go。OpenProof 直接调用对象 |
| semgrep/semgrep | 18,323 | 1,253 | LGPL-2.1 | 2026-12-11 | v1.189.0 (2026-12-09) | 73 | **A** | OCaml SAST 引擎，跨函数污点追踪；2332 测试文件；Python CLI |
| google/osv-scanner | 11,766 | 900 | Apache-2.0 | 2026-12-12 | v2.7.1 (2026-11-09) | 56 | **A** | Go 多生态漏洞扫描；exit code 语义；OpenProof 直接调用对象 |
| aquasecurity/trivy | 40,180 | 1,029 | Apache-2.0 | 2026-12-11 | v0.77.0 (2026-12-01) | 64 | **A** | Go 统一扫描器；`Artifact`/`Scanner` 接口+`pkg/plugin`/`pkg/module`，架构参考价值最高 [A] |
| zizmorcore/zizmor | 7,301 | 302 | MIT | 2026-12-10 | v1.33.1 (2026-11-22) | 41 | **A** | Rust + tree-sitter 分析 GitHub Actions；`yamlpatch` 自动修复；CI 安全模块最佳参考 |
| ossf/scorecard | 5,921 | 819 | Apache-2.0 | 2026-12-11 | v5.7.0 (2026-11-19) | 24 | **B** | Go 供应链评分；checks/ 检查器注册模式；`ARCHITECTURE.md` 公开 [A] |
| reviewdog/reviewdog | 9,799 | 520 | MIT | 2026-12-13 | v0.21.3 (2026-11-07) | 100+ | **A** | Go 审查结果结构化：diff 解析、注释器、fail_level；SARIF 严重度映射 [A] |
| opengrep/opengrep | 3,496 | 307 | LGPL-2.1 | 2026-12-11 | v2.1.0 (2026-11-25) | 100+ | **B** | Semgrep 商业联盟分叉；30+ 语言，SARIF 输出，多平台 CI（含 Windows 路径回归）[A] |

¹ gitleaks API 30d commits 返回 0，但 pushed_at=2026-12-09 且 README 明示 feature-complete（仅安全补丁）。二者矛盾原因未核实，标注为数据局限。

---

## 2. 补充研究方向分级

### A. AI 上下文管理

| 项目 | Stars | Forks | License | 最近提交 | 分级 | 差异点（相对 Context Mode） |
|------|-------|-------|---------|----------|------|---------------------------|
| mksglu/context-mode | 38,400 | 2,748 | ELv2(NOASSERTION) | 2026-12-13 | A（已有源码报告） | SQLite FTS5 + BM25/RRF + 会话时间线；hooks fail-open；本地插件免费/Gateway 收费 [A] |
| Aider-AI/aider | 50,456 | 5,178 | Apache-2.0 | **2026-05-22**（停滞约7个月） | B | `aider/repomap.py`：tree-sitter + diskcache + PageRank 式符号图，不是 FTS 全文；CLI 结对编程 [A] |
| continuedev/continue | 36,666 | 5,634 | Apache-2.0 | 2026-12-09 | B | TypeScript `core/autocomplete/context/ContextRetrievalService.ts` + ranking；IDE 插件+Agent；最近 release v2.0.0-vscode (2026-06-19) [A] |

### B. Agent 接入基础设施

| 项目/机制 | 数据 | 分级 | 官方证据要点 |
|-----------|------|------|-------------|
| modelcontextprotocol/servers | 92,813 stars / 12,065 forks / 2026-12-13 提交 | A | 官方参考实现（非生产级）；Python SDK 存在；Host-Client-Server + JSON-RPC 2.0 + STDIO/Streamable HTTP [A] |
| Claude Code Hooks | 官方文档 | A | 用户定义 shell 命令；`PostToolUse` matcher `Edit\|Write`；JSON 事件 schema；支持 MCP tool hooks [A] |
| Cursor Plugins | 官方文档 | A | **Agent Plugins 开放标准**：rules/skills/agents/commands/MCP servers/hooks 打成一个可分发 bundle [A] |
| Windsurf Cascade | 官方博客 | B | `.windsurf/rules` 多规则文件 + MCP Plugin Store + 命令 allow/deny 列表 [B] |
| Codex CLI | 官方支持 MCP（见 context-mode 研究） | C | 本轮未做源码级验证，仅列为适配目标 |

### C. 测试与审查生态（竞品/参考）

| 项目 | Stars | License | 最近提交 | 分级 | 备注 |
|------|-------|---------|----------|------|------|
| qodo-ai/pr-agent | 17,043 | MIT | 2026-12-07 | B | AI PR Review 品类参照系，依赖 LLM API [B] |
| betterleaks/betterleaks | 3,319 | MIT | 2026-12-13 | C | gitleaks 作者新项目，值得下轮跟踪 |
| jma49/Open-CR-Agent | 4 | Apache-2.0 | 2026-12-08 | C | "先核实再开口"、SARIF、退出码稳定；理念值得借鉴但社区极小 |
| Drzymek92/ai-test-pilot | 1 | MIT | 2026-06-28 | C | LLM 只输出 schema-validated JSON，不直接生成自由代码——防幻觉设计可借鉴 |
| dannicolau7/ai-testing-agent | 1 | MIT | 2026-12-06 | C | 需求→pytest→失败回溯给 Claude；依赖 ANTHROPIC_API_KEY |
| lavyoung/ai-code-review | 1 | MIT | 2026-09-15 | C | "grounded→verified"证据分级、只采纳定位到新增行的 SARIF |
| codecoradev/cora-review-action | 1 | - | 2026-11-24 | C | BYOK、SARIF、SHA-256 校验 |

---

## 3. 数据局限与可信度说明

- [B] Star/Fork/Release 为 2026-12-13 API 快照，**会随时间变化**；分级依据包含活跃度、架构相关性与许可证，非单纯 Star。
- commits_30d 的 `0`（gitleaks/continue/aider）需谨慎：aider 与 pushed_at 一致（确认停滞）；gitleaks/continue 与 pushed_at 矛盾，
  可能因默认分支/API 分页差异，**未据此断言项目死亡**。
- OpenSSF Scorecard 与 opengrep 未做完整源码级阅读（B 级），仅架构文档 + 目录 + README + CI 清单。
- 未安装/执行任何第三方工具；对 gitleaks/osv-scanner 的认知部分来自 OpenProof 上一轮自检实测（见 `SELF_AUDIT_LIMITATIONS.md`）。

---

## 4. 分级结论

- **A 类（源码级已研究）**：gitleaks、semgrep、osv-scanner、trivy、zizmor、reviewdog、context-mode（已有报告）、MCP servers + 官方文档。
- **B 类（架构/核心实现研究）**：scorecard、opengrep、aider、continue、pr-agent。
- **C 类（初筛储备）**：betterleaks、Open-CR-Agent、ai-test-pilot、ai-testing-agent、ai-code-review、cora-review-action、Codex CLI。

---

## 5. 后续双语化需求

本文件为研究文档，中文为主。**若未来公开到仓库，需补英文摘要（项目表可保留原文名称）**，
尤其 §4 分级结论和 §3 数据局限说明。
