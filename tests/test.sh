#!/bin/sh
set -u
mkdir -p /logs/verifier
printf '0\n' > /logs/verifier/reward.txt
# In the separate verifier container /tests belongs to root. Worker processes
# run as nobody and cannot read sealed fixtures or write the reward.
if [ "$(id -u)" -eq 0 ]; then
    chmod -R go-rwx /tests
    if [ -f /app/engine.py ]; then chmod a+r /app/engine.py; fi
fi
if python3 -m pytest --help 2>/dev/null | grep -q -- '--ctrf'; then
    (cd /tests && python3 -m pytest -q -x --ctrf /logs/verifier/ctrf.json test_engine.py)
    result=$?
else
    (cd /tests && python3 -m pytest -q -x --junitxml=/logs/verifier/junit.xml test_engine.py)
    result=$?
    python3 /tests/junit_to_ctrf.py || true
fi
python3 /tests/ensure_report.py || true
if [ "$result" -eq 0 ] && python3 -c 'import json;v=json.load(open("/logs/verifier/ctrf.json"))["results"]["summary"];assert v["failed"]==0 and v["passed"]>=1'; then
    printf '1\n' > /logs/verifier/reward.txt
fi
exit 0
