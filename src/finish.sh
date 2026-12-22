#!/bin/bash
set -euo pipefail
source setup.sh
until [[ -f scored.json ]] && grep -q '"wall_s"' batch.json; do sleep 3; done
# Only read sealed predictions. Wait for the persistent processes to exit and flush logs.
exec 8>work/dispatch.lock
flock -x 8
sha256sum -c logs/frozen.sha256
python -B src/perf.py
python -B src/review.py diagnose
python -B src/d_report.py
python -B src/review.py verify
sha256sum -c logs/frozen.sha256
echo "report checks passed"
