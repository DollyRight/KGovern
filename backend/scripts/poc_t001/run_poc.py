from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_FILE = REPO_ROOT / "tests" / "poc_t001" / "test_terminusdb_gates.py"


def main() -> int:
    started_at = datetime.now(timezone.utc).isoformat()
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(TEST_FILE), "-v", "--tb=short"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    summary = {
        "task_id": "T001",
        "candidate": "terminusdb/terminusdb-server:v12.0.9",
        "started_at_utc": started_at,
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
    }
    print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)
    print("POC_SUMMARY_JSON=" + json.dumps(summary, ensure_ascii=False))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
