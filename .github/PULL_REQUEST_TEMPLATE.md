## What this changes

<!-- One paragraph. Link the issue it fixes, if any. -->

## Why

<!-- The problem, not the patch. What breaks or is missing today? -->

## How it was tested

```text
python -m unittest discover -s tests   ->  Ran ... OK
python -m pytest tests -q              ->  ... passed
```

<!-- If you ran a real tool (gitleaks, npm, go), say so and on which OS. -->

## Checklist

- [ ] `python -m unittest discover -s tests` is green
- [ ] `python -m pytest tests -q` is green
- [ ] new behaviour has a test (bug fixes: the test fails without the fix)
- [ ] no existing test was deleted, skipped or weakened
- [ ] `README.md` and/or `docs/` updated if the CLI or output changed
- [ ] no new runtime dependency
- [ ] `SKIPPED` / `ERROR` semantics preserved (neither is a pass)
- [ ] no absolute local paths, credentials or personal data in the diff

## Breaking changes

<!-- Exit codes, JSON schema, CLI flags. Write "none" if none. -->
