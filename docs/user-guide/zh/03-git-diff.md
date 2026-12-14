<!-- lang-nav -->
> **语言：** [English](../en/03-git-diff.md) | 简体中文

# 3. Git diff 扫描

默认情况下，OpenProof 扫描的是**改动过的部分**，而不是整个仓库。本页准确说明
哪些改动算数，以及如何扩大扫描范围。

## 3.1 收集什么

OpenProof 运行三条只读的 git 命令（`git status`、`git diff`）并合并结果：

| 来源 | 命令 | 包含 |
|---|---|---|
| 工作区 + 索引 | `git status --porcelain=v1 -z --untracked-files=all` | 已修改、已暂存、已添加、重命名、删除、**未跟踪**文件 |
| 基准比较 | `git diff --name-status -z <base>...HEAD` | 自与 `<base>` 的合并基点以来的已提交改动 |

不会暂存、提交或写入任何东西。`git add`、`git commit`、`git push`
从不会被调用。

路径以 NUL 分隔解析，因此空格、中文字符和其他非 ASCII 字节都能正确处理。
重复路径（既暂存又修改）会合并为一条。

## 3.2 典型工作流

```bash
# 1. 检查未提交的改动
openproof scan .

# 2. 用功能分支对比 main（已提交 + 未提交）
openproof scan . --base main

# 3. 检查单个提交范围：与某个 tag 做 diff
openproof scan . --base v1.4.0
```

`--base` 接受 `git rev-parse --verify` 接受的任何 committish：分支、tag 或 SHA。
如果无法解析，OpenProof **不会**让扫描失败；它会在报告中记录
`Base '<name>' not found; compared working tree only.` 然后继续扫描工作区。
以 `-` 开头的基准会被直接拒绝，因为它会被解析成 git 选项。

## 3.3 没有可 diff 的内容时

| 情形 | 行为 |
|---|---|
| 工作区干净、没有 `--base` | 回退到项目根目录下**所有源文件**。摘要：`Working tree clean; scanned all N source file(s) as fallback`。 |
| 不是 git 仓库 | 同样的回退。摘要：`Not a git repository; scanned all N source file(s) instead`。 |
| 未安装 `git` | 同样的回退，并注明 git 不可用。 |
| 也没有可扫描的文件 | `No changed files and no scannable source files found`；覆盖率为 0。 |

回退行为始终记录在报告的第 3 节和第 13 节，因此读者能区分 diff 扫描和
全项目扫描。

## 3.4 从 diff 中排除的内容

| 排除项 | 原因 | 记录为 |
|---|---|---|
| 二进制文件 | 不是文本，无法做有意义的密钥扫描 | `excluded_binary` 计数 |
| 大于 2 MiB 的文件 | 避免加载巨大的 blob | `excluded_oversized` 计数 |
| 超过 500 个改动文件 | 避免病态仓库 | 注记：`Only first 500 changed files analyzed` |
| OpenProof 自身的报告 | 避免扫描自己的输出 | 静默跳过 |

删除的文件会出现在改动列表里，但没有内容可读，因此不会产生发现。

## 3.5 实际例子

```bash
git init
printf 'def add(a, b):\n    return a + b\n' > calc.py
git add calc.py && git commit -m "initial"

# 现在引入一个泄露的 key
printf 'TOKEN = "ghp_%s"\n' "$(python -c "print('a'*36)")" >> calc.py

openproof scan . --base HEAD --output reports
```

报告第 3 节会把 `calc.py` 列出一次（修改），密钥检查只扫描那个文件。
删掉那一行再跑：工作区干净，于是扫描回退到所有源文件——并且会明说。

## 3.6 扫描另一个仓库

```bash
openproof scan /path/to/repo --output ./reports
```

diff 在 `/path/to/repo` 中计算；报告则写到相对**你当前目录**的 `./reports`。
报告中的 `project_path` 默认已脱敏。

## 3.7 CI 用法

在 CI 中，检出通常是干净的，你想要的是 PR 的改动：

```bash
git fetch origin main --depth=1
openproof scan . --base origin/main --fail-on high
```

没有合并基点的浅克隆会让三点 diff 失败；OpenProof 随后用 `base..HEAD`
重试。如果两者都失败，失败会被记录进报告，而不是被悄悄当成"没有改动"。

下一步：[非 Git 项目](04-non-git-projects.md)。
