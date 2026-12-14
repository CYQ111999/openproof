# Bilingual Consistency Audit — OpenProof 0.1.0rc1

Audit date: 2026-12-13. Scope: manual semantic review of four high-risk topics across `docs/user-guide/en/` and `docs/user-guide/zh/`, cross-checked against the real code (`openproof/exit_codes.py`, `openproof/cli.py`, `openproof/baseline.py`). Literal checks were used only as an aid; the verdict is based on reading both versions.

## 1. Topic 4.1 — Installation (`01-installation.md`)

| Requirement | EN | ZH | Code/reality | Consistent |
|---|---|---|---|---|
| Python version | §1.1 `>=3.9`; only CPython 3.13 actually executed | §1.1 identical in Chinese | `pyproject.toml requires-python = ">=3.9"` | Yes |
| Windows steps | wheel, venv `.venv\Scripts\activate`, `py --version` fallback | same commands, same fallback | Real CLI/venv flow | Yes |
| venv creation | `python -m venv .venv` in §1.2 / §1.4 | same | — | Yes |
| pip install | `pip install openproof-0.1.0rc1-py3-none-any.whl`; sdist/editable variants | identical commands | Verified this round (§4 of FINAL-PACKAGE-VERIFICATION) | Yes |
| Verify install | `--version` + `scan --help`, both exit 0 | same | Verified in clean venv this round | Yes |
| Uninstall | `python -m pip uninstall openproof` | identical | Standard pip | Yes |
| Linux/macOS limit | "supported as pure-Python, **not** validated for this RC" | 中文明确"尚未实测" | Only Windows 11 + CPython 3.13 executed | Yes |

**Issue found:** none. Both languages mark unvalidated platforms as unvalidated; neither claims cross-platform verification.

## 2. Topic 4.2 — Baseline (`15-baseline.md`)

| Requirement | EN | ZH | Code | Consistent |
|---|---|---|---|---|
| Purpose: acknowledge known synthetic fixtures from THIS repo, not a global ignore | §"The problem"/"What OpenProof does instead" | same in Chinese | `openproof/baseline.py` project-local file | Yes |
| Match condition | exact repo-relative path + full-line `sha256:` + optional canonical rule + reason; Windows folds `\`/`/`, POSIX treats `\` literally | identical table rows | `normalize_path()` behaviour | Yes |
| Byte-identical duplicates | warn, ignore, one acknowledged record | 中文"带明确警告地忽略…只产生一条认可记录" | `baseline.py` | Yes |
| Conflicting duplicates | reject whole file, `baseline_status: conflict`, no first-wins | 中文"拒绝整份…没有第一条胜出的裁决" | fail-closed conflict | Yes |
| SHA-256 fingerprint meaning | `baseline_file_sha256` = content fingerprint of exact bytes read, detects drift | 中文逐条对应 | report field | Yes |
| Not a digital signature | explicit "**not** a digital signature; does not prove authorship or correctness" | 中文"不是数字签名…不能证明是谁写了这个文件" | — | Yes |
| `--no-baseline` | loads nothing even if file exists/conflicts; `disabled`; raw/ack/effective printed; risk & exit like unbaselined | 中文逐项相同 | CLI flag + scanner | Yes |
| Trusted config / review in PR | "A baseline is trusted project configuration; review baseline files in pull requests" | 中文"baseline 是可信的项目配置；请像审其他源文件一样在 PR 中审查" | — | Yes |
| Do not add exceptions freely | drift must be compared manually; real secrets remain effective | 中文一致 | — | Yes |

**Issue found:** none. Note the literal counts differ (English repeats "duplicate", Chinese uses 重复) — this is translation vocabulary, not semantic divergence.

## 3. Topic 4.3 — Exit codes and risk levels (`10-risk-and-rules.md`, `11-cli-reference.md`, `12-ci-cd.md`)

Code truth from `openproof/exit_codes.py`: `0 OK`, `1 FINDINGS`, `2 USAGE`, `3 SCAN_FAILED`, `4 INCOMPLETE`, `5 REPORT_FAILED`.

| Code | Requested definition | EN §12.2 | ZH §12.2 | Code | Consistent |
|---|---|---|---|---|---|
| 0 | scan complete, nothing at threshold | "nothing at or above the threshold" | "没有达到或超过阈值的内容" | OK | Yes |
| 1 | scan complete, finding at threshold | "a real finding blocks" | "真实发现造成阻断" | FINDINGS | Yes |
| 2 | argument/usage error | "command was wrong (bad path/flag)" | "命令写错了（路径/参数错误）" | USAGE | Yes |
| 3 | scan internal failure | "the scan crashed" | "扫描崩溃" | SCAN_FAILED | Yes |
| 4 | cannot confirm safety | "a check errored / audit incomplete" | "某项检查出错 / 审计不完整" | INCOMPLETE | Yes |
| 5 | report write failed | "scan ran, reports could not be written"; explicitly not a vulnerability | 中文同义，且强调不要称为漏洞 | REPORT_FAILED | Yes |

- Risk levels `CRITICAL / HIGH / MEDIUM / LOW` and severity→level mapping tables in §10.2 are character-for-character aligned across EN/ZH (verified counts equal).
- §10.7 both state `risk.overall` is **not** the gate; only finding severity vs `--fail-on` and the ERROR/INCOMPLETE paths matter. Matches `evaluate()`.
- `--fail-on` default `critical`, `ERROR → 4`, `SKIPPED` lowers coverage not pass — both languages agree with code.

**Issue found:** none. No code change needed. Requested definitions match actual behavior and both docs.

## 4. Topic 4.4 — CI/CD (`12-ci-cd.md`)

| Requirement | EN | ZH | Consistent |
|---|---|---|---|
| Example is static-only | README-level note §12: "static example", YAML-parsed locally, **not** executed on GitHub Actions | 中文"静态示例…尚未在 GitHub Actions 上实际运行过" | Yes |
| Exit codes affect workflow | §12.5 workflow captures rc, uploads artifacts, re-exits with original code | same YAML and explanation | Yes |
| What blocks CI | `--fail-on high` → exit 1 on HIGH+; exit 2/3/4/5 also fail job | 中文一致 | Yes |
| `--fail-on-incomplete` | turns skipped gate check into exit 4 | 中文同义 | Yes |
| Unverified environments | Linux/macOS, Python 3.9–3.12, eslint, GitHub Actions online — all marked unverified | 中文逐项标为未验证 | Yes |

**Issue found:** none.

## 5. Method and result

- Manual review: read both languages of all four topics side by side, line by line where semantics matter (exit-code tables, baseline conflict rules, verification claims).
- Assisted checks: counted key tokens (`--fail-on`, `--no-baseline`, `sha256:`, `CRITICAL/HIGH/MEDIUM/LOW`, exit codes 0–5). Differences were only language vocabulary; no missing concept was found.
- Code cross-check: `exit_codes.py`, `cli.py`, `baseline.py`, and `pyproject.toml` confirm documented behavior.
- Earlier repo-wide link check: 205 relative links, 0 broken; README 50 anchors valid; 8 YAML blocks parse. Re-validated this round after doc edits (see PRE-PUBLICATION-DECISION).

**Final verdict: PASS.** No semantic inconsistencies requiring a fix in the four audited topics. No code or documentation edits were needed for this section. Both English and Chinese users receive the same instructions, the same safety boundaries, and the same list of unverified items.
