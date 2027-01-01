#!/bin/bash
# Static checks for this repo, the same locally and in CI (.github/workflows/check.yml):
#   tools/check.sh
# - every shell script parses (bash -n / sh -n, picked by its shebang)
# - every Python script compiles
# - every tracked JSON file parses
# - shellcheck at severity "error", if installed (apt install shellcheck)
# - the i3 keys, pressed for real (tools/test-i3.py), and flow's card (tools/test-flow.py),
#   if i3 and Xtigervnc are installed
# - gitleaks over the whole history, if installed (install.sh --deps)
set -uo pipefail
cd "$(dirname "$(realpath "$0")")/.."
fail=0
bad() { echo "FAIL: $*"; fail=1; }

sh_files=() py_files=()
while IFS= read -r -d '' f; do
  [ -f "$f" ] && [ ! -L "$f" ] || continue
  first=$(head -n1 "$f" 2>/dev/null)
  case "$f:$first" in
    *.py:*|*:'#!'*python*) py_files+=("$f") ;;
    *.sh:*|*:'#!'*bash*|*:'#!'*/sh|*:'#!'*/sh\ *) sh_files+=("$f") ;;
  esac
done < <(git ls-files -z -- . ':!:nvim' ':!:docs')

for f in "${sh_files[@]}"; do
  # a POSIX sh shebang gets sh -n; bash and no shebang (direnv libs) get bash -n
  case $(head -n1 "$f") in '#!'*bash*|'#!'*python*) bash -n "$f" ;; '#!'*sh*) sh -n "$f" ;; *) bash -n "$f" ;; esac || bad "syntax: $f"
done
echo "shell syntax: ${#sh_files[@]} files"

for f in "${py_files[@]}"; do
  python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f" 2>&1 || bad "python: $f"
done
echo "python: ${#py_files[@]} files"

while IFS= read -r f; do
  python3 -m json.tool "$f" >/dev/null 2>&1 || bad "json: $f"
done < <(git ls-files -- '*.json' ':!:nvim')

if command -v shellcheck >/dev/null; then
  shellcheck -S error "${sh_files[@]}" && echo "shellcheck: no errors" || bad "shellcheck"
else
  echo "shellcheck: not installed, skipped"
fi

if command -v i3 >/dev/null && command -v Xtigervnc >/dev/null; then
  tools/test-i3.py & keys=$!                       # side by side: about 15 s in all
  tools/test-flow.py & card=$!
  wait "$keys" || bad "i3 keys"
  wait "$card" || bad "flow's card"
else
  echo "i3 keys, flow's card: i3 or Xtigervnc not installed, skipped"
fi

if command -v gitleaks >/dev/null; then
  gitleaks git . --redact --no-banner --log-level warn && echo "gitleaks: clean" || bad "gitleaks"
else
  echo "gitleaks: not installed, skipped"
fi

[ "$fail" = 0 ] && echo "all checks passed" || { echo "checks failed"; exit 1; }
