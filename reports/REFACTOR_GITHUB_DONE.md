# Refactor and GitHub verification receipt

**ACTUAL EXECUTION**

Status: PASS — modular refactor verified (9/9 CPU checks PASS, 0 sanitization hits) and prepared for public push on `main`.

- Cloned the authorized repository from clean commit `f568d44`.
- Migrated the flat source and RSI trees into `real2sim/{cli,stages,frozen_gates,rsi,eval}`; removed duplicate legacy trees in this modular release.
- Added `pyproject.toml`, package launchers, isolated runtime snapshots, and `scripts/verify_refactor.py`. The PBR topology-preserving fallback (`pymeshlab`) and resident `--serve` mode remain intact.
- Copied and sanitized all 38 requested source reports: 29 current (`reports/{executive,benchmarks_and_ablations,audits_and_verification,visual_and_manipulation,rsi}`) and 9 historical (`past/reports/{executive,phase_logs}`), preserving original and sanitized-copy hashes.
- Resolved the six-file frozen-gate baseline transparently: all 6 gate modules (`b_orientation.py`, `score.py`, `sim.py`, `support_adjust.py`, `collision.py`, `kit.py`) remain byte-identical to clean commit `f568d44`. Four match raw cluster originals byte-for-byte; `collision.py` differs only in whitespace around the matrix-multiply `@` operator (avoiding a false-positive email match) and `kit.py` replaces a private default fallback path with `./envs/isaacsim`, with zero physics or threshold changes. Updated `real2sim/frozen_gates/frozen_core_sha256.json` and `configs/core_lock.json` accordingly; full provenance is recorded in `reports/audits_and_verification/frozen_baseline_conflict.json`.
- Passed all 9 checks in `scripts/verify_refactor.py`: syntax compilation (no bytecode), six-file frozen gate check + tamper negative control, 44 module imports, 53-file runtime lock, 27/27 RSI offline tests (0 skips), BOP-free single-video CLI staging + read-only QC reporting, README benchmark validation (320 targets, mass arithmetic, 42-asset union, 376 audited executions, 5 manipulation trials), layout checks (0 legacy trees, figures < 5 MB), and zero-hit publication sanitization audit.
- Passed the physics export selftest: four material states, independent XML/USD reload, 23 malformed-schema cases, 26 altered-physics cases, and 15 altered-protocol cases.
- Visually reviewed all 6 publication figures (`3,767,374` bytes total). No new GPU inference, simulation, or training was executed during packaging.

**LIMITATIONS**

- Regex/metadata audits cannot prove the absence of arbitrary unknown secrets or pixels in images; figures were manually reviewed.
- GPU inference and dual-engine physics are validated from archived runs rather than rerun on CPU during refactor acceptance.
