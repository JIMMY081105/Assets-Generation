#!/bin/bash
set -euo pipefail
source setup.sh
until [[ -f scored.json ]] && grep -q '"wall_s"' batch.json; do sleep 3; done
# Only read sealed predictions. Wait for the persistent processes to exit and flush logs.
exec 8>work/dispatch.lock
flock -x 8
sha256sum -c logs/frozen.sha256
python -B -m real2sim.eval.perf
python -B -m real2sim.eval.review diagnose
python -B -m real2sim.eval.report
python -B -m real2sim.eval.review verify
sha256sum -c logs/frozen.sha256
echo "report checks passed"
