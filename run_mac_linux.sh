#!/bin/sh
set -eu
cd "$(dirname "$0")"
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -c 'import sys,sqlite3;assert sys.version_info>=(3,11) and sqlite3.sqlite_version_info>=(3,35)'
.venv/bin/python -c 'import fastapi,uvicorn,multipart,jdatetime,psycopg,playwright.sync_api,PIL,cryptography.fernet' 2>/dev/null || .venv/bin/python -m pip install -r requirements.txt
exec .venv/bin/python launch.py
