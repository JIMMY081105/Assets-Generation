"""Compatibility boundary for byte-locked upstream gate modules.

Legacy intra-gate imports need this directory on sys.path. Runtime adapters only
relocate the simulation workspace; they do not change any gate or source byte.
"""
import importlib
import os
from pathlib import Path
import sys

DIRECTORY = Path(__file__).resolve().parent
if str(DIRECTORY) not in sys.path:
    sys.path.insert(0, str(DIRECTORY))


def load_gate(name, workspace=None):
    if name not in {"collision", "support_adjust", "b_orientation", "sim", "kit", "score"}:
        raise ValueError("Unknown frozen gate")
    module = importlib.import_module("real2sim.frozen_gates." + name)
    if workspace is not None and name in {"sim", "kit"}:
        module.BASE = Path(workspace).resolve()
        if name == "kit":
            module.WORK = module.BASE / "work" / "physx_cpu" / str(os.getpid())
    return module
