#!/usr/bin/env python3
"""Run the actual transfer client and destination with temporary synthetic data."""
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(__file__).with_name("sync.py")
with tempfile.TemporaryDirectory(prefix="dupree-sync-demo-") as folder:
    root = Path(folder)
    database, source, report = root / "target.sqlite", root / "source.csv", root / "report.json"
    server = subprocess.Popen([sys.executable, str(script), "serve", "--db", str(database), "--port", "0"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        ready = json.loads(server.stdout.readline())
        destination = f"http://127.0.0.1:{ready['port']}/records"
        fields = ("source_id", "name", "contact", "request")
        rows = [{"source_id": f"case-{i}", "name": f"Test {i}", "contact": f"test{i}@example.invalid", "request": "Synthetic"} for i in range(5)]

        def write_rows(values):
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(values)

        def transfer(expected):
            result = subprocess.run([sys.executable, str(script), "sync", "--file", str(source), "--destination", destination, "--report", str(report)], capture_output=True, text=True, timeout=10)
            assert result.returncode == expected, result.stderr
            return json.loads(result.stdout)

        write_rows(rows)
        assert transfer(0)["created"] == 5
        assert transfer(0)["duplicate"] == 5
        with sqlite3.connect(database) as db:
            assert db.execute("SELECT count(*) FROM records").fetchone()[0] == 5
            assert json.loads(db.execute("SELECT payload FROM records WHERE source_id='case-0'").fetchone()[0])["contact"] == "test0@example.invalid"
        altered = dict(rows[0], name="Changed")
        invalid = dict(rows[1], source_id="bad", contact="")
        write_rows([altered, invalid])
        result = transfer(1)
        assert result["conflict"] == 1 and result["rejected"] == 1
        assert [x["status"] for x in json.loads(report.read_text())["records"]] == ["conflict", "rejected"]
        server.terminate()
        server.wait(timeout=5)
        write_rows([rows[0]])
        assert transfer(1)["outcome_unknown"] == 1
        # Restart with the same real destination database; a controlled replay is idempotent.
        server = subprocess.Popen([sys.executable, str(script), "serve", "--db", str(database), "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        ready = json.loads(server.stdout.readline())
        destination = f"http://127.0.0.1:{ready['port']}/records"
        assert transfer(0)["duplicate"] == 1
        print("PASS: CSV to HTTP/SQLite, five records, replay, conflicts, invalid rows, offline outcome and recovery")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)
