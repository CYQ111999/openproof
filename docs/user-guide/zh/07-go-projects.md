<!-- lang-nav -->
> **语言：** [English](../en/07-go-projects.md) | 简体中文

# 7. Go 项目

`0.1.0rc1` 中的 Go 覆盖率：`go vet` 用于静态分析，`go test ./...` 用于测试，
`osv-scanner` 用于依赖公告。

## 7.1 运行什么

| 检查 | 工具 | 条件 |
|---|---|---|
| 静态分析 | `go vet` | 项目根目录有 `go.mod`、`go` 在 `PATH` 上、有改动的 `.go` 文件 |
| 测试 | `go test ./...` | 项目根目录有 `go.mod`、`go` 在 `PATH` 上 |
| 依赖 | `osv-scanner` | 存在 `go.mod` 且安装了 `osv-scanner` |

`go vet` 是按包含改动文件的目录运行的，而不是针对整个模块：

```text
go vet ./internal/api ./cmd/server
```

没有 `go.mod` 时，`go vet` 为 `SKIPPED`，原因是 `no go.mod (module mode
required)`——在模块外运行它会产生"cannot find main module"错误，那并不是代码
发现，所以 OpenProof 拒绝猜测。

## 7.2 安装

```bash
go version          # 必须在 PATH 上
osv-scanner --version
```

`osv-scanner` 是来自官方发布版的独立二进制文件；把它放到 `PATH` 上。
在这个版本里它是 Go 唯一的依赖审计器。

## 7.3 例子

```bash
mkdir demo && cd demo
go mod init example.com/demo
cat > main.go <<'EOF'
package main

import "fmt"

func main() {
	fmt.Printf("%d\n", "hello")   // vet: wrong type for %d
}
EOF
```

```bash
openproof scan . --output reports
```

在有 `go` 但没有 `osv-scanner` 的机器上的真实输出：

```text
[3/5] Static Analysis          WARNING  — go reported 1 issue(s)
[4/5] Dependency Audit         SKIPPED  — 1 manifest(s) not audited: go.mod
[5/5] Automated Tests          FAIL  — go test ./... failed (exit 1), 2 failure(s)

Final Risk Level: HIGH
Check Coverage:   3/4 (75.0%)
Not executed:     dependencies
```

静态发现是 `MEDIUM`：

```text
| MEDIUM | high | `.\main.go` | 6 | fmt.Printf format %d has arg "hello" of wrong type string |
```

测试检查也失败了，这不是第二个 bug：`go test` 会自动运行 `go vet` 的一个
子集，所以 vet 可检测到的问题会在任何测试运行前让测试构建失败。修好格式
字符串后两项检查都会通过。

注意，发现中的文件路径**按工具打印的原样**显示（Windows 上是 `.\main.go`）。
git 路径和报告路径使用正斜杠；工具输出不会被改写。

## 7.4 测试失败

`go test` 在测试失败、编译错误或测试构建期间 vet 失败时都会非零退出。
OpenProof 把检查标为 `FAIL`，并把包含 `FAIL`、`panic:` 或 `Error:` 的行转成
发现（最多 20 条），每条为 `HIGH`。完整输出在报告的 detail 字段里
（截断到最后 2500 个字符）。

因此编译错误被报告为测试失败——这是准确的：测试套件无法运行。
detail 会告诉你是哪一种。

## 7.5 依赖审计限制

`osv-scanner` 使用 `--no-resolve` 运行：

```text
osv-scanner scan source --format json --no-resolve --lockfile go.mod
```

`--no-resolve` 避免对传递依赖做 registry 查询（它们在受限代理后会失败，
并让整个检查变成 `ERROR`）。后果是真实的，并且在每份报告中都会声明：
**只检查 `go.mod` 中列出的包**，而不是完整的传递依赖图。

如果未安装 `osv-scanner`，检查为 `SKIPPED`，原因是
`N manifest(s) not audited: go.mod`——依赖被明确标记为*未*验证，
而不是隐式地"干净"。

## 7.6 CI 设置

```bash
openproof scan . --fail-on high --output reports
```

对 Go 服务，`go vet` 的发现通常是 `MEDIUM`，所以默认设置
（`--fail-on critical`）不会因它们而阻断。若希望 vet 发现让构建失败，
请使用 `--fail-on medium`。

下一步：[外部工具](08-external-tools.md)。
