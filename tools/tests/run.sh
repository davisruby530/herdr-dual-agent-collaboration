#!/usr/bin/env bash
# 并行运行全部测试（每个测试类一个进程）；任何一个失败则返回非零。
set -euo pipefail
cd "$(dirname "$0")"
grep -HoP '^class \K\w+Test(?=\()' test_*.py | sed 's/\.py:/./' |
  xargs -P "${JOBS:-4}" -I{} sh -c 'out=$(python3 -m unittest {} 2>&1) && echo "ok   {} $(echo "$out" | grep ^Ran)" || { echo "FAIL {}"; echo "$out"; exit 1; }'
