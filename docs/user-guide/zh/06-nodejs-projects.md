<!-- lang-nav -->
> **语言：** [English](../en/06-nodejs-projects.md) | 简体中文

# 6. Node.js / JavaScript / TypeScript 项目

Node 项目可以获得依赖审计、可选的 lint 检查，以及可选的测试执行。测试运行器
刻意做了严格限制：只有当 `npm test` 脚本的内容是受认可的运行器调用时，
OpenProof 才会执行它。

## 6.1 运行什么

| 检查 | 工具 | 条件 |
|---|---|---|
| 依赖 | `npm audit --json` | 存在 `package.json` 且安装了 `npm` |
| 静态分析 | `eslint -f unix <files>` | 安装了 `eslint` **且**项目已有配置 |
| 测试 | `npm test` | `package.json` 的 `scripts.test` 通过安全检查 |

## 6.2 依赖审计

```bash
cd my-node-app
openproof scan . --output reports
```

`npm audit` 需要一个**锁文件**（`package-lock.json`、`yarn.lock` 或
`pnpm-lock.yaml`）来解析依赖树。两种结果被严格区分：

| 情形 | 状态 | 你应该做什么 |
|---|---|---|
| 有锁文件、registry 可达、无公告 | `PASS` | 无需操作 |
| 发现公告 | `FAIL` / `WARNING` | `npm audit fix`，检查破坏性变更 |
| 磁盘上没有锁文件 | `SKIPPED` | 运行 `npm install` 生成锁文件，再重新扫描 |
| 有锁文件但无法读取 | `ERROR` | 权限/损坏问题；不要当成"干净" |
| registry 不可达 | `ERROR` | 网络/代理问题；审计并未发生 |

`npm audit` 会查询 npm registry。离线时它是 `ERROR`，绝不会是"无漏洞"。

## 6.3 ESLint

只有在**项目已有配置**时才会运行 ESLint，因为 OpenProof 不会把 lint 规则强加
给你的代码库。可识别的配置名：

```text
.eslintrc  .eslintrc.json  .eslintrc.js  .eslintrc.cjs
eslint.config.js  eslint.config.mjs
```

没有配置时，检查为 `SKIPPED`，原因是 `eslint: not installed or no project
config`。请在项目本地安装 ESLint（`npm install --save-dev eslint`），
使其在项目的 `PATH` 里。

> **验证状态：** ESLint 集成已实现，并用夹具做了单元测试，但在本发布候选版中
> **尚未**针对真实的 ESLint 二进制运行过。在你亲自试用前，请将其输出视为
> 未经证实。

## 6.4 测试执行与安全策略

只有在**全部**满足以下条件时才运行 `npm test`：

1. `package.json` 含有字符串 `scripts.test`。
2. 脚本内容恰好是以下之一：
   `vitest`、`vitest run`、`jest`、`jest --ci`、`jest --runinband`、
   `node --test`、`node --test .`、`mocha`、`tsx --test`、
   `python -m pytest`、`pytest`。
3. 内容不含任何：`install`、`uninstall`、`rm `、`del `、`deploy`、
   `publish`、`db:`、`migrate`、`clean`、`build`、`git push`、`curl`、`wget`、
   `sudo`、`format`、`-e `、`--eval`、`-p `、`--print`、`&&`、`;`、`|`、`` ` ``、
   `$(`。
4. `package.json` 中**没有** `pre*` / `post*` 生命周期钩子（npm 会自动运行
   这些钩子，所以看起来安全的 `test` 仍可能被破坏性钩子包裹）。
5. `.npmrc` 没有设置 `script-shell` 或 `node-options`（它们能重定向实际执行
   的内容）。

其他任何情况都是 `SKIPPED`，原因是 `Test script skipped by safety policy`，
并且 detail 里会引用违规脚本。像
`"test": "npm run build && node scripts/test.js"` 这样的自定义脚本**不会**
运行——这是设计如此，不是 bug。

想让自定义配置也能获得测试覆盖，请在 `scripts.test` 中暴露一个规范运行器
（例如 `"test": "jest"`），其余逻辑放到你自己运行的独立脚本里。

## 6.5 例子

```json
{
  "name": "demo",
  "scripts": { "test": "node --test" },
  "dependencies": { "lodash": "4.17.20" }
}
```

```bash
npm install                 # 创建 package-lock.json
openproof scan . --output reports
```

安装 `npm` 后的预期形态：依赖审计运行并报告已知的 `lodash` 公告；
测试通过 `node --test` 运行；除非你添加配置，否则 ESLint 为 `SKIPPED`。

## 6.6 TypeScript

`.ts` 和 `.tsx` 文件被识别为 TypeScript。静态分析仍需要 ESLint 配置和二进制；
类型检查（`tsc --noEmit`）**不在** 0.1.0rc1 范围内。

下一步：[Go 项目](07-go-projects.md)。
