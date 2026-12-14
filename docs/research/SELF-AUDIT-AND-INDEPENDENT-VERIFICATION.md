# 自检与独立验证：文档索引与平台化定位

日期：2026-12-13　状态：**索引文档，不覆盖已有研究成果**

> 用户在平台化调研任务中要求创建 `docs/research/SELF-AUDIT-AND-INDEPENDENT-VERIFICATION.md`。
> 核查发现：上一轮"Dogfooding 自检研究"已完成，实际文件为
> `docs/research/SELF_AUDIT_AND_INDEPENDENT_VERIFICATION.md`（下划线命名，19,922 字节，12 节，
> 含 A/B/C/D 边界、9 维集成测试、10 类夹具、报告改进、D-1~D-5 缺陷复现）。
> 另有面向用户的公开说明 `docs/SELF_AUDIT_LIMITATIONS.md`（12,917 字节，10 节）。
> **本文件只做索引 + 平台化视角补充，不复制/覆盖原文档内容。**

---

## 1. 已有成果索引（先读这些）

| 文件 | 内容 | 用途 |
|------|------|------|
| `docs/research/SELF_AUDIT_AND_INDEPENDENT_VERIFICATION.md` | 12 节完整研究：实测数据、缺陷复现、独立验证方案、10 类夹具、报告字段建议 | 架构决策的具体证据 |
| `docs/SELF_AUDIT_LIMITATIONS.md` | 10 节盲区清单：覆盖范围、Baseline 影响、错误 PASS 位置、平台限制、人工复核事项 | 面向用户的公开声明 |

---

## 2. 核心结论（平台化视角重述）[A/B]

1. **自检可作回归探针，不可作安全证明**：本次实测自检仅 1/4 门控检查执行（secrets），
   static/dependencies/tests 全 SKIPPED [B]。
2. **OpenProof 调用 gitleaks ≠ Gitleaks 集成正确性已被证明**：参数、子进程、JSON 解析、
   错误状态、超时、路径、严重度映射需独立测试（原研究列 9 维）[A]。
3. **Baseline 是设计上正确但需要治理的机制**：只影响 secrets、冲突 fail-closed、认可不删除；
   但随检测器/文档漂移（31 vs 22 认可）[B]。
4. **平台化前置条件**：D-1（扫描范围截断/污染）与 D-4（测试硬编码本机路径）必须先修；
   否则平台的 Security 模块建立在不可信自检之上 [C]。

---

## 3. 平台架构如何消费这些结论

- 方案 B（独立进程+管理器）中，Security 模块的**对外契约必须显式携带**：
  `executed/total/skipped/errors/baseline_acknowledged/limitations_ref`（见 `MODULAR-ARCHITECTURE-PROPOSAL.md` §6）；
- 管理器**不得**将 SKIPPED/ERROR 汇总成全局 PASS；复用现有 exit code 0–5 语义 [A]；
- 每个模块的独立验证夹具（10 类）应成为平台 CI 的准入测试 [C]。

---

## 4. 命名差异说明

- 已保留下划线版原文件（内容完整），创建本连字符名索引文件以满足文档清单要求；
- 若未来统一命名，建议合并时**以原下划线版为准**，本文件作为入口页保留或重命名后归档。

---

## 5. 后续双语化需求

本文件若公开需提供英文版摘要；核心研究文档双语化按用户既有要求执行。
