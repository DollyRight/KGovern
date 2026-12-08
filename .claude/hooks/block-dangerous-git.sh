#!/usr/bin/env bash
set -u

HOOK_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
MJS_HOOK="$HOOK_DIR/block-dangerous-git.mjs"
PY_HOOK="$HOOK_DIR/block-dangerous-git.py"

to_native_path() {
  local p="$1"
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$p"
  else
    printf '%s' "$p"
  fi
}

if command -v node >/dev/null 2>&1 && [ -f "$MJS_HOOK" ]; then
  exec node "$(to_native_path "$MJS_HOOK")"
fi

if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1 && [ -f "$PY_HOOK" ]; then
  exec python "$(to_native_path "$PY_HOOK")"
fi

if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1 && [ -f "$PY_HOOK" ]; then
  exec python3 "$(to_native_path "$PY_HOOK")"
fi

echo "BLOCKED: no supported runtime (node/python/python3) available to verify hook input (fail-closed)." >&2
exit 2