#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
export MAIL_STUDIO_LOCAL=1
exec .venv/bin/python -m streamlit run app.py --server.address=127.0.0.1
