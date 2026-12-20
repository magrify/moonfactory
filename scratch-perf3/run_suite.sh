#!/bin/bash
cd ~/workspace/moonfactory-deploy-wave-20261218
PY=~/workspace/mf-venv/bin/python
pass=0; fail=0; failed=""
for f in scratch/check_*.py; do
  if timeout 300 $PY "$f" > /tmp/suite_out.txt 2>&1; then
    pass=$((pass+1))
  else
    fail=$((fail+1)); failed="$failed $f"
    echo "FAILED: $f"; tail -5 /tmp/suite_out.txt
  fi
done
echo "SUITE: pass=$pass fail=$fail"
echo "failed:$failed"
