#!/usr/bin/env python3
"""Transfer a CSV to a local HTTP/SQLite destination using explicit source IDs."""
import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

FIELDS = ("source_id", "name", "contact", "request")


def normalized(value):
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise ValueError("fields_invalid")
    if any(not isinstance(value[k], str) or not value[k].strip() for k in FIELDS):
        raise ValueError("required_fields_missing")
    return {k: value[k].strip() for k in FIELDS}


def connect(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS records (source_id TEXT PRIMARY KEY, payload_hash TEXT NOT NULL, payload TEXT NOT NULL)")
    db.commit()
    return db


def store(db, record):
    payload = json.dumps(record, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with db:
        old = db.execute("SELECT payload_hash FROM records WHERE source_id=?", (record["source_id"],)).fetchone()
        if old:
            return (200, "duplicate") if old[0] == digest else (409, "source_id_conflict")
        db.execute("INSERT INTO records VALUES (?, ?, ?)", (record["source_id"], digest, payload))
    return 201, "created"


def serve(database, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, code, body):
            content = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            if self.path != "/records":
                return self.respond(404, {"status": "not_found"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if size < 1 or size > 16384:
                    return self.respond(400, {"status": "invalid_length"})
                record = normalized(json.loads(self.rfile.read(size)))
            except (ValueError, UnicodeError, json.JSONDecodeError):
                return self.respond(400, {"status": "invalid_record"})
            with closing(connect(database)) as db:
                code, result = store(db, record)
            return self.respond(code, {"status": result, "source_id": record["source_id"]})

    with closing(connect(database)):
        pass
    server = HTTPServer(("127.0.0.1", port), Handler)
    print(json.dumps({"status": "listening", "port": server.server_port}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def sync(file_path, destination, report_path):
    parsed = urlparse(destination)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.path != "/records" or not parsed.port or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("destination_must_be_loopback_records_url")
    if Path(file_path).resolve() == Path(report_path).resolve():
        raise ValueError("report_must_not_replace_source")
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = build_opener(ProxyHandler({}), NoRedirect())
    outcomes = []
    with open(file_path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or len(reader.fieldnames) != len(FIELDS) or set(reader.fieldnames) != set(FIELDS):
            raise ValueError("csv_headers_invalid")
        for line, row in enumerate(reader, start=2):
            source_id = row.get("source_id")
            try:
                record = normalized(row)
            except ValueError as exc:
                outcomes.append({"line": line, "source_id": source_id, "status": "rejected", "reason": str(exc)})
                continue
            req = Request(destination, data=json.dumps(record).encode(), headers={"Content-Type": "application/json"}, method="POST")
            try:
                with opener.open(req, timeout=3) as response:
                    if response.status not in (200, 201):
                        raise ValueError("unexpected_status")
                    result = json.loads(response.read(16385))
                    if result.get("source_id") != record["source_id"] or result.get("status") not in ("created", "duplicate"):
                        raise ValueError("response_mismatch")
                    outcomes.append({"line": line, "source_id": source_id, "status": result["status"]})
            except HTTPError as exc:
                # 409 proves a conflict. Other failures do not prove whether a write occurred.
                outcomes.append({"line": line, "source_id": source_id, "status": "conflict" if exc.code == 409 else "outcome_unknown"})
            except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
                outcomes.append({"line": line, "source_id": source_id, "status": "outcome_unknown"})
    report = {"source": str(Path(file_path).name), "records": outcomes}
    target = Path(report_path)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("serve")
    command.add_argument("--db", required=True)
    command.add_argument("--port", type=int, default=0)
    command = commands.add_parser("sync")
    command.add_argument("--file", required=True)
    command.add_argument("--destination", required=True)
    command.add_argument("--report", required=True)
    args = parser.parse_args()
    try:
        if args.command == "serve":
            serve(args.db, args.port)
        else:
            report = sync(args.file, args.destination, args.report)
            counts = {status: sum(x["status"] == status for x in report["records"]) for status in ("created", "duplicate", "rejected", "conflict", "outcome_unknown")}
            print(json.dumps(counts))
            return int(any(counts[x] for x in ("rejected", "conflict", "outcome_unknown")))
    except (ValueError, OSError, csv.Error) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
