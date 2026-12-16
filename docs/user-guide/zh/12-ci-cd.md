<!-- lang-nav -->
> **语言：** [English](../en/12-ci-cd.md) | 简体中文

# 12. 退出码与 CI/CD 集成

> **验证状态：** 下面的工作流是一个**静态示例**。它在本地做过 YAML 解析，
> 但在本发布候选版中**尚未**在 GitHub Actions 上实际运行过。请把它当作你在
> 自己仓库里测试的起点，而不是一条已验证的流水线。

## 12.1 CI 对扫描器的要求

1. 有必须修复的问题时返回非零退出码。
2. 扫描器本身没工作时返回**不同的**非零退出码。
3. 即使门禁失败，产物也存在。

OpenProof 提供全部三点；工作流唯一要做的是**不要把退出码合并成一个**。

## 12.2 流水线中的退出码

| 退出码 | 作业应 | 重试是否有用 | 含义 |
|---|---|---|---|
| `0` | 通过 | — | 没有达到或超过阈值的内容 |
| `1` | 作业失败，展示报告 | 否 | 真实发现造成阻断 |
| `2` | 作业失败 | 否 | 命令写错了（路径/参数错误） |
| `3` | 作业失败 | 也许 | 扫描崩溃 |
| `4` | 作业失败 | 也许 | 某项检查出错 / 审计不完整 |
| `5` | 作业失败，**不要称之为漏洞** | 是 | 扫描运行了，报告无法写入 |

`5` 最容易被误读。它**不**表示"发现安全问题"。它表示证据文件缺失——
工作区只读、磁盘已满，或文件被另一个进程占用。门禁结论仍会打印到 stderr，
所以发现不会丢失；丢失的只是产物。

## 12.3 选择 `--fail-on`

| 目标 | 参数 |
|---|---|
| 只在 `CRITICAL` 时阻断（默认） | `--fail-on critical` |
| 在 `HIGH` 及以上阻断（多数团队推荐） | `--fail-on high` |
| 连 `MEDIUM` 也阻断（严格；噪音多） | `--fail-on medium` |
| 只报告，绝不因发现而失败 | `--fail-on none` |

`--fail-on` **只**改变退出码。报告中的发现、严重度和 `risk.overall` 完全相同。

## 12.4 `--fail-on-incomplete` 的作用

默认情况下，缺失的分析器是 `SKIPPED`，不会让作业失败——否则一台没装
`bandit` 的笔记本永远不会是绿色。`--fail-on-incomplete` 会把任何被跳过的
**门禁检查**（secrets、static、dependencies、tests）变成退出 `4`。

只有在 CI 镜像保证每个工具都已安装时才使用它：

```bash
# 在 CI 中，先安装 pytest ruff bandit pip-audit gitleaks osv-scanner
openproof scan . --fail-on high --fail-on-incomplete
```

如果你在没装工具的情况下添加它，作业每次都会以 `4` 失败——这是正确答案：
审计确实不完整。

## 12.5 完整的 GitHub Actions 工作流

保存为 `.github/workflows/openproof.yml`。它处理全部六种退出码，即使失败
也上传报告，并以原始退出码重新退出。

```yaml
name: OpenProof

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  openproof:
    runs-on: ubuntu-latest
    steps:
      - name: Check out
        uses: actions/checkout@v4
        with:
          fetch-depth: 0          # needed for the merge base with the PR target

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.13"

      - name: Install OpenProof
        run: |
          python -m pip install --upgrade pip "setuptools>=77" wheel
          python -m pip install .
          # Optional analyzers. Remove any you do not want; each missing one
          # becomes SKIPPED, which does not fail the job without
          # --fail-on-incomplete.
          python -m pip install pytest ruff bandit pip-audit
          openproof --version

      - name: Scan
        id: scan
        run: |
          set +e
          args=(scan . --fail-on high --output openproof-reports)
          if [ -n "${{ github.base_ref }}" ]; then
            args+=(--base "origin/${{ github.base_ref }}")
          fi
          openproof "${args[@]}"
          rc=$?
          echo "exit_code=$rc" >> "$GITHUB_OUTPUT"

          case "$rc" in
            0) echo "::notice::OpenProof passed: no finding at or above HIGH." ;;
            1) echo "::error::OpenProof blocked this change: a finding at or above HIGH. See the artifact." ;;
            2) echo "::error::OpenProof usage error: nothing was scanned (bad path or flag)." ;;
            3) echo "::error::OpenProof could not complete the scan (internal error)." ;;
            4) echo "::error::OpenProof could not confirm safety: a check errored or the audit is incomplete." ;;
            5) echo "::error::OpenProof scanned successfully but could NOT write its reports. This is an infrastructure problem, not a vulnerability." ;;
            *) echo "::error::OpenProof returned an unexpected exit code: $rc" ;;
          esac
          exit 0                   # keep the job alive so artifacts upload

      - name: Upload reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: openproof-reports
          path: openproof-reports/
          if-no-files-found: warn

      - name: Enforce the gate
        if: always()
        run: |
          rc="${{ steps.scan.outputs.exit_code }}"
          echo "OpenProof exit code: $rc"
          exit "${rc:-3}"
```

关于工作流的说明：

- `--base` 需要 `fetch-depth: 0`；没有合并基点的浅克隆会让三点 diff 失败
  （OpenProof 随后重试 `base..HEAD`，若两者都失败则记录失败）。
- 扫描步骤里的 `exit 0` 是刻意的：否则 GitHub 会在上传步骤之前停止作业，
  你就会丢失解释失败原因的报告。
- 最后一步用原始退出码重新退出，这样分支保护会看到失败。
- 上传步骤的 `if: always()` 意味着 `1`、`3`、`4`、`5` 也都有产物。
  对 `5` 可能没有文件——`if-no-files-found: warn` 会让它可见，但不会让
  上传步骤失败。

## 12.6 最小版本

如果你只想要门禁、不需要产物处理：

```yaml
      - run: |
          python -m pip install .
          python -m pip install pytest ruff bandit pip-audit
          openproof scan . --fail-on high --output reports
```

该步骤在任何非零退出码时失败。你会失去 `1` 和 `5` 的区别，
这正是上面完整示例存在的原因。

## 12.7 本地等价做法

推送前运行同样的命令：

```bash
python -m pip install -e ".[dev]"
openproof scan . --fail-on high --output .openproof-reports
echo "exit=$?"
```

把 `.openproof-reports/` 加入 `.gitignore`。

## 12.8 GitLab CI

```yaml
openproof:
  image: python:3.13-slim
  before_script:
    - apt-get update && apt-get install -y --no-install-recommends git
    - pip install "setuptools>=77" wheel .
    - pip install pytest ruff bandit pip-audit
  script:
    - openproof scan . --fail-on high --output reports
  artifacts:
    when: always
    paths: [reports/]
```

`script` 在第一个非零退出时失败，这里正是你想要的；
`artifacts: when: always` 仍会为退出 `1`/`4` 上传报告。

## 12.9 改为基于 JSON 设门禁

如果你需要比退出码更细的逻辑（例如"只在 `src/` 里对 `HIGH` 失败"）：

```bash
openproof scan . --no-report --format json > report.json || true
python - <<'PY'
import json, sys
d = json.load(open("report.json", encoding="utf-8"))
bad = [f for c in d["checks"].values() for f in c["findings"]
       if f["severity"] in ("HIGH", "CRITICAL") and f.get("file", "").startswith("src/")]
for f in bad:
    print(f'{f["severity"]} {f["file"]}:{f["line"]} {f["message"]}')
sys.exit(1 if bad else 0)
PY
```

这绕过了退出码，所以记得检查 `report.json` 是否真的生成了——
空文件意味着扫描失败，而不是"干净"。

## 12.10 SARIF 2.1.0（交给 GitHub code scanning 的本地产物）

`openproof scan --sarif PATH` 会把同一批发现写成 SARIF 2.1.0 JSON 文件，
仅此而已——它不上传任何东西，也不调用 GitHub API：

```bash
openproof scan . --fail-on high --output reports --sarif reports/openproof.sarif
```

- 规则 id 去重；严重度如实映射（`CRITICAL`/`HIGH` → `error`，`MEDIUM` →
  `warning`，`LOW`/`INFO` → `note`）。
- 没有真实文件/行号的发现省略 `locations`，不编造位置；干净扫描写
  `results: []`。
- 默认路径隐私生效；只有 `--include-path` 才写绝对路径。
- SARIF 写入失败退出 `5`，不会留下半截/截断文件。

若要在 GitHub code scanning 中显示结果，请在**你自己的** workflow 中用 GitHub
的 `github/codeql-action/upload-sarif` 步骤（或任意其他 SARIF 2.1.0 消费方）
上传这个本地文件。下面的 action 只写本地文件，不上传。

## 12.11 Composite action（不安装、不上传）

仓库根目录提供 `action.yml`：composite action 用 runner 预装的 Python 3.9+
直接执行本仓库的 `run.py scan`。使用前先 `actions/checkout`；它不安装依赖、
不下载任何东西、不调用 GitHub API、也不上传文件。

```yaml
- uses: actions/checkout@v4
- id: openproof
  uses: CYQ111999/openproof@main
  with:
    path: .                     # 默认
    fail-on: critical           # 默认；取值与 CLI 一致
    output: openproof-reports   # 默认；JSON/Markdown 报告目录
    # sarif: custom/openproof.sarif  # 可选；默认 <output>/openproof.sarif
    # include-path: "true"           # 默认 "false"（路径脱敏）
```

| 输入 | 默认值 | 含义 |
|---|---|---|
| `path` | `.` | 待扫描目录 |
| `fail-on` | `critical` | CLI 阈值：`critical`、`high`、`medium`、`low`、`info`、`none` |
| `output` | `openproof-reports` | `openproof-report.json` / `.md` 的目录 |
| `sarif` | 空 | SARIF 路径；空则写 `<output>/openproof.sarif` |
| `include-path` | `false` | 设为 `true` 才在报告中写绝对路径 |

输出：`json-report`、`markdown-report`、`sarif-report`、`exit-code`。退出码
严格保持 CLI 的 `0`（干净）、`1`（发现门禁）、`2`（用法错误）、`3`（扫描失败 /
PATH 上没有 Python 3.9+）、`4`（不完整）、`5`（报告写入失败）；任何非零码都会
让 action 步骤失败，除非你设置 `continue-on-error: true` 并自行检查
`exit-code`。所有路径都通过环境变量传递，含空格或引号也安全。

`.github/workflows/action-smoke.yml` 在 GitHub 官方 runner（Ubuntu 与 Windows）
上真跑该 action：覆盖干净扫描（exit `0`、SARIF 空结果）、真实 CRITICAL 发现
（exit `1`、SARIF 有对应 result）以及默认路径隐私（SARIF 不含工作区绝对路径
或密钥字面量）。

下一步：[隐私与安全](13-privacy.md)。
