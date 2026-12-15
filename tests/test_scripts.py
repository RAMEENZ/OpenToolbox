"""pytest : les autres scripts de test, chacun dans son propre processus (ils créent leur application Qt).

    pytest tests                       tout (les trois longs tests le sont outil par outil : test_tools.py)
    pytest tests -k "regress or mcp"
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from run_all import HERE, SKIP

PER_TOOL = {"options_test.py", "edge_test.py", "text_fuzz_test.py"}  # dans test_tools.py
SCRIPTS = sorted(p for p in HERE.glob("*_test.py") if p.name not in SKIP | PER_TOOL)


@pytest.mark.parametrize("script", SCRIPTS, ids=[p.stem for p in SCRIPTS])
def test_script(script):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    r = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, (r.stdout[-4000:] + r.stderr[-4000:])
