#!/usr/bin/env bash
# 并行运行全部测试（每个测试类一个进程）；任何一个失败则返回非零。
set -euo pipefail
cd "$(dirname "$0")"
for f in test_*.py; do
  sed -n "s/^class \([A-Za-z0-9_]*Test\)(.*/${f%.py}.\1/p" "$f"
done |
  xargs -P "${JOBS:-4}" -I{} sh -c 'out=$(python3 -m unittest {} 2>&1) && echo "ok   {} $(echo "$out" | grep ^Ran)" || { echo "FAIL {}"; echo "$out"; exit 1; }'
