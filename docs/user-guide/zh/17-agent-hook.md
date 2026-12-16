<!-- lang-nav -->
> **Language:** [English](../en/17-agent-hook.md) | 简体中文

# 17. Agent 验证钩子（pre-commit）

适用于 AI agent（或人）改完代码后，希望**提交动作本身就是门禁**：本轮变更未经本地
扫描，就不该被提交。

## 17.1 显式安装

```bash
cd your-project
openproof install-hook                 # 一次性显式启用
openproof install-hook --fail-on high  # 可选：更严格的阈值
openproof install-hook --uninstall     # 可逆
openproof install-hook --repo /path/to/other/worktree
```

扫描过程绝不安装任何东西。除非你自己运行 `install-hook`，OpenProof 从不改写
`.git/hooks`。命令只写 `<git hooks dir>/pre-commit`，且仅在该文件不存在时写入。
已有钩子时退出 `2` 并保持原样——请在自己的钩子里串联 OpenProof，而不是覆盖它。
卸载只删除带 OpenProof 标记的文件，外来钩子绝不会被删除。

安装出的脚本很短，可直接审计：

```sh
#!/bin/sh
# >>> OpenProof agent verification hook (managed) >>>
# Managed by openproof install-hook; do not edit this block.
# Reversible with: openproof install-hook --uninstall
exec openproof hook --fail-on critical "$@"
# <<< OpenProof agent verification hook (managed) <<<
```

前提是 git 执行钩子的环境里能找到 `openproof` 命令（普通 shell / CI 环境即可）。

## 17.2 提交时执行什么

`openproof hook` 不重写扫描逻辑，它以 `HEAD` 为基准调用既有 PR 模式路径：

```
openproof scan . --since HEAD --format pr-comment --no-report
```

因此：

- 变更文件来自标准库子进程 `git diff --name-only HEAD`；不在该集合里的文件既不会
  被报告，也不能拦截提交。
- 扫描始终从**仓库根**开始。git 路径相对仓库根，所以子目录静默漏报缺陷由修复
  `--since` 的同一份代码规避。
- 发现经过与其他报告相同的路径/密钥脱敏；stdout/stderr 不含本机绝对路径，也不含
  密钥字面量。
- 不写报告文件、不调用 GitHub API、不上传任何内容。
- 首次提交没有 `HEAD`：扫描整棵受版本控制的工作树，因为其中所有文件都是新文件。

## 17.3 门禁行为

| 情况 | 退出码 | `git commit` |
|---|---|---|
| 命中达到 `--fail-on` 的发现 | `1` | 拒绝 |
| 干净 / 发现都在范围外 | `0` | 放行 |
| 不是 git 工作树、钩子状态异常 | `2` | 拒绝 |
| 扫描崩溃 | `3` | 拒绝 |
| 审计无法确认安全 | `4` | 拒绝 |

阈值在安装时写进脚本。要修改就先卸载，再用新的 `--fail-on` 安装。
`--fail-on none` 只关闭发现门禁；检查出错仍然非零退出，扫描器坏了不会被当成干净提交。

## 17.4 边界

- pre-commit 钩子是本地机制。队友需要各自安装；服务端权威门禁仍是 CI。需要服务端
  保证时，把 README §14.1 的 composite action 加进工作流。
- `--since HEAD` 遵循 git diff 语义：已暂存的与未暂存的已跟踪改动都算；未跟踪文件在
  `git add` 之后才进入范围。
- 钩子只通过 `rev-parse` / `diff` 读取 git；不执行 add、commit、stash、push。
- `git commit --no-verify` 是 git 自身的跳过开关，OpenProof 不假装能阻止它。

钩子思想借鉴 pre-commit/pre-commit（MIT），未复制任何上游源码；见
[采用登记册](../../research/OPEN-SOURCE-ADOPTION-REGISTER.md) §15。
