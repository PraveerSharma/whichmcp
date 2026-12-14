#!/usr/bin/env bash
# Demo run for the video. Needs SUBQ_API_KEY in .env (without it, everything runs as a labelled mock).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
TASK=${1:-"Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only."}

echo "== 1. Registry (crawled once: python -m whichmcp build)"
$PY -m whichmcp stats

echo "== 2. Full context: top candidates with full READMEs, ONE Savant request"
$PY -m whichmcp pick "$TASK"

echo "== 3. Baseline: same candidates, one-line descriptions only"
$PY -m whichmcp pick "$TASK" --baseline

echo "== Compare the two report.md files in runs/: checks passed and README-only facts."
