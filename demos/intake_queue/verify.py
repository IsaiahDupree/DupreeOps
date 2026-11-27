#!/usr/bin/env python3
"""Exercise the actual CLI against a disposable real SQLite database."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(__file__).with_name("intake.py")
with tempfile.TemporaryDirectory(prefix="dupree-intake-demo-") as folder:
    root = Path(folder)
    db = root / "queue.sqlite"

    def run(*args, expected=0):
        result = subprocess.run([sys.executable, str(script), "--db", str(db), *args],
                                capture_output=True, text=True, check=False)
        assert result.returncode == expected, (args, result.returncode, result.stderr)
        return json.loads(result.stdout)

    for number in range(5):
        document = {"source_id": f"case-{number}", "name": f"Test {number}",
                    "contact": f"test{number}@example.invalid", "request": "Synthetic inquiry"}
        path = root / f"case-{number}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        assert run("ingest", "--file", str(path))["status"] == "captured"
    assert run("ingest", "--file", str(root / "case-0.json"))["status"] == "duplicate"
    conflict = root / "conflict.json"
    conflict.write_text(json.dumps({"source_id": "case-0", "name": "Changed", "contact": "test0@example.invalid", "request": "Synthetic inquiry"}), encoding="utf-8")
    assert run("ingest", "--file", str(conflict), expected=1)["reason"] == "source_id_conflict"
    invalid = root / "invalid.json"
    invalid.write_text('{"source_id":"bad"}', encoding="utf-8")
    assert run("ingest", "--file", str(invalid), expected=1)["reason"] == "required_fields_missing"
    assert run("assign", "--id", "case-0", "--owner", "Demo owner", "--next-action", "Review request")["status"] == "updated"
    rows = run("queue")
    assert len(rows) == 5 and rows[0]["owner"] == "Demo owner" and rows[0]["next_action"] == "Review request"
    assert rows[0]["name"] == "Test 0" and rows[0]["contact"] == "test0@example.invalid"
    assert {x["reason"] for x in run("failures")} == {"source_id_conflict", "required_fields_missing"}
    print("PASS: five captures, field preservation, duplicate replay, conflict/validation log, assignment and persistence")
