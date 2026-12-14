---
name: Bug report
about: Something behaves differently than the documentation says
title: "[bug] "
labels: ["bug"]
---

## What happened

<!-- One or two sentences. -->

## What you expected

<!-- Quote the README or docs page that says so, if there is one. -->

## Reproduction

```bash
# exact commands, from the directory you ran them in
openproof --version
openproof scan ...
```

Project shape (only what matters):

```text
my-project/
  app.py
  requirements.txt
```

## Exit code and output

```text
paste the terminal output, or the relevant part of openproof-report.json
```

## Environment

| | |
|---|---|
| OpenProof version (`openproof --version`) | |
| Python version (`python --version`) | |
| OS | |
| Installed analyzers (`gitleaks version`, `ruff --version`, `pytest --version`, …) | |
| Installed from | wheel / sdist / source checkout |

## Before you submit

- [ ] I checked `openproof-report.json` → `checks.*.detail` for the reason a
      check was skipped or errored.
- [ ] I read `docs/user-guide/en/14-troubleshooting.md`.
- [ ] The report snippet contains **no real credentials** (paths are redacted by
      default; finding messages are not).
- [ ] This is not a security vulnerability — those go through `SECURITY.md`.
