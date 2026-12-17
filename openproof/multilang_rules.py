"""Additive multi-language / configuration credential rules (stdlib only).

This module EXTENDS the built-in detector to configuration ecosystems
(``.env``, YAML / JSON / TOML / INI, CI variables) and to common language
hardcoded-assignment styles. It never rewrites, re-scores or removes an
existing finding: :func:`scan_multilang` returns only NEW findings that the
caller merges with line-level de-duplication (existing rules win a line).

False-positive control is the core of this module, not the number of regexes:

1. Placeholder / example / template / env-indirection values are dropped for
   heuristic assignment rules and downgraded for token-prefix rules. The
   existing "placeholder downgrade" semantics are preserved and extended to
   the new languages.
2. Test / fixture / example paths downgrade confidence to ``possible`` and
   lower severity by one grade -- never silently dropped, so a real leak in a
   test file is still visible.
3. A Shannon-entropy floor filters human words, repeated characters and
   sequential filler that merely happen to be long enough. Real random keys
   have high character diversity; this floor has a concrete basis (base64
   random strings average >5 bits/char, hex ~3.7, prose <3).
4. Key-name heuristics cover snake_case, camelCase, SCREAMING_SNAKE and
   kebab-case so a value is considered only next to a credential-shaped key.

Privacy: every value written to ``evidence`` passes through
:func:`openproof.utils.redact_secret`. No absolute path, no full credential
and no network/upload is involved.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import Finding, Severity
from .utils import redact_secret

# Share the producing-tool name so explain / SARIF / gate mappings treat these
# findings exactly like the existing built-in regex findings.
TOOL_NAME = "openproof-builtin-regex"

# (name, regex, severity, confidence, description)
# High-confidence, clearly-namespaced token prefixes. These are additive new
# categories; the existing PATTERNS table is left untouched.
MULTILANG_PATTERNS: List[Tuple[str, re.Pattern, Severity, str, str]] = [
    (
        "stripe_live_key",
        re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{16,}\b"),
        Severity.CRITICAL, "high", "Stripe live secret key",
    ),
    (
        "anthropic_api_key",
        re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
        Severity.CRITICAL, "high", "Anthropic API key",
    ),
    (
        "npm_access_token",
        re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"),
        Severity.CRITICAL, "high", "npm access token",
    ),
    (
        "gitlab_pat",
        re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
        Severity.CRITICAL, "high", "GitLab personal access token",
    ),
    (
        "sendgrid_api_key",
        re.compile(r"\bSG\.[A-Za-z0-9_-]{22,}\.[A-Za-z0-9_-]{22,}\b"),
        Severity.HIGH, "high", "SendGrid API key",
    ),
    (
        "google_oauth_token",
        re.compile(r"\bya29\.[0-9A-Za-z_-]{20,}\b"),
        Severity.HIGH, "high", "Google OAuth access token",
    ),
]

# Metadata for the heuristic assignment categories. Kept as a table so
# --format explain can report the real declared severity/confidence/source.
ASSIGN_RULES: Dict[str, Tuple[Severity, str, str, str]] = {
    "config_credential_assignment": (
        Severity.MEDIUM, "possible",
        "Credential-shaped key assigned a high-entropy value in a config/CI file",
        "built-in multi-language rule 'config_credential_assignment'",
    ),
    "code_hardcoded_secret": (
        Severity.MEDIUM, "possible",
        "Credential-shaped key assigned a high-entropy string literal in source code",
        "built-in multi-language rule 'code_hardcoded_secret'",
    ),
}

# Extended placeholder vocabulary (the original detector's PLACEHOLDER_RE is
# deliberately left unchanged). Values matching this are non-credentials.
FP_PLACEHOLDER_RE = re.compile(
    r"(?i)("
    r"example|sample|placeholder|your[_-]?|<[^>]+>|\$\{|\{\{|\$env|"
    r"xxx+|dummy|test[_-]?key|changeme|change[_-]?me|replace[_-]?me|"
    r"insert[_-]?|todo|tbd|redacted|foobar|placeholder|"
    r"process\.env|os\.(?:getenv|environ)|System\.getenv|getenv\(|"
    r"^\*{2,}$|^[0-9]+$|^(?:true|false|null|none|undefined)$|"
    r"^(?:password|secret|token|admin|root|toor|letmein)$"
    r")"
)

# Paths that conventionally hold fixtures/examples, not production secrets.
_TEST_PATH_RE = re.compile(
    r"(?i)(^|/)(tests?|specs?|fixtures?|mocks?|examples?|samples?|testdata)(/|$)"
)

_CONFIG_SUFFIXES = frozenset(
    {".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".properties",
     ".tf", ".tfvars", ".conf", ".env"}
)
_CODE_SUFFIXES = frozenset(
    {".py", ".pyw", ".go", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".java",
     ".kt", ".rs", ".rb", ".php", ".cs", ".swift", ".sh", ".bash", ".zsh"}
)

# Credential-shaped key covering snake_case, camelCase, SCREAMING_SNAKE and
# kebab-case (matched case-insensitively).

_KEY = (
    r"[A-Za-z0-9_.-]{0,40}(?:"
    r"api[_-]?key|apikey|secret[_-]?key|secretkey|access[_-]?token|"
    r"auth[_-]?token|client[_-]?secret|private[_-]?key|password|passwd|pwd|"
    r"secret|token|credential|access[_-]?key[_-]?id|secret[_-]?access[_-]?key|"
    r"db[_-]?password|database[_-]?url|connection[_-]?string|"
    r"encryption[_-]?key|signing[_-]?key|webhook[_-]?secret|"
    r"authorization|bearer"
    r")[A-Za-z0-9_.-]{0,40}"
)
_ASSIGN_RE = re.compile(
    r"[\"']?(?P<key>" + _KEY + r")[\"']?\s*[:=]\s*[\"']?"
    r"(?P<value>[A-Za-z0-9+/=_.:@%\-]{12,200})",
    re.IGNORECASE,
)

# URIs are already covered by the dedicated ``db_connection_uri`` built-in
# rule; skip them here so the heuristic assignment rule does not overlap.
_URL_SCHEME_RE = re.compile(
    r"(?i)^(?:https?|ftp|file|ssh|git|postgres(?:ql)?|mysql|mongodb(?:\+srv)?|"
    r"redis|amqp)://"
)


def detect_language_kind(relpath: str) -> str:
    """Classify a repo-relative path into a rule family (no file walking)."""
    norm = relpath.replace("\\", "/")
    name = Path(norm).name.lower()
    suffix = Path(norm).suffix.lower()
    if name == ".env" or name.startswith(".env."):
        return "dotenv"
    if "/.github/workflows/" in norm or name in {".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile"}:
        return "ci"
    if suffix in _CONFIG_SUFFIXES:
        return "config"
    if suffix in _CODE_SUFFIXES:
        return "code"
    # Content-feature fallback is applied by _scan_assignments only when the
    # text itself looks like a dotenv/config blob; unknown stays "other".
    return "other"


def shannon_entropy(value: str) -> float:
    """Per-character Shannon entropy in bits (basis for the entropy floor)."""
    if not value:
        return 0.0
    n = len(value)
    counts = Counter(value)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _lower(severity: Severity) -> Severity:
    order = (Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL)
    idx = order.index(severity)
    return order[max(0, idx - 1)]


def _is_sequential(value: str) -> bool:
    """Detect trivial ordered runs; real credentials are randomly generated."""
    if len(value) < 6:
        return False
    s = value.lower()
    for step in (1, -1):
        if all(ord(s[i + 1]) - ord(s[i]) == step for i in range(len(s) - 1)):
            return True
    for alphabet in ("abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiopasdfghjklzxcvbnm"):
        if s in alphabet or alphabet.startswith(s):
            return True
    return False


def _value_ok(value: str) -> bool:
    """Entropy/structure gate for heuristic assignments."""
    if not (12 <= len(value) <= 200):
        return False
    if _URL_SCHEME_RE.match(value):
        return False
    if len(set(value)) <= 1:                     # aaaaaaaaaaaa
        return False
    if value.isdigit():                          # 12345678901234
        return False
    if _is_sequential(value):                    # abcdefghijklmnop
        return False
    # A bare lower-case identifier (``get_password``, ``my_secret_key``) is a
    # code symbol / function reference, not a literal credential. Real random
    # credentials mix case, digits or symbols to sustain entropy; a pure
    # lower-case word is a false-positive source in ordinary source files.
    if re.fullmatch(r"[a-z][a-z_]*", value):
        return False
    # Dotted lower-case chains (``result.checks.get``, ``lines.extend``) are
    # method/attribute references, not literals. A key named ``secrets`` is
    # frequently just a local variable; its value being a dotted code chain
    # is the strongest signal it is not a credential.
    if re.fullmatch(r"[a-z][a-z_0-9]*(?:\.[a-z][a-z_0-9]*)+", value):
        return False
    if shannon_entropy(value) < 3.0:             # prose / filler
        return False
    return True


def _looks_like_dotenv_content(text: str) -> bool:
    """Feature fallback: >=3 credential-shaped KEY=value lines in first 60."""
    hits = 0
    for line in text.splitlines()[:60]:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_.-]*\s*=", line) and _ASSIGN_RE.search(line):
            hits += 1
            if hits >= 3:
                return True
    return False


def find_rule(category: str) -> Optional[Dict[str, str]]:
    """Return explain metadata for a multi-language category, if known."""
    for name, _pattern, severity, confidence, desc in MULTILANG_PATTERNS:
        if name == category:
            return {
                "declared_severity": severity.value,
                "declared_confidence": confidence,
                "description": desc,
                "source_label": f"built-in multi-language rule '{name}'",
            }
    row = ASSIGN_RULES.get(category)
    if row:
        severity, confidence, desc, source = row
        return {
            "declared_severity": severity.value,
            "declared_confidence": confidence,
            "description": desc,
            "source_label": source,
        }
    return None


def scan_multilang(text: str, relpath: str) -> List[Finding]:
    """Return only NEW findings for ``text``; caller de-duplicates by line."""
    findings: List[Finding] = []
    lines = text.splitlines()
    flagged_lines: set = set()
    kind = detect_language_kind(relpath)
    if kind == "other" and _looks_like_dotenv_content(text):
        kind = "config"
    test_path = bool(_TEST_PATH_RE.search(relpath.replace("\\", "/")))

    # A) High-confidence token-prefix rules.
    for name, pattern, severity, confidence, desc in MULTILANG_PATTERNS:
        for m in pattern.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            if line_no in flagged_lines:
                continue
            raw_line = lines[line_no - 1] if line_no <= len(lines) else ""
            conf = confidence
            sev = severity
            if FP_PLACEHOLDER_RE.search(raw_line) or test_path:
                conf = "possible"
                sev = _lower(sev)
            findings.append(
                Finding(
                    tool=TOOL_NAME,
                    category=name,
                    severity=sev,
                    message=f"{desc} (pattern: {name})",
                    file=relpath,
                    line=line_no,
                    evidence=redact_secret(m.group(0)),
                    confidence=conf,
                )
            )
            flagged_lines.add(line_no)

    # B) Heuristic assignment rules for config / CI / code files.
    if kind in {"dotenv", "config", "ci", "code"}:
        category = (
            "code_hardcoded_secret" if kind == "code"
            else "config_credential_assignment"
        )
        for m in _ASSIGN_RE.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            if line_no in flagged_lines:
                continue
            raw_line = lines[line_no - 1] if line_no <= len(lines) else ""
            value = m.group("value")
            if FP_PLACEHOLDER_RE.search(value) or FP_PLACEHOLDER_RE.search(raw_line):
                continue
            if not _value_ok(value):
                continue
            findings.append(
                Finding(
                    tool=TOOL_NAME,
                    category=category,
                    severity=Severity.MEDIUM,
                    message=f"credential-shaped assignment in {kind} file",
                    file=relpath,
                    line=line_no,
                    evidence=redact_secret(value),
                    confidence="possible",
                )
            )
            flagged_lines.add(line_no)

    return findings
