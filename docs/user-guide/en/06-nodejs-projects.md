<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/06-nodejs-projects.md)

# 6. Node.js / JavaScript / TypeScript projects

Node projects get dependency auditing, optional linting and optional test
execution. The test runner is deliberately restrictive: OpenProof will only run
a `npm test` script whose body is a recognised test runner invocation.

## 6.1 What runs

| Check | Tool | Condition |
|---|---|---|
| Dependencies | `npm audit --json` | `package.json` exists and `npm` is installed |
| Static analysis | `eslint -f unix <files>` | `eslint` is installed **and** the project already has a config |
| Tests | `npm test` | `package.json` has a `scripts.test` that passes the safety check |

## 6.2 Dependency audit

```bash
cd my-node-app
openproof scan . --output reports
```

`npm audit` needs a **lockfile** (`package-lock.json`, `yarn.lock` or
`pnpm-lock.yaml`) to resolve the dependency tree. Two outcomes are kept
distinct:

| Situation | Status | What you should do |
|---|---|---|
| Lockfile present, registry reachable, no advisories | `PASS` | nothing |
| Advisories found | `FAIL` / `WARNING` | `npm audit fix`, review breaking changes |
| No lockfile on disk | `SKIPPED` | run `npm install` to create one, then re-scan |
| Lockfile exists but cannot be read | `ERROR` | permissions/corruption; do not read this as clean |
| Registry unreachable | `ERROR` | network/proxy issue; the audit did not happen |

`npm audit` queries the npm registry. Offline, it is `ERROR`, never "no
vulnerabilities".

## 6.3 ESLint

ESLint is run **only if the project already has a config**, because OpenProof
will not impose lint rules on your codebase. Recognised config names:

```text
.eslintrc  .eslintrc.json  .eslintrc.js  .eslintrc.cjs
eslint.config.js  eslint.config.mjs
```

Without one, the check is `SKIPPED` with `eslint: not installed or no project
config`. Install ESLint locally (`npm install --save-dev eslint`) so it is on
`PATH` inside the project.

> **Verification status:** the ESLint integration is implemented and unit-tested
> with fixtures, but has **not** been run against a real ESLint binary in this
> release candidate. Treat its output as unproven until you try it.

## 6.4 Test execution and the safety policy

`npm test` is run only when **all** of the following hold:

1. `package.json` contains a string `scripts.test`.
2. The script body is exactly one of:
   `vitest`, `vitest run`, `jest`, `jest --ci`, `jest --runinband`,
   `node --test`, `node --test .`, `mocha`, `tsx --test`,
   `python -m pytest`, `pytest`.
3. The body contains none of: `install`, `uninstall`, `rm `, `del `, `deploy`,
   `publish`, `db:`, `migrate`, `clean`, `build`, `git push`, `curl`, `wget`,
   `sudo`, `format`, `-e `, `--eval`, `-p `, `--print`, `&&`, `;`, `|`, `` ` ``,
   `$(`.
4. There is **no** `pre*` / `post*` lifecycle hook in `package.json` (npm runs
   those automatically, so a safe-looking `test` could still be wrapped by a
   destructive hook).
5. `.npmrc` does not set `script-shell` or `node-options` (those can redirect
   what actually executes).

Anything else is `SKIPPED` with `Test script skipped by safety policy` and the
offending script quoted in the detail. A custom script such as
`"test": "npm run build && node scripts/test.js"` will **not** run — that is by
design, not a bug.

To get test coverage with a custom setup, expose a canonical runner in
`scripts.test` (for example `"test": "jest"`) and keep the rest in a separate
script you run yourself.

## 6.5 Example

```json
{
  "name": "demo",
  "scripts": { "test": "node --test" },
  "dependencies": { "lodash": "4.17.20" }
}
```

```bash
npm install                 # creates package-lock.json
openproof scan . --output reports
```

Expected shape with `npm` installed: dependency audit runs and reports the
known `lodash` advisory; tests run via `node --test`; ESLint is `SKIPPED`
unless you add a config.

## 6.6 TypeScript

`.ts` and `.tsx` files are detected as TypeScript. Static analysis still needs
an ESLint config and binary; type checking (`tsc --noEmit`) is **not** part of
0.1.0rc1.

Next: [Go projects](07-go-projects.md).
