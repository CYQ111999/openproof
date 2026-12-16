# 20. 本地历史与趋势

OpenProof 可以把**真实**扫描结果沉淀为本地历史，并在随包提供的 Web 工作台中
查看趋势。该能力是增量的、显式启用的：除非显式执行 `history record`，
`scan` 与 `batch` 绝不写历史。

## 1. 记录

```bash
# 单仓报告 -> 一条记录
openproof scan . --format json --no-report > openproof-report.json
openproof history record --from openproof-report.json --dir .workbench/history

# 批量文档 -> 每个目标一条记录（含失败目标）
openproof batch ./a ./b --format json --fail-on none > batch.json
openproof history record --from batch.json --dir .workbench/history

# explain 文档 -> 使用其中的真实门禁
openproof scan . --format explain --no-report > explain.json
openproof history record --from explain.json --dir .workbench/history
```

`--from` 可重复。输入必须是 OpenProof 文档，未知 JSON 以退出码 `2` 拒绝。
单仓报告没有保存退出码，因此用 `--fail-on`（默认 `critical`）与报告中的真实
检查状态，经与 `scan` 相同的 `evaluate()` 策略推导门禁。报告文件不会被修改。

## 2. 存储内容

每个目标一行 JSONL，schema 为 `openproof.history/1.0`：

- `recorded_at`、`scan_time`
- `source`（类型、文件名、来源 schema）
- `target`（`id`、脱敏 `label`、单向 `fingerprint`）
- `status`、`error_type`
- `gate`（code、label、threshold、reason、阻断数、最高严重度）
- `summary`（`finding_count`、固定严重度计数、按规则计数）

不保存原始发现文本、证据、绝对路径或密钥字面量。所有文本在写入前再次经过
`redact_result_secrets`、`redact_result` 与 `sanitize_text`。哈希是单向的，
不是路径披露。写入先暂存再原子替换；写入失败时旧文件保持不变。读取时损坏行
被跳过并计数，绝不会被补造成假记录。

## 3. 聚合

```bash
openproof history aggregate --dir .workbench/history \
  --top 10 --output openproof/webui/static/trends.json
```

`openproof.trends/1.0` 文档只含以下字段：

| 字段 | 含义 |
|---|---|
| `schema` | `openproof.trends/1.0`。 |
| `source_count`、`skipped_records` | 有效记录数、跳过的损坏/外来行数。 |
| `severity_distribution` | `INFO`/`LOW`/`MEDIUM`/`HIGH`/`CRITICAL` 计数（含 0）。 |
| `rules_top` | 按真实命中数排序的 Top N 规则：`rule_id`、`tool`、`category`、`count`。 |
| `targets` | 每目标：扫描次数、发现总数、首次/最近计数、`delta`、最近门禁。 |
| `timeline` | 每条记录一行，按 `recorded_at` 再按 `record_id` 排序。 |
| `notes` | 本地来源与降级说明。 |

刻意不提供 `generated_at`：相同历史与 `--top` 永远生成逐字节一致的 JSON。
空历史或历史文件不存在时输出零计数与空数组——绝不给出样例数据。

## 4. 本地页面

```bash
cd web && npm run build          # 复用现有 React/Vite 栈，不新增包
cd .. && openproof serve
# 打开 http://127.0.0.1:8765/trends
# 或用 /trends?data=/trends.json 自动载入导出的文档
```

趋势页在共享 `nav.ts` 导航表中注册，因此侧栏、面包屑、命令面板与 404 页链接
保持一致。页面展示：

- 发现数时间序列，点色反映门禁；
- 严重度分布，复用现有 Spectrum/Legend；
- 规则命中频率，复用现有 Meter；
- 目标对比：首次/最近计数、变化量与最近门禁。

页面只使用 `openproof.trends/1.0` 中存在的字段，不造 UI 专属指标。数据来自显式
本地文件选择，或同源相对 `?data=` 路径；协议 URL、协议相对 URL 与父路径穿越
都会被拒绝。不发起外部请求，不上传数据。

## 5. 清空与安全

```bash
openproof history clear --dir .workbench/history --yes
```

`--yes` 必填。只删除本地记录文件；报告、SARIF、baseline、git 钩子与任务数据
均不受影响。历史层不调用 GitHub API、不克隆、不写二进制，也从不改变 `scan`
或 `batch` 的行为。
