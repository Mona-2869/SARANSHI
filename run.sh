#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python -c 'import fastapi, uvicorn' || pip install -r requirements.txt
uvicorn main:app --reload
