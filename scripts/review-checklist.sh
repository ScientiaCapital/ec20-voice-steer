#!/usr/bin/env bash
# Runs the "Check it yourself" commands in docs/review-brief.md, in order, and stops at the first one that fails.
# Nothing here contacts a camera: the last pair talks to a mock array on this machine only.
set -euo pipefail

cd "$(dirname "$0")/.."

step() { printf '\n== %s\n' "$*"; }

step "uv sync --group dev"
uv sync --group dev

step "uv run pytest -q"
uv run pytest -q

step "bash tests/hook-test.sh"
bash tests/hook-test.sh

step "uv run ruff check . && uv run ruff format --check ."
uv run ruff check .
uv run ruff format --check .

step "uv run ec20-steer --help"
uv run ec20-steer --help

step "uv run ec20-steer --dry-run run --config config.example.yaml"
uv run ec20-steer --dry-run run --config config.example.yaml

step "mock Shure array, then watch against it"
work="$(mktemp -d)"
mock_pid=""
watch_pid=""
cleanup() {
  [ -n "$watch_pid" ] && kill "$watch_pid" 2>/dev/null
  [ -n "$mock_pid" ] && kill "$mock_pid" 2>/dev/null
  rm -rf "$work"
  return 0
}
trap cleanup EXIT

uv run ec20-steer mock --source shure --scenario question >"$work/mock.out" 2>&1 &
mock_pid=$!
sleep 2
EC20_STEER_SOURCE_HOST=127.0.0.1 PYTHONUNBUFFERED=1 \
  uv run ec20-steer watch --config config.mock-shure.yaml >"$work/watch.out" 2>&1 &
watch_pid=$!

# The question scenario goes lectern, seats, lectern. Wait for the second decision, for up to 30 seconds.
for _ in $(seq 30); do
  if grep -q 'preset=3 .*region=seats' "$work/watch.out"; then
    break
  fi
  sleep 1
done

cat "$work/mock.out"
grep -E '^>>> ' "$work/watch.out" || true
if ! grep -q 'preset=1 .*region=lectern' "$work/watch.out" || ! grep -q 'preset=3 .*region=seats' "$work/watch.out"; then
  echo "watch did not print the lectern and seats decisions. Its output:" >&2
  cat "$work/watch.out" >&2
  exit 1
fi

printf '\nReview checklist passed.\n'
