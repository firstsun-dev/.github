#!/usr/bin/env bash
# Supply-chain standard self-tests: policy unit/contract tests, repo policy check,
# ShellCheck on composite action/scripts, and actionlint on supply-chain workflows.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

echo "== Supply-chain unit & contract tests =="
env PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts/supply-chain -p 'test_*.py' -v

echo "== Repository policy check =="
python3 actions/supply-chain-policy/check_policy.py \
  --root . \
  --allow-non-major github/gh-actions-lock \
  --allow-non-major zizmorcore/zizmor-action

echo "== Shellcheck scripts & composite action =="
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -x -S warning scripts/supply-chain/*.sh
  python3 - <<'PY'
import re, subprocess, sys, tempfile, yaml
doc = yaml.safe_load(open("actions/supply-chain-policy/action.yml", encoding="utf-8"))
rc = 0
for st in doc["runs"]["steps"]:
    if "run" not in st:
        continue
    body = re.sub(r"\$\{\{.*?\}\}", "EXPR", st["run"])
    with tempfile.NamedTemporaryFile("w", suffix=".sh") as f:
        f.write("#!/usr/bin/env bash\n" + body + "\n")
        f.flush()
        p = subprocess.run(["shellcheck", "-s", "bash", "-S", "warning", f.name], capture_output=True, text=True)
    if p.returncode:
        rc = 1
        print(f"supply-chain-policy ({st.get('name', '?')}):\n{p.stdout}")
sys.exit(rc)
PY
else
  echo "FAIL missing tool 'shellcheck'" >&2
  exit 1
fi

echo "== Actionlint supply-chain workflows =="
if command -v actionlint >/dev/null 2>&1; then
  actionlint -color \
    .github/workflows/_workflow-supply-chain.yml \
    .github/workflows/workflow-supply-chain-ci.yml
else
  echo "FAIL missing tool 'actionlint'" >&2
  exit 1
fi

echo "PASSED (supply-chain)"
