# AI 编程增强平台产品战略

研究日期：2026-12-13　证据：[A] 源码/官方；[B] API/实测；[C] 推断
前置：`SELF_AUDIT_LIMITATIONS.md`（自检可信度为架构前置条件）、`COMPETITIVE-GAP-ANALYSIS.md`

---

## 1. 定位（用户给定，经证据评估后确认）[A/C]

**一个模块化、可本地运行、可一键部署的 AI 编程增强平台。**
不替代 Cursor/Claude Code/Codex/Windsurf，而是让它们获得额外能力。

评估结论：**定位合理，但需三条硬约束** [C]：
1. **垂直能力先行**：OpenProof 自身可信度（自检 D-1~D-5、CI、基准）未达标前，不启动平台化；
2. **模块独立可用**：任何模块单独安装/运行必须有完整价值，不依赖平台；
3. **平台是可选增强层**：用户只用 OpenProof CLI 也应得到完整功能。

---

## 2. 目标用户 [C]

| 优先级 | 用户 | 痛点 | 提供的价值 |
|--------|------|------|-----------|
| P0 | 使用 AI 编程工具的个人开发者 | AI 产出代码未经本地验证；担心密钥泄漏 | Security 模块：一次命令得到可信证据 |
| P1 | 小团队 Tech Lead / CI 维护者 | 无法把 AI 代码验证纳入 CI 门禁 | 稳定退出码 + JSON + baseline 团队共识 |
| P2 | 多工具切换的开发者 | Cursor/Claude Code/Codex 配置重复 | 一次配置、多 Agent Adapter |
| P3 | 插件开发者 | 无开放的本地增强模块分发标准 | 第三方模块生态（远期） |

---

## 3. 产品边界（明确不做什么）[C]

- 不做 LLM 提供方、不做代码生成模型。
- 不做通用 AI Code Review（竞品密集且依赖付费 API）。
- 不上传用户源码、不依赖付费 API、不强制联网。
- 不把 OpenProof 重写成 Node/TypeScript；核心保持 Python 零依赖（证据：MCP 有 Python SDK [A]，换栈无收益证据）。
- 不在自检可信度未达标前承诺"安全认证"。

---

## 4. 十个特点的可行性评估

| 特点 | 可行性 | 依据/条件 |
|------|--------|-----------|
| 1 本地优先 | 高 | 现有架构即如此 [A] |
| 2 免费开源核心 | 高 | Apache-2.0 + 零依赖 [A] |
| 3 不依赖付费 API | 高（核心） | 外部工具均为可选本地工具 [A] |
| 4 用户自选模块 | 中 | 需模块清单 + 安装器（无现有基础）[C] |
| 5 模块独立运行 | 中-高 | OpenProof CLI 已是独立模块原型 [A] |
| 6 模块协作 | 中 | 需统一数据契约（JSON schema 已有雏形）[A/C] |
| 7 统一配置管理 | 中 | 需备份/回滚（参考 Context Mode 的 setup manifest）[A] |
| 8 统一报告 | 中-高 | 现有 JSON/MD 报告可扩展为聚合层 [A] |
| 9 支持多 AI 工具 | 中 | MCP STDIO + Cursor Plugins 开放标准提供路径 [A] |
| 10 第三方模块 | 低（远期） | 需先有稳定契约与用户基数 [C] |

---

## 5. 平台工作流与 OpenProof 的位置 [C]

```
AI Agent 生成代码
  → Security(OpenProof) 安全验证  ← 当前唯一成熟模块
  → 结构化 JSON + exit code
  → Agent 读取并修复
  → Security 二次验证              ← 现有 CLI 已支持重复运行
  → 审计报告
```
Context/Testing/Review/Workflow 为后续模块，**当前不应预留名为"插件"的空壳代码**——
保持现有 Python 包结构，等真实模块落地再抽象。

---

## 6. 竞争优势（真实成立的部分）[A/B/C]

1. **证据透明度**：PASS/SKIPPED/ERROR 不混淆，baseline 明细可审计 [A]。
2. **零依赖可安装**：wheel/sdist 已在干净 venv 验证（上轮审计）[B]。
3. **稳定机器契约**：JSON + exit codes + fail-on [A]。
4. **许可证友好**：Apache-2.0 [A]。
5. **互补而非竞争**：不与 Context Mode/trivy/pr-agent 正面竞争 [C]。

**不构成优势的**：Star 数、社区规模、检测器能力（均弱于专门工具）[A]。

---

## 7. 发展方向（有条件推荐）[C]

- **第一阶段只做一件事**：让 OpenProof 自身可信（自检修复、CI、基准、doctor）——这是平台的地基。
- **第二阶段评估而非直接开发**：Context 模块优先"调用/集成 aider repomap 或 context-mode 的思路"，
  不重复造索引引擎；Testing 模块优先"执行+失败反馈"，测试生成依赖 LLM 暂缓。
- **第三阶段按证据选择接入方式**：MCP 作为首选协议（官方 STDIO、Python SDK），
  Cursor Plugins 作为分发补充；Agent Adapter 只在确有用户需求的工具上实现。
- **一键部署**：借鉴 Context Mode 的 setup/repair/doctor 与 Trivy 的多平台发布，
  但必须有备份/确认/回滚；网络不可用时明确降级，不静默改用户配置。

---

## 8. 市场进入策略（免费开源获取首批用户）[C]

- 以"AI 生成代码的可信闸门"单点切入，发布真实 benchmark（合成样例，标注非检出率）。
- GitHub Topics/示例仓库/CLI 演示优先；避免在自检未修复前宣传"安全"。
- 与 Context Mode 等互补项目做工作流示例（不依赖其商业 Gateway）。

---

## 9. 后续双语化需求

本文件中文为主；§1 定位、§6 竞争优势、§8 市场策略若公开需英文版。
