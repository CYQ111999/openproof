#!/usr/bin/env bash
# OpenProof demo: install (optional) -> scan -> read the report -> trigger the gate.
#
# Usage:
#   ./demo.sh                        # uses `openproof` already on PATH
#   ./demo.sh /path/to/openproof.whl # installs that wheel first
#
# Nothing outside a fresh temp directory is touched. The directory is printed at
# the end so you can inspect the reports; delete it yourself.

set -u

PY="${PYTHON:-python}"
WHEEL="${1:-}"

if [ -n "$WHEEL" ]; then
    echo "== installing $WHEEL"
    "$PY" -m pip install --quiet "$WHEEL" || { echo "install failed"; exit 1; }
fi

if ! command -v openproof >/dev/null 2>&1; then
    echo "openproof is not on PATH."
    echo "Try: $PY -m openproof.cli --version"
    echo "Or:  $PY -m pip install <wheel>"
    exit 1
fi

DEMO="$(mktemp -d 2>/dev/null || mktemp -d -t openproof-demo)"
mkdir -p "$DEMO/project"
cd "$DEMO/project" || exit 1

cat > app.py <<'PY'
def greet(name):
    return f"hello {name}"
PY

echo
echo "== 1. a small project with no findings (low coverage, so UNKNOWN)"
openproof scan . --output reports
echo "exit=$?"

echo
echo "== 2. plant a fake AWS key and scan again"
# Assembled so this script contains no credential-shaped literal.
printf '\nAWS_ACCESS_KEY_ID = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" >> app.py
openproof scan . --output reports
echo "exit=$?"

echo
echo "== 3. the report still exists even though the gate failed"
ls -1 reports
"$PY" - <<'PY'
import json
with open("reports/openproof-report.json", encoding="utf-8") as fh:
    d = json.load(fh)
print("overall:", d["risk"]["overall"])
for f in d["checks"]["secrets"]["findings"]:
    print(f'{f["severity"]} {f["file"]}:{f["line"]} {f["message"]}')
PY

echo
echo "== 4. JSON on stdout is machine-readable (gate goes to stderr)"
openproof scan . --format json --no-report > /dev/null
echo "exit=$?"

echo
echo "== 5. report only, never fail on findings"
openproof scan . --fail-on none --no-report > /dev/null
echo "exit=$?"

echo
echo "demo finished. Reports are in:"
echo "  $DEMO/project/reports"
echo "Delete that directory when you are done."
