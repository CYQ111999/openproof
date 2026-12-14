# OpenProof 与优秀开源项目的真实差距与差异化

研究日期：2026-12-13　证据：[A] 源码/文件确认；[B] 实测/API；[C] 分析推断
配套：`GITHUB-OPEN-SOURCE-LANDSCAPE.md`、`OPEN-SOURCE-DEEP-DIVE.md`、`SELF_AUDIT_LIMITATIONS.md`

> 原则：不因竞品功能多就否定 OpenProof；先确认 OpenProof 真正有什么、什么经过测试、什么依赖外部工具。

---

## 1. OpenProof 已有能力（重新核对，非引用旧报告）[A/B]

| 能力 | 真实状态 | 证据 |
|------|----------|------|
| 五类检查编排 | 已实现 | `scanner.py::run_scan()`：git/secrets/static/dependencies/tests |
| Secret Detection | 已实现：9 条内置正则 + gitleaks 适配器 + dotenv 规则 + 严重度映射 | `secrets_scanner.py`；gitleaks `aws-access-token`→CRITICAL |
| 静态分析 | 已实现：ruff/bandit/go vet/eslint 适配器（**工具非内置**） | `static_analyzer.py` |
| 依赖审计 | 已实现：npm audit/pip-audit/osv-scanner 适配器（**工具非内置**） | `dependency_scanner.py` |
| Git Diff | 已实现：porcelain -z + base diff，只读；排除生成报告 | `git_analyzer.py` |
| 测试执行 | 已实现：白名单命令、超时、rc 语义区分 | `test_runner.py` |
| Baseline | 已实现：路径+整行 SHA-256、冲突 fail-closed、只影响 secrets | `baseline.py` |
| 风险评级 | 已实现：worst-dimension-wins、coverage 独立计算 | `risk_engine.py` |
| JSON/Markdown 报告 | 已实现：schema_version 1.0；暂存+fsync+原子替换+回滚 | `report_generator.py`、`report_io.py` |
| 退出码门禁 | 已实现：0–5，`--fail-on`，`--fail-on-incomplete` | `exit_codes.py`，39 专项测试 |
| 路径脱敏 | 已实现：默认全字段脱敏 | `privacy.py` |
| 双语文档 | 已实现：README 20×2 节、user-guide 16×2、launch 材料 | 实际文件 |
| 零运行时依赖 | 已实现：`dependencies = []`，setuptools 离线可构建 | `pyproject.toml` |

**实际测试**：16 个测试文件、逾 240 个测试方法，覆盖 exit codes、baseline、gitdiff-e2e、报告写入等（上轮实测 unittest 全通过）[B]。

---

## 2. 真实差距（相对竞品，按对平台战略的影响排序）

| 差距 | 竞品参照 | 严重度 | 是否必须补 | 依据 |
|------|----------|--------|-----------|------|
| **自检可信度不足** | Context Mode（golden tests + 网络守卫 + 每日基准） | 高 | **必须，前置条件** | 自检实测只执行 1/4 检查；D-1~D-5 缺陷 [A/B] |
| **无真实 CI** | 全部 A 类项目都有多平台 workflows | 高 | 必须（后续单独授权） | `.github/workflows/` 不存在 [A] |
| 外部工具非内置 | gitleaks 单二进制 / trivy 单工具 | 中 | 视定位：保持"可选工具适配器"即可 | `pyproject.toml` 零依赖 [A] |
| 无 doctor/update/remove | Context Mode 的 setup/repair/doctor | 中 | 平台阶段需要 | CLI 只有 scan [A] |
| 无 MCP / Agent Adapter | MCP + Cursor Plugins 开放标准 | 中 | 平台阶段按证据决策 | 无相关源码 [A] |
| 无项目索引/上下文检索 | aider RepoMap / context-mode FTS5 | 低（定位不同） | Context 模块单独评估 | 无相关源码 [A] |
| 无 SARIF 输出 | reviewdog / pr-agent / cora | 中 | 建议采纳（互操作） | 报告仅 JSON/MD [A] |
| 无 CI/CD 配置检查 | zizmor | 低-中 | 平台 Security 模块可扩展 | 无相关源码 [A] |
| 无修复后二次验证闭环 | ocra / pr-agent | 低 | Workflow 阶段评估 | 当前单次 scan [A] |
| 多平台未验证 | opengrep 的 Windows 路径回归 CI | 中 | P1 | 仅 Windows 实测 [B] |

---

## 3. 哪些能力依赖外部工具（关键边界）[A]

| 检查 | 外部工具 | 缺失时 | OpenProof 自身提供 |
|------|----------|--------|--------------------|
| secrets | gitleaks（可选） | 回退内置正则 | 9 模式 + dotenv + 脱敏 |
| static | ruff/bandit/eslint/go vet | SKIPPED | 适配器 + 严重度映射 |
| dependencies | pip-audit/npm audit/osv-scanner | SKIPPED | 多 manifest 编排 + ERROR 语义 |
| tests | pytest/go test/npm test | SKIPPED | 白名单安全策略 + rc 解析 |
| git | git（必需于 diff 场景） | SKIPPED→fallback | 只读分析 |

**结论**：OpenProof 的核心价值是**编排 + 证据 + 门禁 + 隐私**，不是"自己实现所有检测器"。
这与"平台调用成熟工具"的战略天然一致 [C]。

---

## 4. 假 PASS 风险现状（自检研究结论摘要）[A/B]

见 `docs/SELF_AUDIT_LIMITATIONS.md` 与 `docs/research/SELF_AUDIT_AND_INDEPENDENT_VERIFICATION.md`：
- L1：fallback 300 文件截断 + 本机产物目录未排除 → 源码 0 入扫（高）；
- L2：baseline 随检测器漂移（gitleaks 认 22，内置认 31）；
- L3：审计文档新引用假 key 未纳入 baseline（1 CRITICAL）；
- L4：osv-scanner 参数不支持 pyproject.toml；
- L5：gitleaks 静默失败理论 false PASS。

**这些缺陷不改变 CLI 契约或风险等级定义，修复应作为平台化的前置条件**。

---

## 5. 差异化定位（有证据支撑）[B/C]

1. **零依赖 + 本地优先 + 零上传**：与 pr-agent/ai-code-review/cora 等依赖 LLM API 的 AI Review 工具形成明确分野 [B]。
2. **证据化而非结论化**：每项检查显式 PASS/SKIPPED/FAIL/ERROR + coverage + baseline 明细，
   竞品多给出"审查意见"而非"检查执行证据" [A/C]。
3. **稳定机器接口**：JSON schema 1.0 + exit code 0–5 + `--fail-on`，
   适合 Agent 读取后二次验证（context-mode 研究报告 §4.2 已论证）[A]。
4. **Apache-2.0**：相较 Context Mode ELv2 和 Semgrep/Opengrep LGPL-2.1，
   对下游商业使用与平台集成更友好 [A]。
5. **互补位置**：Context 类工具解决"喂什么给模型"，OpenProof 解决"模型产出的代码能否信"，
   两者在同一工作流串联而非替代 [C]。

---

## 6. 竞争最激烈 vs 存在缺口的方向 [B/C]

| 方向 | 竞争强度 | 证据 | OpenProof 机会 |
|------|----------|------|----------------|
| AI PR Review | 极高 | pr-agent 17k、CodeRabbit 商业、多个 SARIF Action | 不做通用 Review，只做"验证证据" |
| AI 测试生成 | 中-高（依赖 LLM） | 搜索发现多个新项目，多需 API key | Testing 模块优先"执行+失败反馈"，测试生成非必需 |
| Secret/SAST/依赖扫描 | 极高（成熟工具） | gitleaks/trivy/semgrep/osv 均成熟 | 做编排与门禁，不自研检测器 |
| **本地可审计的验证证据层** | 低 | 未发现同类"零依赖本地验证+稳定退出码+baseline"组合 [C] | **核心差异化** |
| **多 Agent 安装的本地增强模块** | 中 | Cursor Plugins 开放标准刚出现、MCP 官方 servers 仅参考实现 | 平台化窗口期 [C] |

---

## 7. 用户为什么装我们，而不是直接用现有工具 [C]

- 直接用 gitleaks：只能查密钥，无法把静态/依赖/测试/基线统一成一份可机读证据和 CI 门禁。
- 直接用 trivy：覆盖广但需要独立部署；无"AI 生成代码变更范围 + baseline 认可"这一层。
- 直接用 AI Review：需要 API key、上传代码、结论不可本地复核。
- OpenProof：一次安装、本地运行、拒绝上传、显式标注未执行项——**适合作为 AI 编程流程中的可信闸门**。

---

## 8. 后续双语化需求

本文件中文为主；若未来公开，§5 差异化与 §7 用户价值需提供英文版（宣传材料的一部分）。
