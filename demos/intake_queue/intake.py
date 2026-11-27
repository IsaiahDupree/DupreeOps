#!/usr/bin/env python3
"""Local inquiry queue demonstration. No network, scheduler, or outbound messaging."""
import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


def open_db(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS inquiries (
          source_id TEXT PRIMARY KEY, payload_hash TEXT NOT NULL,
          name TEXT NOT NULL, contact TEXT NOT NULL, request TEXT NOT NULL,
          owner TEXT, next_action TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS failures (
          id INTEGER PRIMARY KEY, source_id TEXT, reason TEXT NOT NULL, occurred_at TEXT NOT NULL
        );
    """)
    return db


def fail(db, source_id, reason):
    with db:
        db.execute("INSERT INTO failures(source_id, reason, occurred_at) VALUES (?, ?, ?)",
                   (source_id, reason, now()))
    return {"status": "rejected", "reason": reason}


def ingest(db, document):
    if not isinstance(document, dict):
        return fail(db, None, "object_required")
    source_id = document.get("source_id")
    fields = ("source_id", "name", "contact", "request")
    if any(not isinstance(document.get(k), str) or not document[k].strip() for k in fields):
        return fail(db, source_id if isinstance(source_id, str) else None, "required_fields_missing")
    if set(document) != set(fields):
        return fail(db, source_id, "unexpected_fields")
    clean = {k: document[k].strip() for k in fields}
    digest = hashlib.sha256(json.dumps(clean, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    with db:
        existing = db.execute("SELECT payload_hash FROM inquiries WHERE source_id = ?", (clean["source_id"],)).fetchone()
        if existing:
            if existing[0] == digest:
                return {"status": "duplicate", "source_id": clean["source_id"]}
            db.execute("INSERT INTO failures(source_id, reason, occurred_at) VALUES (?, ?, ?)",
                       (clean["source_id"], "source_id_conflict", now()))
            return {"status": "rejected", "reason": "source_id_conflict"}
        timestamp = now()
        db.execute("INSERT INTO inquiries VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?)",
                   (clean["source_id"], digest, clean["name"], clean["contact"], clean["request"], timestamp, timestamp))
    return {"status": "captured", "source_id": clean["source_id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="SQLite file; use only synthetic data")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("ingest")
    command.add_argument("--file", required=True, help="JSON file with source_id, name, contact and request")
    command = commands.add_parser("assign")
    command.add_argument("--id", required=True)
    command.add_argument("--owner", required=True)
    command.add_argument("--next-action", required=True)
    commands.add_parser("queue")
    commands.add_parser("failures")
    args = parser.parse_args()
    db = open_db(args.db)
    db.row_factory = sqlite3.Row
    try:
        if args.command == "ingest":
            try:
                document = json.loads(Path(args.file).read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                result = fail(db, None, "input_unreadable_or_invalid_json")
            else:
                result = ingest(db, document)
        elif args.command == "assign":
            if not args.owner.strip() or not args.next_action.strip():
                result = fail(db, args.id, "owner_and_next_action_required")
            else:
                with db:
                    cursor = db.execute("UPDATE inquiries SET owner=?, next_action=?, updated_at=? WHERE source_id=?",
                                        (args.owner.strip(), args.next_action.strip(), now(), args.id))
                result = {"status": "updated" if cursor.rowcount else "not_found", "source_id": args.id}
        elif args.command == "queue":
            result = [dict(row) for row in db.execute("SELECT source_id, name, contact, request, owner, next_action, created_at, updated_at FROM inquiries ORDER BY created_at, source_id")]
        else:
            result = [dict(row) for row in db.execute("SELECT source_id, reason, occurred_at FROM failures ORDER BY id")]
        print(json.dumps(result, ensure_ascii=False))
        return 1 if isinstance(result, dict) and result.get("status") in ("rejected", "not_found") else 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
