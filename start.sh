#!/bin/bash
set -eu
source setup.sh
if [[ ! -f run_config.json ]]; then python -B src/freeze.py; fi
exec python -B -u src/dispatch.py >> logs/scheduler.log 2>&1
