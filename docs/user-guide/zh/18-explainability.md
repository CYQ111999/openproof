# 18. 结果可解释性（`--format explain`）

OpenProof 默认回答"扫出了什么"。`--format explain` 增加一个**附加**视角：
"这条发现为什么命中、我怎么核验、哪些抑制路径是真的"。它同时服务两类读者：
看 CI 日志的开发者，以及需要稳定、可解析结构的 MCP/AI 客户端。

```bash
openproof scan . --format explain --no-report
```

行为：

- stdout：一个带版本的 JSON 文档，`openproof.explain/1.0`，以换行结束。
- stderr：与 `--format json` 相同的单行门禁信息
  （`gate: BLOCK (exit 1) — ...`）。
- 退出码：完全不变（`0/1/2/3/4/5`）。文档只**报告**门禁，不改动它。
- 报告文件：除非给出 `--no-report`，照常写入。
- 网络：无。不调用 GitHub API，无遥测，不上传。

## 保证

1. **不编造。** 每条都来自本次扫描中的真实发现；不新增、不删除、不重新评分，
   也不猜测修复建议。
2. **严重度出处真实。** `severity.basis` 会指明实际来源：
   - `secrets_scanner.PATTERNS` 中的内置正则 / dotenv 规则声明；
   - gitleaks 规则对齐表（含无显式映射时默认 HIGH 的规则）；
   - 静态分析器对真实工具诊断的判定；
   - npm audit / pip-audit / osv-scanner 的公告数据；
   - 测试运行器记录的真实失败。
   规则没有元数据时，文档直说没有，不补一个出来。
3. **位置真实。** 只有真实文件与行号都记录、且路径未被脱敏时，
   `location.has_position` 才为 `true`。否则 `file` / `line` 为 `null`，`note`
   说明原因；不重建路径。
4. **隐私再次生效。** 文本会再走一遍路径与密钥脱敏，即使其他输出用了
   `--include-path`。
5. **抑制语义真实。** `.openproof-baseline.json` 只能确认**密钥类**发现，且必须
   精确匹配相对路径 + 整行源码的 SHA-256；`--no-baseline` 会禁用全部条目。
   `--since SHA` 只把门禁收窄到变更文件，不会抑制范围内的发现。

## 文档结构（节选）

```json
{
  "schema": "openproof.explain/1.0",
  "source_schema_version": "1.0",
  "tool": "OpenProof",
  "tool_version": "0.2.0",
  "scan_time": "2026-12-16T...",
  "gate": {
    "exit_code": 1,
    "label": "BLOCK",
    "threshold": "critical",
    "reason": "1 finding(s) at or above CRITICAL ...",
    "blocking_findings": 1,
    "max_severity": "CRITICAL"
  },
  "scope": { "since": null, "since_baseline_active": false, "include_path": false },
  "summary": {
    "findings": 1,
    "by_severity": { "CRITICAL": 1 },
    "by_check": { "secrets": 1 },
    "checks": [ { "key": "secrets", "status": "FAIL", "tool": "openproof-builtin-regex", "summary": "..." } ],
    "incomplete_checks": ["static: SKIPPED", "dependencies: SKIPPED", "tests: SKIPPED"]
  },
  "findings": [
    {
      "id": "exp-0001",
      "check": "secrets",
      "rule": {
        "id": "openproof-builtin-regex/aws_access_key",
        "tool": "openproof-builtin-regex",
        "category": "aws_access_key",
        "source": "builtin-regex",
        "description": "AWS access key id"
      },
      "severity": {
        "level": "CRITICAL",
        "rank": 4,
        "basis": "Declared CRITICAL by built-in regex rule 'aws_access_key'.",
        "confidence": "high",
        "blocks_gate_at_current_threshold": true
      },
      "message": "AWS access key id (pattern: aws_access_key)",
      "evidence": "AKIA…OP (len=20)",
      "location": {
        "file": "src/keys.py",
        "line": 1,
        "has_position": true,
        "note": null
      },
      "verification": {
        "steps": [
          "Inspect src/keys.py:1 in the local working tree.",
          "Re-run openproof-builtin-regex on the recorded scope and compare its diagnostic with the message in this document.",
          "Check whether the matched value is a live credential or an intentional placeholder; the scanner already downgrades placeholder-looking lines to 'possible' confidence."
        ],
        "rerun": "openproof scan <project> --format explain --no-report"
      },
      "suppression": {
        "baseline": {
          "mechanism": "baseline",
          "applicable": true,
          "state": "not-present",
          "file": ".openproof-baseline.json",
          "how": "添加条目时须使用精确相对路径、整行源码的 sha256 与原因；改动该行后条目失效。--no-baseline 禁用全部条目。"
        },
        "since": {
          "mechanism": "--since SHA",
          "applicable": true,
          "current": null,
          "how": "把门禁收窄到某提交之后变更的文件；范围外的发现不阻断，范围内的发现依然阻断。"
        }
      }
    }
  ],
  "notes": [
    "Explanations are derived from this scan's real findings; this layer adds no detection, no severity and no location.",
    "Incomplete checks: static: SKIPPED, dependencies: SKIPPED, tests: SKIPPED. Absence of findings there is not a clean verdict."
  ]
}
```

## MCP / AI 工具消费建议

- 把 stdout 当 JSON 解析；stderr 不作为数据源，但要把 `gate` 对象呈现给用户。
- 用 `findings[].severity.blocks_gate_at_current_threshold` 解释为什么进程返回 `1`，
  而其他发现没有阻断。
- 用 `summary.incomplete_checks` 与 `notes`，避免在检查为 `SKIPPED` / `ERROR` 时
  声称"安全"。
- `location.has_position: false` 表示"没有可核验的位置"；不要替模型编造行号。
- 文档只是扫描结果的视图：不重新运行工具，也不携带修复补丁。

## 限制

- 解释只能描述检测器实际记录到的内容；工具没记文件/行号，事后无法更精确。
- `--format explain` 不改变 JSON 报告 schema 或 SARIF；代码扫描平台需要 SARIF 时
  用 `--sarif`。
- 与所有输出格式一样：是否真的要写入 baseline，仍需人工判断发现是否真实。

下一步：[CI/CD 集成](12-ci-cd.md)。
