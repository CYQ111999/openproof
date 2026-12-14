# Final Package Verification — OpenProof 0.1.0rc1

Audit date: 2026-12-13. Method: hashes recomputed from the actual files in `dist/` (not copied from any prior report); source consistency checked by rebuilding into a throwaway directory; installation verified in fresh virtual environments.

## 1. Artifacts (recomputed from current files)

| Field | Wheel | sdist |
|---|---|---|
| Full filename | `openproof-0.1.0rc1-py3-none-any.whl` | `openproof-0.1.0rc1.tar.gz` |
| Size (bytes) | 85,898 | 224,784 |
| SHA-256 (64 hex) | `e9762efa536525e29d8da702090fc1bb53878c3b023bd8d9fc034e44206f9f87` | `46ecf8db4b647780b437db12d37093bc2e75589906f70457aebef357f0c33638` |
| File mtime (local) | 2026-12-13 16:52:28 | 2026-12-13 16:54:36 |
| Version inside artifact | `0.1.0rc1` | `0.1.0rc1` |

The full hashes match the shortened values quoted in the previous public-preparation report (`e9762efa…06f9f87`, `46ecf8db…33638`). **No difference.** They were independently recomputed here; no value was transcribed.

## 2. Build command & environment

- Command used for the artifacts in `dist/`:

  ```bash
  PYTHONPATH=".deps;." python - <<'PY'
  import setuptools.build_meta as bm
  bm.build_wheel("dist")
  bm.build_sdist("dist")
  PY
  ```

  (`python -m build` is unavailable in this offline environment; `setuptools.build_meta` is the same PEP 517 backend, invoked directly.)

- Build environment: Windows 11, CPython 3.13.x, setuptools/wheel from the local `.deps/` directory, no network install, `--no-isolation` equivalent. `pyproject.toml` version `0.1.0rc1` and `openproof/__init__.py` `__version__` both agree.

## 3. Consistency with current source and reproducibility (corrected 2026-12-13)

Two **independent fresh builds** were made into two separate throwaway directories from the current source, then compared to each other and to the files in `dist/`.

### 3.1 Content equivalence — PASS

| Check | Result |
|---|---|
| Wheel member names + per-member SHA-256: build1 vs build2 | **identical** |
| sdist member names + per-member SHA-256: build1 vs build2 | **identical** |
| Wheel content: fresh build vs `dist/` artifact | **identical** |
| sdist content: fresh build vs `dist/` artifact | **identical** |
| Wheel entries whose **bytes** differ between builds | **0 of 22** |

Every packaged file has the same bytes across builds. Package **content is reproducible**.

### 3.2 Byte-level reproducibility — NOT IMPLEMENTED

Archive-level SHA-256 is **different for every build**, including two builds made seconds apart from identical source:

| Artifact | Build 1 SHA-256 | Build 2 SHA-256 | Equal? |
|---|---|---|---|
| wheel | `9cc4507b3a6ca796d1b5597c80f07894af71fa151e225038c1ae39b002045d48` | `64ac9a9342505f9bfe2390109227e205c098a561b8438265fe6fe237c1faf948` | **No** |
| sdist | `65aa93ee8ffbb4c04785461967c1327178e32dbbbb51724b1c1f44ff59f1c046` | `011f80616d446bfd85bd5b7dca074420391abf66331ee8d4e6fc668c81093062` | **No** |

Root cause, isolated: in the wheel, **6 of 22 ZIP entries carry a different `date_time`**; **0 entries have differing content bytes**. The sdist `.tar.gz` additionally embeds a gzip header mtime and per-member mtimes. No source file, dependency, version string, or metadata field differs.

**Explicit status: byte-for-byte reproducible builds are NOT implemented.** The published SHA-256 in §1 pins the exact `dist/` file shipped today; it is **not** a value another developer will reproduce by rebuilding. A cooperating developer verifies equivalence by comparing per-file hashes inside the archive, not by comparing the archive hash. Achieving byte-level reproducibility would require pinning `SOURCE_DATE_EPOCH` and normalizing ZIP/tar metadata — deliberately **not** attempted in this audit round, per the no-large-refactor constraint.

### 3.3 Conclusion

`dist/` artifacts faithfully represent current source, are installable, and are content-reproducible. No rebuild was performed in place, so the §1 hashes remain valid. Do not describe this as "byte-level reproducible."

## 4. Clean-room installation & execution

Fresh venvs (no source tree on `PYTHONPATH`), created this round:

| Test | Command / condition | Result |
|---|---|---|
| wheel install | `python -m venv … && venv/Scripts/python.exe -m pip install dist/openproof-…whl` | exit 0, `Successfully installed openproof-0.1.0rc1` |
| wheel CLI version | `python -m openproof.cli --version` | `openproof 0.1.0rc1` |
| wheel CLI help | `python -m openproof.cli scan --help` | Real flags shown: `--base --format --output --no-report --fail-on --fail-on-incomplete --no-baseline --include-path --no-path` |
| wheel real scan | Scan a demo containing fake AWS key `AKIAZZ7Q2XK9MN4PQTUV` | exit **1**, `Final Risk Level: CRITICAL`, gate `BLOCK`, Markdown + JSON reports written |
| installed-package privacy | JSON `project_path` = `<redacted-project-path>`; drive-letter path regex = 0 hits | PASS |
| sdist install | fresh venv, local build deps copied in, `pip install dist/openproof-…tar.gz` | exit 0, `Successfully built openproof`, CLI `--version` = `0.1.0rc1` |

## 5. Package content audit

- Wheel: 23 members — `openproof/` 16 modules, `LICENSE`, dist-info (`METADATA`, `WHEEL`, `RECORD`, `entry_points.txt`, `top_level.txt`). No tests, fixtures, caches, logs, baseline, or release archive.
- sdist: 81 files — source + license + public docs (incl. 36 bilingual user-guide files). Forbidden-token scan: **0 hits** for `.deps`, `.tools`, `fixtures/`, `tests/`, `audit-real-scan/`, `reports/`, `final-verification/`, `.log`, `RELEASE-0.1.0rc1/`, `FINAL-`, `docs/launch/`, `baseline.json`, `.git`.
- **Release archive is not packed**: `docs/RELEASE-0.1.0rc1/` is pruned by `MANIFEST.in` (`prune docs/RELEASE-0.1.0rc1`), including this verification doc, the public-file manifest, and the bilingual/decision audits. It can never go stale inside the archive it describes.
- The project's own `.openproof-baseline.json` is explicitly excluded (`MANIFEST.in` line 57).

## 6. Verdict

**PASS with one explicit limitation.** Artifacts are content-reproducible, hash-stable since the last in-place build, installable in clean environments (wheel **and** sdist, both verified this round with CLI `--version` = `0.1.0rc1`), executable from the installed copy, privacy-preserving, and free of internal/test-only material. **Byte-level reproducible builds are not implemented** — archive SHA-256 changes on every rebuild due to embedded timestamps (§3.2). This does not block repository creation; it does mean downstream consumers must verify by per-file content hash, and it should be recorded as a known limitation before any Tag/Release.
