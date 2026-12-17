# Good first issues — candidate list / 新手友好任务候选清单

This list proposes 8 concrete, beginner-friendly tasks for new contributors.
**None of these has been created as a GitHub issue, label, or milestone.** A
maintainer must confirm and create each one before anyone claims it. If you want
to claim a task, comment on the confirmed issue first (see
`.github/ISSUE_TEMPLATE/good_first_issue.yml`).

本清单提出 8 个适合新贡献者的具体任务。**这些任务尚未创建为 GitHub issue、标签或
milestone。** 需维护者确认并创建后，贡献者才能认领。想认领请先在那条 issue 下评论
（见 `.github/ISSUE_TEMPLATE/good_first_issue.yml`）。

Common rules / 通用规则:

- Read `CONTRIBUTING.md` first, especially the review boundaries (protected
  kernel, `workflows/`, governance docs, zero dependencies).
- Use relative paths; no real credentials or absolute local paths in any change.
- Run `python -m pytest tests -q` before opening a PR (never bare `pytest`).
- Difficulty: **easy** ≈ a focused test or doc change; **medium** ≈ a small code
  change with tests.

请先读 `CONTRIBUTING.md`，特别是评审边界（受保护 kernel、workflows、治理文档、零依赖）。
一律用相对路径，变更中不得出现真实凭证或本机绝对路径。开 PR 前运行
`python -m pytest tests -q`（不要跑裸 `pytest`）。难度：**易**≈聚焦的测试或文档改动；
**中**≈带测试的小代码改动。

---

## 1. Add negative cases for a multi-language rule / 为多语言规则补充反例

- **Target / 目标文件:** `tests/test_multilang_rules.py`, `openproof/multilang_rules.py`
- **Difficulty / 难度:** easy
- **Goal / 目标:** Add placeholder and test-fixture path cases proving that
  example values are downgraded or dropped and never raise the default gate.
- **Acceptance / 验收点:** New tests fail if the entropy/placeholder filter is
  removed; `python -m pytest tests -q` stays green; no real keys used.

## 2. Add negative cases to the MCP tool input validator / 为 MCP 工具入参校验补反例

- **Target:** `tests/test_mcp_server.py`, `openproof/mcp_protocol.py`
- **Difficulty:** easy
- **Goal:** Cover `additionalProperties:false`, enum values, min/max bounds and
  non-object arguments for each of the six tools.
- **Acceptance:** Each bad input returns `isError=true` with the correct
  `error_type`; stdout purity tests still pass.

## 3. Document a troubleshooting case / 补充一篇排障案例

- **Target:** `docs/user-guide/en/14-troubleshooting.md` and
  `docs/user-guide/zh/14-troubleshooting.md`
- **Difficulty:** easy
- **Goal:** Add a verified case: what `--fail-on-incomplete` means and how to
  read `checks.*.detail` when a check is `SKIPPED`.
- **Acceptance:** Every command copied from the current CLI and checked; both
  languages updated; nothing marked verified without a real run.

## 4. Add an e2e fixture for an empty project / 增加空项目 e2e 夹具

- **Target:** `web/tests/e2e/trends.mjs`, `fixtures/`
- **Difficulty:** medium
- **Goal:** Verify the Trends page renders honest empty arrays when history has
  no records (no fabricated data).
- **Acceptance:** Browser check passes with no console errors; no new npm
  package; report shows empty state, not zeros-as-real-data.

## 5. Extend batch tests with a permission-denied target / 批量扫描补权限失败目标

- **Target:** `tests/test_batch.py`, `openproof/batch.py`
- **Difficulty:** medium
- **Goal:** Confirm an unreadable target is recorded as an error outcome and
  never becomes a fake `PASS`, without suppressing other targets.
- **Acceptance:** Deterministic summary; failed target has an `error_type`;
  existing schemas and exit codes unchanged.

## 6. Improve the good-first-issue form guidance / 改进认领表单引导

- **Target:** `.github/ISSUE_TEMPLATE/good_first_issue.yml`
- **Difficulty:** easy
- **Goal:** Clarify in the form that claiming does not auto-assign and that a
  maintainer confirms; keep the no-secrets/no-absolute-path reminders.
- **Acceptance:** YAML parses; fields render in GitHub issue forms; no external
  write or label automation added.

## 7. Add a CLI reference example for `--since-baseline` / 为 `--since-baseline` 补 CLI 示例

- **Target:** `docs/user-guide/en/11-cli-reference.md`,
  `docs/user-guide/zh/11-cli-reference.md`
- **Difficulty:** easy
- **Goal:** Show a verified end-to-end sequence: scan → baseline → rescan with
  `--since-baseline`, explaining `known` status.
- **Acceptance:** Each command run against the current CLI; output claims match
  real behaviour; both languages updated.

## 8. Add a history-record test for a corrupted JSONL line / 历史记录补损坏行测试

- **Target:** `tests/test_history.py`, `openproof/history.py`
- **Difficulty:** medium
- **Goal:** Verify a malformed line is skipped and counted, and the aggregate
  stays deterministic on the remaining valid records.
- **Acceptance:** Corrupt line reported in counts; no crash; empty/invalid input
  yields honest empty output; existing schema unchanged.

---

Remember / 提醒: these are proposals only. Do not start work until a maintainer
has turned one into a real issue and confirmed the assignment.

以上仅为候选提案。维护者将其转为真实 issue 并确认认领之前，请勿开始动手。
