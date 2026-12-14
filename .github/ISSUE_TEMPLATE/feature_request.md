---
name: Feature request
about: Propose a check, a language, or an integration
title: "[feature] "
labels: ["enhancement"]
---

## Problem

<!-- What can you not do today? Describe the situation, not the solution. -->

## Proposal

<!-- What should OpenProof do? A command line sketch helps. -->

```bash
openproof scan . --your-new-flag
```

## Which part of the tool does this touch?

- [ ] Git change detection
- [ ] Secret detection
- [ ] Static analysis (new tool or language)
- [ ] Dependency audit
- [ ] Test execution
- [ ] Risk engine
- [ ] Reports (Markdown / JSON / schema)
- [ ] Exit codes / CI
- [ ] CLI / UX
- [ ] Documentation

## Alternatives considered

<!-- Existing flags, other tools, or doing nothing. -->

## Scope check

OpenProof's non-goals are deliberate. Confirm your proposal does not require:

- [ ] a paid API or an LLM call
- [ ] uploading code or telemetry
- [ ] a new runtime dependency in the core package
- [ ] modifying the scanned project
- [ ] running arbitrary project scripts

If it requires one of these, explain why the benefit outweighs the constraint.

## Additional context

<!-- Links, prior art, example projects. Do not paste real secrets. -->
