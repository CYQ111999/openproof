# 19. 批量扫描

OpenProof `batch` 一次调用扫描多个显式本地项目，输出一份确定性、脱敏的汇总。
适用于 CI 矩阵与本地多仓库巡检。单仓 `scan` 命令完全不变：批量层只是对每个目标
调用同一套真实扫描引擎，再汇总结果。

## 何时使用

| 需求 | 命令 |
|---|---|
| 单个仓库一次扫描 | `openproof scan .`（不变） |
| CI 中扫描多个仓库 | `openproof batch --targets targets.txt --format json` |
| 紧凑的终端总览 | `openproof batch ./a ./b ./c --workers 4` |
| 一份文档内含每目标 SARIF run | `openproof batch --targets targets.txt --format sarif` |
| 每条发现按目标给出解释 | `openproof batch --targets targets.txt --format explain` |

## 输入

```bash
# 位置参数路径
openproof batch ./service-a ./service-b ./libs/shared

# 清单：每行一个路径，'#' 为注释，相对路径相对清单位置解析
cat > targets.txt <<'EOF'
./service-a
./service-b
# 暂时停用
# ./legacy
../libs/shared
EOF
openproof batch --targets targets.txt
```

目标必须是显式本地路径。不自动发现目录、不做 glob、不克隆、不访问网络。
位置参数与清单条目合并后去重。清单里的相对路径相对**清单所在目录**解析，
不是进程当前目录。

## 并发、隔离与确定性

- `--workers N`（默认 `4`，范围 `1..8`）使用有上限的 `ThreadPoolExecutor`；
  `N > 8` 是用法错误（`exit 2`），不会静默截断。
- 每个目标独立运行。无效路径、权限错误或单目标 `--timeout`（默认 `300s`）
  会记录为带 `error_type` 的 `error` 结果；其他目标继续，绝不被降级为假 PASS。
- worker 不触碰任何共享可变状态。串行（`--workers 1`）与并发运行产生相同的
  结果顺序与汇总文档。
- 沿用引擎既有的文件锁经验；不引入新的全局状态。

## 输出格式

| `--format` | stdout |
|---|---|
| `text`（默认） | 真实目标状态与批次门禁行的紧凑表格。 |
| `json` | `openproof.batch/1.0` 文档：`config`、`summary`、`targets[]`、`notes`。 |
| `explain` | 同样的批次文档；每个已扫描目标额外带 `openproof.explain/1.0` 视图。 |
| `sarif` | SARIF 2.1.0，每个成功目标一个 run；run 与 result 标注 `openproofTarget`；批次汇总放在 `properties.openproofBatch`。 |

`--output 路径` 额外把渲染后的内容写入本地文本文件。确认信息经过脱敏，绝不回显
绝对路径。不上传任何内容，也不写二进制文件。

## 隐私

每个目标以如下字段表示：

- `id` — 基于序号的稳定 id；
- `label` — 脱敏后的人工提示；
- `fingerprint` — 用于关联的单向哈希。

每条发现都带该目标引用。路径与密钥形状文本沿用 OpenProof 既有脱敏链；JSON 与
SARIF 汇总中 `path_disclosure` 均为 `false`。与单仓扫描一样：不要把原始密钥写进
目标路径。

## 退出码

| 码 | 批次含义 |
|---|---|
| `0` | 所有目标扫描干净。 |
| `1` | 至少一个目标有阻断发现（`--fail-on`）。 |
| `4` | 至少一个目标出错或不完整，且无阻断发现。 |
| `3` | 某目标在引擎层扫描失败。 |
| `2` | 批量用法错误：workers、清单、输出路径或 timeout 非法。 |

阻断发现优先于不完整目标，避免 CI 用一次超时掩盖真实密钥。文档中保留每个目标的
门禁码供审计。

## 可复现检查清单

1. 固定 `--workers`、`--fail-on` 与 baseline 用法（需要时加 `--no-baseline`）。
2. 优先使用纳入版本控制的 `targets.txt`，而非临时的 shell 参数。
3. 比较两次运行的 `summary` 与目标 id/fingerprint；相同目标与配置下保持稳定。

完整选项见 [CLI 参考](11-cli-reference.md#1111-批量扫描batch)；复用来源见
[采用登记册](../../research/OPEN-SOURCE-ADOPTION-REGISTER.md) §17。
