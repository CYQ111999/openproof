# OpenProof MVP 实现计划：产品形态、前后端与最小路线

- 文档类型：**实现计划**（页面 → 真实数据来源 → 接口 → 落盘 → 里程碑）
- 版本：v1.0（2026-12-14）
- 前置：`OPENPROOF-FIRST-WAVE-INTEGRATION-PLAN.md`、`OPENPROOF-INTEGRATION-DECISIONS.md`
- 证据等级：**[A]** 实测/源码事实 · **[B]** 官方文档 · **[D]** 设计推断

---

## 0. 先回答一个尖锐的问题

> 如果第一版只是"变更级验证 + 一个 Dashboard"，它就还是个单点工具，只是换了皮。

**所以 MVP 的判据不是"页面数量"，而是一句话**：

> **用户能不能在一个界面里，看到"一个 AI 干了什么 → 谁验证了它 → 结论凭什么 → 怎么把这件事交接给下一个 AI"，并且全程不用复制粘贴。**

这条判据直接决定了三件事：
1. **`connect`（交接）必须进 MVP**，不能推到后面——它是用户当下最真实的痛（在 ChatGPT 与 WorkBuddy 之间来回粘贴）。
2. **界面的信息单位是"任务"，不是"模块"**。用户不关心你接了 PR-Agent，只关心"这次改动被审了吗、结论是什么"。
3. **证据必须能点开看原文**。看不到原文的"已通过"等于没验证。

---

## 1. 六个页面 → 真实数据来源

| # | 页面 | 用户问题 | 数据来源（真实） | V1 |
|---|---|---|---|---|
| 1 | **工作台** `/` | 现在发生了什么？哪些需要我看？ | `tasks/*/task.json` 索引 + 每任务 `result.json` 摘要 + `events.jsonl` 末条 | ✅ |
| 2 | **任务详情** `/tasks/:id` | 结论凭什么？ | `task.json` / `result.json`（rows+evidence）/ `events.jsonl`（SSE 实时）/ `runs/*/adapter.log` / `artifacts/*` | ✅ |
| 3 | **交接** `/tasks/:id/handoff` | 怎么把这事交给下一个 AI？ | 由任务+结果+证据**生成**的 `handoff.md`（7 段固定结构） | ✅ |
| 4 | **模块中心** `/modules` | 我有哪些能力？缺什么？ | `~/.openproof/modules/*/openproof.module.json` + `doctor` 探测结果（运行时/凭证/权重） | ✅（列表+健康，不含安装） |
| 5 | **协作视图** `/tasks/:id/graph` | 多个 Agent 之间怎么流转？ | `task.json.parent_task_id` + `handoffs/*` + 事件时间线（**树/时序，不是画布**） | ⏳ V1.1 |
| 6 | **Agent 中心** `/agents` | 我有哪些 AI 可用？怎么叫它？ | `~/.openproof/agents.json`（用户自填：名称/类型/入口/能力）+ 一键复制交接包 | ⏳ V1.1 |

**为什么"协作视图"是树而不是画布** [D]：画布（React Flow）在有 3 个以上真实模块并行之前只是装饰；而"谁把任务交给了谁"用缩进树 + 时间线就能表达清楚。画布留到 flow 模块。

**为什么"Agent 中心"是只读清单** [D]：V1 无法真正驱动外部 AI（各家接口不同、要授权、要计费）。它只做两件有价值的事：**声明"我有哪些 AI"** + **一键复制交接包**。这已经解决了 80% 的复制粘贴痛苦，而且零集成风险。

---

## 2. 最小可发布形态：3 页 + 1 个抽屉

```
┌─ 工作台 ────────────────┐   ┌─ 任务详情 ──────────────────────┐
│ [全部][需处理][运行中]   │   │ 裁决卡：PASS / 有缺陷 / 无法确认 │
│ ┌─────────────────────┐ │   │  ├ 原因（一句话）               │
│ │ ✅ 审查 · 12/14 10:02│ │   │  ├ 绑定强度：完整 / 降级 / 失效 │
│ │    PR-Agent · 3 条意见│ │   │  └ 证据 14 条 · 全部可点开      │
│ ├─────────────────────┤ │   ├────────────────────────────────┤
│ │ ⚠️ 验证 · 无法确认   │ │   │ 时间线（SSE 实时）              │
│ │    工作区在验证中被改 │ │   │ 10:02:01 采集快照 …            │
│ ├─────────────────────┤ │   │ 10:02:03 执行测试 …            │
│ │ ⏳ 运行中 45%        │ │   ├────────────────────────────────┤
│ └─────────────────────┘ │   │ [证据抽屉] 点击任意行 → 右侧滑出 │
│                         │   │  原文 / 哈希 / 复算按钮          │
└─────────────────────────┘   └────────────────────────────────┘
        ↓ 点"交接"
┌─ 交接包 ────────────────────────────────┐
│ ①目标 ②约束 ③已完成 ④证据(含哈希)      │
│ ⑤未决 ⑥下一步 ⑦禁止事项                 │
│ [复制 Markdown] [复制给 ChatGPT] [下载] │
└─────────────────────────────────────────┘
```

**只有这三页能发版吗？能。** 因为它们覆盖了完整闭环：看见 → 追问 → 交接。模块中心作为设置页存在即可。

**明确不放进 MVP**：登录/多用户、主题定制、任务编辑、流程图编辑、插件市场、实时多人协作、移动端适配。

---

## 3. 后端：重新决定"零依赖"与"用不用框架"

### 3.1 结论

| 层 | 决定 | 理由 |
|---|---|---|
| `scan` / `verify` / `run` / `module` / `doctor`（CLI 与信任路径） | **保持零依赖**，只用标准库 | 这是产品的可信基座，不能因为 UI 需要而背上依赖；也保证"下载即用" |
| `serve`（本地 API + 静态资源 + SSE） | **也用标准库**（`http.server.ThreadingHTTPServer`） | 需求只有：12 个 JSON 端点、1 条 SSE、静态文件、单用户本地访问。这是 300–400 行能写完的量，不值得为它引入框架与传递依赖 |
| 前端 | React + Vite 构建产物，由 `serve` 托管 | 前端有构建步骤，但**产物是静态文件**，用户不需要 Node |

**反方案（FastAPI + uvicorn）被否决的三条理由**：① 用户必须额外 `pip install "openproof[serve]"`，装不上就整个 UI 不可用，而这是个本地优先产品；② 传递依赖会随时间漂移（pydantic 大版本、starlette 破坏性变更）；③ 我们不需要 OpenAPI 自动文档、依赖注入、异步 ORM 这些能力——**用不到的能力就是负债**。

**反转条件（写清楚，免得以后拍脑袋）**：出现下列任一条才换框架——① 需要 WebSocket 双向推送；② 需要 >20 并发请求处理；③ 需要多用户鉴权与配额。

### 3.2 SSE 而不是 WebSocket

任务进度是**单向**的（服务端 → 浏览器）。SSE 用标准库就能实现（`Content-Type: text/event-stream` + 逐条 `data:` + 心跳），且断线自动重连是浏览器原生行为，不需要我们写重连逻辑。[D]

### 3.3 并发模型

- `serve` 内一个**任务执行器**：`threading.Thread` 池，**默认并发 1**（可配到 2）。
- 理由：适配器多是 CPU/IO 重的子进程，本地机器并发 2 以上只会互相拖慢，并让"事件顺序"变得难解释。[D]
- 每个任务一个 `events.jsonl`，追加写 + `seq` 单调递增；SSE 从 `?after=<seq>` 续传。

---

## 4. 接口清单（12 个，全部 JSON）

| 方法 | 路径 | 作用 | 关键返回 |
|---|---|---|---|
| GET | `/api/health` | 版本 + 运行时探测 | `{version, python, node, missing_runtimes[]}` |
| GET | `/api/modules` | 模块清单 | `[{id,name,version,kind,trust,capabilities[],healthy}]` |
| GET | `/api/modules/:id` | 模块详情 | manifest 全文 + doctor 结果（**只读，不自动安装**） |
| GET | `/api/tasks?state=&module=&limit=` | 任务列表 | `[{task_id,capability,module_id,state,verdict,started_at,counts}]` |
| POST | `/api/tasks` | 创建并入队 | `{task_id}`；body：`{capability, subject, input, module_id?}` |
| GET | `/api/tasks/:id` | 任务详情 | `task.json` + `result` 摘要 + `handoff_available` |
| GET | `/api/tasks/:id/events?after=` | **SSE** 事件流 | `event: progress\ndata: {...}\n\n` |
| GET | `/api/tasks/:id/result` | 完整结果 | Envelope（rows + evidence + metrics） |
| GET | `/api/evidence/:evidence_id` | 证据原文 | 内容（已脱敏）/ `content_sha256` / `recompute` 结果 |
| GET | `/api/tasks/:id/artifacts/*path` | 产物下载 | 文件流（**路径白名单校验**） |
| POST | `/api/tasks/:id/handoff` | 生成交接包 | `{handoff_id, markdown}` |
| GET | `/api/handoff/:handoff_id.md` | 取交接包 | `text/markdown` |

**安全硬规则（可机检）**：① `artifacts/*path` 必须解析后仍在 `run_dir` 内（防 `..`）；② 证据返回前过脱敏白名单；③ 无鉴权 → **默认只绑 `127.0.0.1`**，绑 `0.0.0.0` 必须显式 `--allow-remote` 并打印警告。

---

## 5. 落盘结构（不用数据库）

```
~/.openproof/
  config.json                 # 用户偏好、并发数、默认模型
  agents.json                 # Agent 声明（V1.1 使用）
  modules/<id>/openproof.module.json
  workspaces/<ws_hash>/       # 按项目根路径哈希分区
    tasks/<task_id>/
      task.json
      events.jsonl
      result.json             # Envelope
      handoff.md
      runs/<run_id>/
        result.json
        artifacts/
        adapter.log
    evidence/index.json       # evidence_id → {path, content_sha256, raw_sha256}
```

**为什么不用 SQLite** [D]：V1 的查询模式只有"按时间列任务""按 id 取一个""读事件流"，这三件事用目录 + JSON 就够。引入 DB 的收益要到"跨任务聚合统计/全文检索/多用户"才显现——那是 V2 的问题，提前引入只会让备份、迁移、调试都变复杂。**反转条件**：任务数 >10k 或需要跨任务 SQL 查询。

**为什么落在 `~/.openproof` 而不是项目内** [D]：① 不在用户仓库里留垃圾（这也是 OpenProof 对被测项目的承诺）；② 同一项目多次验证可对比；③ 换机器可整体拷贝。代价：用户可能找不到——所以 UI 提供"在文件管理器中打开"。

---

## 6. 前端：只要 6 个组件决策

| 需求 | 选择 | 理由 |
|---|---|---|
| 框架 | React 18 + TypeScript + Vite | 生态与人力最稳 |
| 数据层 | TanStack Query（HTTP）+ 原生 `EventSource`（SSE） | 缓存/重试白送；SSE 不需要额外库 |
| 样式/组件 | Tailwind + shadcn/ui（Radix） | 复制进仓库的组件，不是运行时依赖，改样式不受上游约束 |
| 状态色 | **五态固定色**：PASS 绿 / FAIL 红 / ERROR 琥珀 / SKIPPED 灰 / WARNING 蓝 | 与 CLI 输出保持一致，禁止各页面自定义色值 |
| 代码/diff | **Shiki**（只读高亮）+ **Monaco**（懒加载，仅详情页需要编辑/大 diff 时） | Shiki 构建期高亮，无运行时开销 |
| 图表 | **ECharts**（仅 analysis 模块用） | 按需引入，不进首屏包 |

**一条纪律** [D]：**UI 不得为单个模块写专属页面**。所有模块的结果都渲染成 `rows[]`（键、状态、计数、详情）+ `evidence[]`（可点开）。只有 `analysis`（需图表）、`docs`（需原文对照）允许"结果视图插件"，且插件只消费 Envelope，不碰内核。

---

## 7. 里程碑与出口标准

| 里程碑 | 内容 | 出口标准（可演示） | 工作量[D] |
|---|---|---|---|
| **M0** | 底座：manifest 校验 + run_dir + Envelope + 证据复算 + `doctor` | 拿一个手写 manifest 跑通"假适配器"，产物哈希可复算；非法 manifest 非 0 退出 | 5–8 人日 |
| **M1** | `verify` 接入 + `diff-cover` | 对一个真实小仓库跑出"改动 137 行覆盖 41 行"，报告落盘 | 6–8 人日 |
| **M2** | `serve` + 工作台 + 任务详情（含 SSE 与证据抽屉） | 浏览器点一下就能跑一次验证，进度实时滚动，证据点开看到原文 | 8–10 人日 |
| **M3** | `connect` + 交接页 | 一段真实 transcript → 任务时间线 → 一份 7 段交接包，复制即可粘贴给 ChatGPT | 5–7 人日 |
| **M4** | `review`（PR-Agent）+ 模块中心 | 本地 diff → 3–5 条带行号意见，与规则型 finding 视觉上明确区分 | 4–6 人日 |

**M2 之后就应该能对外演示**——这是"从文档变成产品"的真正分界点。M3/M4 是把它从"工具"变成"平台"的两步。

---

## 8. 三条最容易被违反的纪律

1. **不许"先画界面再补数据"。** 任何页面开工前，接口必须先在 CLI 层跑通（`openproof <cmd> --json` 能出数据）。否则 UI 会反向绑架内核数据结构。
2. **不许"没验证就当通过"。** 缺依赖、无 key、超时、被中断 —— 四种情况的产品文案必须分别写清，且**都不许是 PASS**。
3. **不许"为了好看牺牲可复核"。** 任何结论旁边必须有"凭什么"的入口；做不到就不显示结论，只显示"未得出结论"。
