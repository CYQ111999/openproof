# 模块化 AI 编程增强平台架构提案

研究日期：2026-12-13　证据：[A] 源码/官方；[B] 实测/API；[C] 分析推断
前置：`SELF_AUDIT_LIMITATIONS.md`、`AI-PLATFORM-PRODUCT-STRATEGY.md`、`OPEN-SOURCE-DEEP-DIVE.md`

> 本轮**只设计不实施**。两方案均基于现有 Python 零依赖 OpenProof，不要求换栈。

---

## 0. 前置条件（硬门槛）[A/B]

自检可信度是架构前置条件，未达标不启动平台化：
- 修复 D-1（fallback 300 截断/产物污染）、D-4（测试硬编码本机路径）；
- 真实 CI（至少 Linux+Windows，固定外部工具版本）；
- 独立验证夹具（10 类）与公开基准；
- 详见 `docs/SELF_AUDIT_LIMITATIONS.md`。

---

## 1. 方案 A：统一核心 + 独立插件模块（in-process 插件）

**形态**：一个 `aiplatform-core` Python 包，定义统一的 `Module` 协议
（`name/version/capabilities/run(context)->result/schema`），各模块是可单独 pip 安装的 Python 包，
核心维护注册表与调度。OpenProof 改造成 `aiplatform-security` 模块（**保留独立 CLI 与现有契约**）。

- 数据交换：Python dataclass → JSON（复用现有 `ScanResult.to_dict()` schema 1.0）；
- Agent 接入：核心进程同时暴露 CLI 与可选 MCP STDIO server；
- 隔离：模块同进程内运行，靠接口约定与超时；无进程隔离。

**优点**：开发成本低；共享工具函数（脱敏/报告/退出码）；用户只需 `pip install aiplatform[security,context]`。
**缺点**：模块崩一次影响整体；语言绑定 Python；第三方模块必须信任其代码（同进程）。

## 2. 方案 B：多个独立工具 + 统一管理器（out-of-process，推荐）[C]

**形态**：每个模块是**独立可执行程序**（CLI / 独立进程），OpenProof 保持原样作为 Security 模块；
一个轻量 `aiplatform` 管理器负责：安装/发现模块、配置（带备份/回滚）、
调度（子进程 + 超时 + 结构化 stdout）、聚合报告（统一 JSON）、doctor、MCP Gateway（可选）。

- 数据交换：**stdin/stdout JSON** 或文件（复用 OpenProof `--format json`；
  reviewdog 的多后端注释器证明结构化交换可行 [A]）；
- Agent 接入：管理器本身可实现为 MCP Server（STDIO），把各模块能力映射为 tools；
  同时提供 Cursor Plugin bundle（rules/skills/hooks/MCP 配置）作为分发 [A]；
- 隔离：子进程天然故障隔离；可按模块设权限/超时/网络禁用；
- 安装：核心零依赖；模块可选安装；离线分发用 wheel + 内置工具清单。

**优点**：模块独立性最高（核心设计原则）；安全边界清晰；可用任意语言实现第三方模块；
符合 MCP "每个 Server 一个 Client" 的模型 [A]；OpenProof 完全不用改内部逻辑。
**缺点**：进程启动开销（毫秒级，可接受）；需要处理版本兼容与 schema 演进；管理器自身要测试。

**推荐理由**：用户明确要求"不牺牲单模块可靠性"与"模块独立运行"——方案 B 的进程隔离直接对应；
方案 A 同进程故障会连带，违背这一硬约束 [C]。

---

## 3. 方案对比

| 维度 | 方案 A（同进程插件） | 方案 B（独立进程+管理器） |
|------|---------------------|--------------------------|
| 开发成本 | 低 | 中 |
| 维护成本 | 中（耦合增长） | 中-低（边界清晰） |
| 模块独立性 | 中 | **高** |
| 安全边界 | 弱（同进程信任） | **强** |
| 性能 | 略优 | 略差（进程开销） |
| 跨平台 | Python 可 | Python + 子进程 |
| 安装复杂度 | 低 | 中 |
| Agent 兼容 | 需适配 | **MCP 天然适配** |
| 第三方扩展 | 需 Python + 信任 | 任意语言、可沙箱 |
| 商业化空间 | 中 | 中-高（模块分级） |

**不选择方案 A 的核心原因**：模块异常会直接影响其他模块与宿主，与"单模块可靠性优先"冲突；
且同进程要求第三方模块被完全信任，与"用户源码不上传/最小权限"目标相悖 [C]。

---

## 4. 10 个架构关键问题（逐一回答）[A/C]

1. **OpenProof 继续作为独立工具吗？** 是。保留 CLI/退出码/schema；平台是可选层 [A]。
2. **成为平台 Security 模块吗？** 是，但是"被管理器调用的独立模块"身份，不是并入核心代码 [C]。
3. **统一 CLI？** 提供 `aiplatform <module> ...` 转发层；原 `openproof scan` 永久保留 [C]。
4. **使用 MCP？** 是，作为**首选 Agent 接入协议**：本地 STDIO，暴露 tools（如 `security_scan`），
   官方 Python SDK 可用；MCP servers 仓库仅参考实现，生产实现需自行安全审查 [A]。
5. **需要 Agent Adapter？** 少而精：MCP 覆盖 Cursor/Claude Code/Windsurf（均原生支持），
   仅为不支持 MCP 的工具写薄 Adapter；不重复造轮子 [A/C]。
6. **需要 IDE 插件？** 暂不。Cursor Plugins 开放标准可打包现有 CLI 为 plugin，无需自研 IDE 插件 [A]。
7. **模块如何交换数据？** JSON（现有 schema 1.0 扩展 `module/version/status/skipped/errors`），
   进程间用 stdout/文件；可选 SARIF 互操作（reviewdog/pr-agent 实证）[A/C]。
8. **如何隔离异常？** 子进程 + 超时 + 非零退出映射；管理器不允许单模块 ERROR 变成全局 PASS；
   复用 OpenProof 现有 SKIPPED/ERROR/FAIL 语义 [A]。
9. **权限最小化？** 模块声明 capabilities（read_repo/run_tools/network），管理器按声明授权；
   默认无网络；外部工具白名单（现有 `utils.find_tool` 思路）[A/C]。
10. **源码不上传？** 架构层禁止任何模块默认联网；网络能力需显式 opt-in 并在报告中记录；
    保留现有路径脱敏；不引入 LLM API 调用 [A/C]。

---

## 5. 模块划分建议

| 模块 | 方式 | 理由 |
|------|------|------|
| Security（OpenProof） | **独立开发/演进** | 已有成熟实现与契约 [A] |
| Context | 先集成外部工具/思想（aider repomap、context-mode FTS5 思路），不自研引擎 | 避免重复造轮子 [C] |
| Testing | 先做"执行+失败反馈"（复用 OpenProof test_runner）；测试生成依赖 LLM，暂缓 | 零费用约束 [C] |
| Review | 直接调用 reviewdog/调用外部 SAST 的 SARIF；AI Review 暂缓 | 竞品密集且需 API [B/C] |
| Workflow | 轻调度器（子进程编排+结果汇总），最后做 | 依赖前四个模块稳定 [C] |
| Agent Integration | 管理器内建 MCP STDIO + 少量 Adapter + Cursor Plugin bundle | 官方标准已成熟 [A] |

**需要独立进程/权限隔离**：所有会执行外部工具、读取整个仓库、或接受第三方代码的模块（Security/Testing/Context 索引）[C]。
**可共用底层**：JSON schema、脱敏、报告写入（复用 `report_io.py` 思路）、退出码语义、工具发现 [A]。

---

## 6. 数据契约草案（建议，不实施）

```json
{
  "schema_version": "1.1",
  "module": "security",
  "module_version": "0.1.0rc1",
  "status": "PASS|FAIL|ERROR|SKIPPED",
  "executed_checks": 1, "total_checks": 4,
  "skipped": ["static", "dependencies", "tests"],
  "errors": [],
  "baseline_acknowledged": 1,
  "findings": [],
  "limitations_ref": "docs/SELF_AUDIT_LIMITATIONS.md"
}
```
注意：`coverage_percent` 仅表示"检查执行占比"，不得作为安全覆盖率 [A]。

---

## 7. 技术选型结论

- **保持 Python 3.9+ 零依赖核心**：MCP 有 Python SDK，换 Node/TS 无收益证据 [A]。
- 外部工具以可选二进制/wheel 分发，不打包进核心；版本在 CI 固定 [C]。
- 报告格式 JSON + Markdown（+可选 SARIF）；不设计私有二进制协议 [C]。
- 插件发现用简单 manifest（Python 可用 importlib.metadata 思路），不引入插件框架依赖 [C]。

---

## 8. 风险

- 管理器成为单点故障 → 必须自身有测试与降级（直接调用单模块 CLI 的模式保留）[C]。
- schema 演进破坏 Agent → 语义化版本 + 兼容性测试 [C]。
- 第三方模块恶意行为 → 权限声明 + 子进程 + 用户确认；不自动信任 [C]。

---

## 9. 后续双语化需求

文档中文为主；§1–§3 的方案对比与 §4 的关键问题若公开需英文版。
