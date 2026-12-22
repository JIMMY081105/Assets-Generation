#!/bin/bash
set -eu
source setup.sh
if [[ ! -f run_config.json ]]; then python -B -m real2sim.eval.freeze; fi
exec python -B -u -m real2sim.cli.dispatch >> logs/scheduler.log 2>&1
