#!/usr/bin/env bash
# Puts the coverage percent into coverage.json of the "badges" branch, where shields.io reads it.
set -euo pipefail

total="$1"
[[ "$total" =~ ^[0-9]+$ ]] || { echo "not a percent: '$total'" >&2; exit 1; }

color=red
if ((total >= 90)); then color=brightgreen; elif ((total >= 75)); then color=yellow; fi

if git ls-remote --exit-code --heads origin badges > /dev/null; then
  git fetch --quiet --depth=1 origin badges
  git switch --quiet --create badges FETCH_HEAD
else
  git switch --quiet --orphan badges
fi

printf '{"schemaVersion":1,"label":"coverage","message":"%s%%","color":"%s"}\n' "$total" "$color" > coverage.json
git add coverage.json
if git diff --cached --quiet; then
  echo "still $total%"
  exit 0
fi
git -c user.name="github-actions[bot]" \
  -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit --quiet -m "coverage: $total%"
git push --quiet origin badges
