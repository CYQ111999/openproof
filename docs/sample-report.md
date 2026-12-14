# OpenProof Audit Report

## 1. Project Information

- **Path:** `<redacted-project-path>`
- **Tool:** OpenProof 0.1.0rc1
- **Schema:** `1.0`
- **Branch:** `master`

## 2. Scan Time

- `2026-12-10T05:25:54+00:00`

## 3. Git Change Overview

- **Changed files:** 6
- **Lines:** +51 / -0
- **Excluded binary:** 0, **oversized:** 0
- **Note:** No changed files; scanned all source files in project root (6 file(s)).

| File | Type | Language | + | - |
|---|---|---|---:|---:|
| `README.md` | project-source | markdown | 1 | 0 |
| `conftest.py` | project-source | python | 12 | 0 |
| `src/app.py` | project-source | python | 15 | 0 |
| `src/main.go` | project-source | go | 7 | 0 |
| `src/工具 函数.py` | project-source | python | 6 | 0 |
| `tests/test_app.py` | project-source | python | 10 | 0 |

## 4. Tools & Versions

| Check | Tool | Version | Available | Ran |
|---|---|---|---|---|
| Secret Detection | `gitleaks` | version is set by build process | yes | yes |
| Static Analysis | `multi-tool` | ruff=ruff 0.17.6, bandit=bandit.EXE 1.9.4 | yes | yes |
| Dependency Audit | `multi-auditor` | pip-audit=pip-audit 2.10.1 | yes | yes |
| Automated Tests | `pytest` | pytest 9.2.0 | yes | yes |
| Git Changes | `git` | git version 2.55.0.windows.3 | yes | yes |

## 5. Secret Detection

- **Status:** FAIL
- **Summary:** gitleaks found 2 potential secret(s)
- **Detail:**      ○     │╲     │ ○     ○ ░     ░    gitleaks  [90m1:25PM[0m [32mINF[0m scan completed in 10.5ms [90m1:25PM[0m [31mWRN[0m leaks found: 2 

| Severity | Confidence | File | Line | Message |
|---|---|---|---:|---|
| HIGH | high | `src/app.py` | 5 | Identified a pattern that may indicate AWS credentials, risking unauthorized cloud resource access and data breaches on AWS platforms. — evidence: `(redacted by gitleaks)` |
| HIGH | high | `src/工具 函数.py` | 2 | Uncovered a GitHub Personal Access Token, potentially leading to unauthorized repository access and sensitive content exposure. — evidence: `(redacted by gitleaks)` |

## 6. Static Analysis

- **Status:** WARNING
- **Summary:** ruff reported 1 issue(s); bandit reported 5 issue(s)
- **Tool note:** go vet: no go.mod (module mode required)
- **Detail:** ruff reported 1 issue(s) | bandit reported 5 issue(s) | SKIPPED go vet: no go.mod (module mode required)

| Severity | Confidence | File | Line | Message |
|---|---|---|---:|---|
| MEDIUM | high | `src\app.py` | 2 | F401 [*] `os` imported but unused |
| MEDIUM | high | `<redacted-project-path>\src\app.py` | 6 | Possible hardcoded password: '<redacted>' |
| MEDIUM | high | `<redacted-project-path>\src\app.py` | 15 | Use of possibly insecure function - consider using safer ast.literal_eval. |
| MEDIUM | high | `<redacted-project-path>\src\工具 函数.py` | 2 | Possible hardcoded password: '<redacted>' |
| MEDIUM | high | `<redacted-project-path>\tests\test_app.py` | 6 | Use of assert detected. The enclosed code will be removed when compiling to optimised byte code. |
| MEDIUM | high | `<redacted-project-path>\tests\test_app.py` | 10 | Use of assert detected. The enclosed code will be removed when compiling to optimised byte code. |

## 7. Dependency Vulnerabilities

- **Status:** PASS
- **Summary:** 1 auditor(s): PASS; 0 finding(s)
- **Detail:** pip-audit: No known vulnerable Python packages (pip-audit)

_No findings reported by the tool that ran._

## 8. Automated Tests

- **Status:** FAIL
- **Summary:** pytest -q failed (exit 1), 1 failure(s)
- **Detail:** .F                                                                       [100%] ================================== FAILURES =================================== ________________________________ test_add_fail ________________________________      def test_add_fail(): >       assert add(1, 2) == 4  # deliberate failure         ^^^^^^^^^^^^^^^^^^^^^ E       assert 3 == 4 E        +  where 3 = add(1, 2)  tests\test_app.py:10: AssertionError =========================== short test summary info =========================== FAILED tests\test_app.py::test_add_fail - assert 3 == 4 1 failed, 1 passed in 0.13s 

| Severity | Confidence | File | Line | Message |
|---|---|---|---:|---|
| HIGH | high | `-` | - | tests\test_app.py:10: AssertionError |
| HIGH | high | `-` | - | FAILED tests\test_app.py::test_add_fail - assert 3 == 4 |

## 9. Risk Assessment

### Overall: HIGH

| Dimension | Level | Reason |
|---|---|---|
| Security Risk | HIGH | Secret Detection: FAIL: gitleaks found 2 potential secret(s) (max severity HIGH) |
| Code Quality | MEDIUM | Static Analysis: WARNING: ruff reported 1 issue(s); bandit reported 5 issue(s) (max severity MEDIUM) |
| Dependency Risk | LOW | Dependency Audit: PASS: 1 auditor(s): PASS; 0 finding(s) |
| Test Results | HIGH | Automated Tests: FAIL: pytest -q failed (exit 1), 1 failure(s) (max severity HIGH) |
| Check Coverage | LOW | 4/4 checks executed (100.0%). Not executed: none. |

**Rationale:** Concrete issue(s) found; overall reflects worst finding.

## 10. Check Coverage

- **Executed:** 4/4 (100.0%)
- **Not executed:** none

> SKIPPED and ERROR are never counted as PASS. Low coverage means the result cannot be treated as a safety certificate.

## 11. Issues & Locations

- **HIGH** [secrets] `src/app.py:5` — Identified a pattern that may indicate AWS credentials, risking unauthorized cloud resource access and data breaches on AWS platforms.
- **HIGH** [secrets] `src/工具 函数.py:2` — Uncovered a GitHub Personal Access Token, potentially leading to unauthorized repository access and sensitive content exposure.
- **MEDIUM** [static] `src\app.py:2` — F401 [*] `os` imported but unused
- **MEDIUM** [static] `<redacted-project-path>\src\app.py:6` — Possible hardcoded password: '<redacted>'
- **MEDIUM** [static] `<redacted-project-path>\src\app.py:15` — Use of possibly insecure function - consider using safer ast.literal_eval.
- **MEDIUM** [static] `<redacted-project-path>\src\工具 函数.py:2` — Possible hardcoded password: '<redacted>'
- **MEDIUM** [static] `<redacted-project-path>\tests\test_app.py:6` — Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- **MEDIUM** [static] `<redacted-project-path>\tests\test_app.py:10` — Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- **HIGH** [tests] `-` — tests\test_app.py:10: AssertionError
- **HIGH** [tests] `-` — FAILED tests\test_app.py::test_add_fail - assert 3 == 4

## 12. Fix Recommendations

- [secrets] HIGH at src/app.py:5: Identified a pattern that may indicate AWS credentials, risking unauthorized cloud resource access and data breaches on AWS platforms.
- [secrets] HIGH at src/工具 函数.py:2: Uncovered a GitHub Personal Access Token, potentially leading to unauthorized repository access and sensitive content exposure.
- [static] MEDIUM at src\app.py:2: F401 [*] `os` imported but unused
- [static] MEDIUM at <redacted-project-path>\src\app.py:6: Possible hardcoded password: '<redacted>'
- [static] MEDIUM at <redacted-project-path>\src\app.py:15: Use of possibly insecure function - consider using safer ast.literal_eval.
- [static] MEDIUM at <redacted-project-path>\src\工具 函数.py:2: Possible hardcoded password: '<redacted>'
- [static] MEDIUM at <redacted-project-path>\tests\test_app.py:6: Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- [static] MEDIUM at <redacted-project-path>\tests\test_app.py:10: Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- [tests] HIGH at unknown location: tests\test_app.py:10: AssertionError
- [tests] HIGH at unknown location: FAILED tests\test_app.py::test_add_fail - assert 3 == 4

## 13. Incomplete Checks & Reasons

_All checks executed. No incomplete checks._

---

_Generated by OpenProof. Reports evidence from real local tools only; it does not upload your code._
