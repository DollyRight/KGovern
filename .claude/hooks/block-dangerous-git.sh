#!/usr/bin/env bash
set -u

HOOK_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
MJS_HOOK="$HOOK_DIR/block-dangerous-git.mjs"
PY_HOOK="$HOOK_DIR/block-dangerous-git.py"

if command -v node >/dev/null 2>&1 && [ -f "$MJS_HOOK" ]; then
  exec node "$MJS_HOOK"
fi

if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1 && [ -f "$PY_HOOK" ]; then
  exec python "$PY_HOOK"
fi

if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1 && [ -f "$PY_HOOK" ]; then
  exec python3 "$PY_HOOK"
fi

echo "BLOCKED: no supported runtime (node/python/python3) available to verify hook input (fail-closed)." >&2
exit 2
