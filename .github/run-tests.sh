#!/usr/bin/env bash
# The whole suite in parts at once, each with databases of its own (TEST_PART), and their joint
# coverage. Locally: PARTS=2 bash .github/run-tests.sh
set -uo pipefail

parts="${PARTS:-4}"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT

# The files with more tests go first, each to the part that has the fewest so far.
uv run --no-sync python - "$parts" "$out" <<'PY'
import pathlib
import re
import sys

count, out = int(sys.argv[1]), pathlib.Path(sys.argv[2])
parts = [[0, []] for _ in range(count)]
files = [
    (len(re.findall(r"^(?:async )?def test_", f.read_text("utf-8"), re.M)), f.as_posix())
    for f in pathlib.Path("tests").rglob("test_*.py")
]
for tests, name in sorted(files, reverse=True):
    part = min(parts, key=lambda p: p[0])
    part[0] += tests
    part[1].append(name)
for number, (_, names) in enumerate(parts, 1):
    (out / f"{number}.txt").write_text("\n".join(names), "utf-8", newline="\n")
PY

running=()
for ((n = 1; n <= parts; n++)); do
  mapfile -t files < "$out/$n.txt"
  TEST_PART=$n COVERAGE_FILE="$out/.coverage.$n" uv run --no-sync pytest -q -p no:cacheprovider \
    --cov --cov-report= --cov-fail-under=0 "${files[@]}" > "$out/$n.log" 2>&1 &
  running+=($!)
done

code=0
for n in "${!running[@]}"; do
  if wait "${running[$n]}"; then
    echo "part $((n + 1)): $(tail -n 1 "$out/$((n + 1)).log")"
  else
    code=1
    cat "$out/$((n + 1)).log"
  fi
done
((code == 0)) || exit "$code"

uv run --no-sync coverage combine -q "$out"
uv run --no-sync coverage report --format=total --fail-under=90
