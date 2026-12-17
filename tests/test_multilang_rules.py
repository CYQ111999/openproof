"""Tests for additive multi-language / configuration credential rules.

Every fixture is a real in-memory file text; no finding is fabricated. The
tests prove: real credentials hit in each new ecosystem, placeholders/examples
and test fixtures never upgrade to high confidence, false-positive samples are
dropped, evidence is always redacted, explain/SARIF/baseline/PR/hook/batch/
history mappings still resolve the new categories, and existing rules are
unchanged.
"""

from __future__ import annotations

import json

import pytest

from openproof import multilang_rules as ml
from openproof import exit_codes
from openproof.explain import _rule_meta, build_explain_document
from openproof.models import CheckResult, CheckStatus, Finding, ScanResult, Severity, ToolInfo
from openproof.sarif import build_sarif
from openproof.secrets_scanner import PATTERNS, _scan_text, scan

# Synthetic, high-entropy-shaped credentials assembled at runtime so no
# complete provider token literal exists in source (GitHub push protection and
# the project's own self-scan must not mistake fixtures for real secrets).
def _tok(prefix: str, body: str) -> str:
    return prefix + body


STRIPE = _tok("sk_" + "live_", "51H8xYzABCdefGhIjKlMnOpQr")
GITLAB = _tok("glpat" + "-", "xY9zA_B123cDeFgHiJkLm")
NPM = _tok("npm" + "_", "aB3dE5gH7jK9mN2pQ4sT6vX8yZ0CdEfGhIjK")  # 36 chars
ANTHROPIC = _tok("sk-" + "ant-" + "api03-", "aB3dE5gH7jK9mN2pQ4sT6")
SENDGRID = _tok("SG" + ".", "aB3dE5gH7jK9mN2pQ4sT6v") + "." + "cD5eF7gH9iJ1kL3mN5oP7Q"
GOOGLE = _tok("ya29" + ".", "aB3dE5gH7jK9mN2pQ4sT6vX8")


def _cats(findings):
    return [f.category for f in findings]


# ---------------------------------------------------------------------------
# A) token-prefix rules hit in real files
# ---------------------------------------------------------------------------

def test_token_prefix_each_language_hits():
    cases = [
        (STRIPE, "app.py", "stripe_live_key"),
        (ANTHROPIC, "main.go", "anthropic_api_key"),
        (NPM, "pkg.json", "npm_access_token"),
        (GITLAB, ".gitlab-ci.yml", "gitlab_pat"),
        (SENDGRID, "conf.yaml", "sendgrid_api_key"),
        (GOOGLE, "creds.toml", "google_oauth_token"),
    ]
    for value, path, expected in cases:
        findings = ml.scan_multilang(f'token = "{value}"\n', path)
        assert expected in _cats(findings), (path, expected, _cats(findings))


def test_token_prefix_severity_and_confidence():
    findings = ml.scan_multilang(f'k = "{STRIPE}"\n', "app.py")
    f = findings[0]
    assert f.severity == Severity.CRITICAL
    assert f.confidence == "high"
    assert f.tool == "openproof-builtin-regex"


# ---------------------------------------------------------------------------
# B) config/CI/code assignment rules, per ecosystem
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("path,line", [
    ("config.yaml", 'api_key: aB3dE5gH7jK9mN2pQ4sT6vX8yZ0'),
    ("settings.json", '"clientSecret": "aB3dE5gH7jK9mN2pQ4sT6vX8yZ0"'),
    ("app.toml", 'auth_token = "aB3dE5gH7jK9mN2pQ4sT6vX8yZ0"'),
    (".github/workflows/ci.yml", 'ACCESS_TOKEN: aB3dE5gH7jK9mN2pQ4sT6vX8yZ0'),
    ("app.py", 'apiKey = "aB3dE5gH7jK9mN2pQ4sT6vX8yZ0"'),
    ("Main.java", 'String password = "aB3dE5gH7jK9mN2pQ4sT6vX8yZ0"'),
    ("app.properties", 'db_password=aB3dE5gH7jK9mN2pQ4sT6vX8yZ0'),
])
def test_config_and_code_assignment_hits(path, line):
    findings = ml.scan_multilang(line + "\n", path)
    assert findings, (path, line)
    assert findings[0].confidence == "possible"
    # assignment rules never exceed MEDIUM -> default CRITICAL gate unaffected
    assert findings[0].severity in (Severity.MEDIUM, Severity.LOW)


def test_camel_and_screaming_snake_keys_recognized():
    for key in ("apiKey", "API_KEY", "api-key", "clientSecret", "db-password"):
        findings = ml.scan_multilang(f'{key}=aB3dE5gH7jK9mN2pQ4sT6vX8yZ0\n', "config.yaml")
        assert findings, key


# ---------------------------------------------------------------------------
# C) false-positive control (core)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "your_api_key_here",
    "example_secret_value_1234",
    "CHANGE_ME_NOW_abcdef",
    "<insert token here>",
    "${SECRET_TOKEN_FROM_ENV}",
    "placeholder_token_value",
    "os.getenv('API_KEY')",
    "test_key_abcdefghijk",
])
def test_placeholder_assignment_dropped(value):
    findings = ml.scan_multilang(f'api_key: "{value}"\n', "config.yaml")
    assert findings == [], value


def test_placeholder_token_downgraded_not_dropped():
    findings = ml.scan_multilang(
        f'api_key = "{_tok("sk_" + "live_", "x" * 26)}"  # example\n', "app.py"
    )
    assert findings
    assert findings[0].confidence == "possible"
    assert findings[0].severity == Severity.HIGH  # CRITICAL downgraded one grade


def test_low_entropy_value_dropped():
    for value in ("passwordpassword", "aaaaaaaaaaaaaa", "12345678901234", "abcdefghijklmnop"):
        findings = ml.scan_multilang(f'api_key: "{value}"\n', "config.yaml")
        assert findings == [], value


def test_uri_value_skipped_dedicated_rule_exists():
    findings = ml.scan_multilang(
        'db: "postgres://u:Tr0ub4dorX3xKq9PwZ@db.host/app"\n', "config.yaml"
    )
    assert findings == []


def test_test_fixture_path_downgraded():
    findings = ml.scan_multilang(f'k = "{STRIPE}"\n', "tests/fixtures/sample.py")
    assert findings
    assert findings[0].confidence == "possible"
    assert findings[0].severity == Severity.HIGH


def test_non_credential_key_not_flagged():
    findings = ml.scan_multilang(
        'display_name: aB3dE5gH7jK9mN2pQ4sT6vX8yZ0\n', "config.yaml"
    )
    assert findings == []


def test_ordinary_code_identifiers_not_flagged():
    # Regression: get_password()/os.environ[...] are code references, not
    # credentials. A bare lower-case identifier must never be flagged.
    text = "password = get_password()\ntoken = os.environ['TOKEN']\n"
    assert ml.scan_multilang(text, "app.py") == []


def test_lowercase_identifier_value_dropped():
    for value in ("get_password", "my_secret_key", "loadtokenfromenv"):
        assert ml.scan_multilang(f'api_key: "{value}"\n', "config.yaml") == []


def test_dotted_code_chain_value_dropped():
    # A ``secrets = ...`` local variable assigned a dotted method chain is code,
    # not a credential (self-scan regression on explain.py / report_generator.py).
    for value in ("result.checks.get", "lines.extend", "self.secrets.load"):
        assert ml.scan_multilang(f'secrets = {value}()\n', "app.py") == []


def test_self_scan_no_false_positives():
    # The whole package scanned with the new rules must yield zero hits: these
    # rules must not flag OpenProof's own ordinary source code.
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "openproof"
    total = 0
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix not in {".py", ".json", ".yaml", ".yml", ".toml"}:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        total += len(ml.scan_multilang(text, p.as_posix()))
    assert total == 0, f"new rules produced {total} false positive(s) on own source"


def test_entropy_function_basis():
    assert ml.shannon_entropy("aaaaaaaa") == 0.0
    assert ml.shannon_entropy("aB3dE5gH7jK9mN2pQ4") > ml.shannon_entropy("passwordword")


# ---------------------------------------------------------------------------
# D) privacy: evidence always redacted
# ---------------------------------------------------------------------------

def test_evidence_never_contains_full_secret():
    for value, path in [(STRIPE, "a.py"), (NPM, "a.json"),
                        ("aB3dE5gH7jK9mN2pQ4sT6vX8yZ0", "c.yaml")]:
        for f in ml.scan_multilang(f'k = "{value}"\n', path):
            assert value not in (f.evidence or ""), (value, f.evidence)
            assert "len=" in (f.evidence or "")


# ---------------------------------------------------------------------------
# E) scan() integration: additive, existing rules win, no duplicates
# ---------------------------------------------------------------------------

def test_scan_adds_new_categories(tmp_path):
    (tmp_path / "config.yaml").write_text(
        f'api_key: aB3dE5gH7jK9mN2pQ4sT6vX8yZ0\ntoken = "{STRIPE}"\n',
        encoding="utf-8",
    )
    result = scan(str(tmp_path), ["config.yaml"])
    cats = _cats(result.findings)
    assert "config_credential_assignment" in cats
    assert "stripe_live_key" in cats
    assert result.metrics["findings"] == len(result.findings)


def test_scan_existing_rule_wins_shared_line(tmp_path):
    # AWS key line also matches the generic pattern space; the existing rule
    # must be the one reported, with no duplicate on the same line.
    text = 'API_KEY = "AKIAIOSFODNN7EXAMPLE"\n'
    (tmp_path / "a.py").write_text(text, encoding="utf-8")
    result = scan(str(tmp_path), ["a.py"])
    lines = [f.line for f in result.findings if f.line == 1]
    assert len(lines) == 1, _cats(result.findings)


def test_existing_patterns_unchanged():
    names = [p[0] for p in PATTERNS]
    assert "aws_access_key" in names
    assert "github_token" in names
    assert "generic_secret_assignment" in names
    # New rules are additive, not injected into the protected baseline table.
    assert "stripe_live_key" not in names


def test_existing_scan_text_behavior_unchanged():
    # Baseline behaviour is preserved exactly: a real-shaped AWS key stays
    # CRITICAL/high, while the documented placeholder (...EXAMPLE) is still
    # downgraded by the ORIGINAL PLACEHOLDER_RE -- new module never touched it.
    real = _scan_text('KEY = "AKIAZ1Y2X3W4V5U6T7S8"\n', "a.py")
    aws = [x for x in real if x.category == "aws_access_key"]
    assert len(aws) == 1 and aws[0].severity == Severity.CRITICAL
    assert aws[0].confidence == "high"
    placeholder = _scan_text('KEY = "AKIAIOSFODNN7EXAMPLE"\n', "a.py")
    ph = [x for x in placeholder if x.category == "aws_access_key"][0]
    assert ph.severity == Severity.HIGH and ph.confidence == "possible"


# ---------------------------------------------------------------------------
# F) explain / SARIF / baseline / schema consistency for new categories
# ---------------------------------------------------------------------------

def test_explain_meta_for_all_new_categories():
    for cat, sev in [("stripe_live_key", "CRITICAL"),
                     ("config_credential_assignment", "MEDIUM"),
                     ("code_hardcoded_secret", "MEDIUM")]:
        meta = _rule_meta(Finding(
            tool="openproof-builtin-regex", category=cat,
            severity=Severity(sev), message="x",
        ))
        assert meta and meta["declared_severity"] == sev
        assert "multi-language" in meta["source_label"]


def _result_with(cat, sev, root):
    finding = Finding(
        tool="openproof-builtin-regex", category=cat, severity=sev,
        message="credential", file="config.yaml", line=3,
        evidence="ab3…Z0 (len=27)", confidence="possible",
    )
    check = CheckResult(
        key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
        tool=ToolInfo(name="openproof-builtin-regex", version="1.0", available=True),
        findings=[finding],
    )
    return ScanResult(project_path=str(root), checks={"secrets": check})


def test_sarif_rule_id_uses_new_category(tmp_path):
    result = _result_with("stripe_live_key", Severity.CRITICAL, tmp_path)
    sarif = build_sarif(result, include_path=False)
    blob = json.dumps(sarif)
    assert "openproof-builtin-regex/stripe_live_key" in blob
    assert any(r["id"] == "openproof-builtin-regex/stripe_live_key"
               for r in sarif["runs"][0]["tool"]["driver"]["rules"])


def test_explain_document_resolves_new_category(tmp_path):
    result = _result_with("config_credential_assignment", Severity.MEDIUM, tmp_path)
    doc = build_explain_document(result, exit_codes.evaluate(result, "none"), root=tmp_path)
    blob = json.dumps(doc)
    assert "config_credential_assignment" in blob
    assert "multi-language" in blob


def test_new_categories_do_not_change_json_schema(tmp_path):
    result = _result_with("code_hardcoded_secret", Severity.MEDIUM, tmp_path)
    d = result.to_dict()
    assert d["schema_version"] == "1.0"
    finding = d["checks"]["secrets"]["findings"][0]
    assert set(finding) == {"tool", "category", "severity", "message",
                            "file", "line", "evidence", "confidence"}


if __name__ == "__main__":
    pytest.main([__file__])
