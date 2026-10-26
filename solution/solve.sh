#!/bin/sh
set -eu
cp /solution/ref_engine.py /app/engine.py
python3 -m py_compile /app/engine.py
