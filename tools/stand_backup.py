"""Create or verify a private SQLite snapshot. No automatic deletion."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time

from .copy_database import copy_database


def validate(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        for table in ("django_migrations", "main_table", "main_calculationresult"):
            db.execute(f"SELECT 1 FROM {table} LIMIT 1")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("integrity")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("references")


def create(source, directory):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    final = directory / f"stand-{stamp}-{secrets.token_hex(8)}.sqlite3"
    staging = final.with_suffix(".partial")
    copy_database(source, staging)
    try:
        validate(staging)
        os.replace(staging, final)
    finally:
        staging.unlink(missing_ok=True)
    return final


def check(directory, hours):
    latest = max(directory.glob("stand-*.sqlite3"), default=None)
    if latest is None:
        return "missing"
    if latest.is_symlink() or not latest.is_file():
        return "invalid"
    stamp = datetime.strptime(latest.name.split("-")[1], "%Y%m%dT%H%M%S%fZ")
    age = time.time() - stamp.replace(tzinfo=timezone.utc).timestamp()
    if age < 0 or age > hours * 3600:
        return "age"
    validate(latest)
    return "ok"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("--max-age-hours", type=int, default=24)
    args = parser.parse_args()
    if args.max_age_hours < 1:
        parser.error("Use a positive number of hours")
    directory = Path("/backups")
    try:
        if args.action == "create":
            create(Path("/data/stand.sqlite3"), directory)
        status = check(directory, args.max_age_hours)
    except (OSError, sqlite3.Error, ValueError):
        status = "failed"
    print(f"backup_{args.action} status={status}", file=sys.stdout if status == "ok" else sys.stderr)
    return int(status != "ok")


if __name__ == "__main__":
    sys.exit(main())
