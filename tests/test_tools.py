"""pytest : un cas par outil pour les trois longs tests (options, fichiers hostiles, fuzz de texte).

    pytest tests/test_tools.py -k "pdf-compress"          un outil, dans les trois tests
    pytest tests/test_tools.py -k options -n auto         toutes les options, en parallèle (pytest-xdist)

Mêmes vérifications que python tests/options_test.py, edge_test.py et text_fuzz_test.py (fonction check_tool commune).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_test  # noqa: E402  (importe smoke_test : application Qt hors écran)
import options_test  # noqa: E402
import text_fuzz_test  # noqa: E402
from opentoolbox.core import BatchTool  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import TransformTool  # noqa: E402

TOOLS = load_all()


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    base = tmp_path_factory.mktemp("outils")
    (base / "entrees").mkdir()
    return base, edge_test.st.make_fixtures(base / "entrees")


def ids(tool) -> str:
    return tool.id


@pytest.mark.parametrize("tool", [t for t in TOOLS if options_test.tested(t)], ids=ids)
def test_options(tool, fixtures):
    base, files = fixtures
    errors = options_test.check_tool(tool, files, base, {"ok": 0, "refus": 0, "ignoré": 0}, [])
    assert not errors, "\n\n".join(errors)


@pytest.mark.parametrize("tool", [t for t in TOOLS if isinstance(t, (BatchTool, TransformTool))], ids=ids)
def test_edge(tool, fixtures):
    base, files = fixtures
    errors = edge_test.check_tool(tool, files, base, {"ok": 0, "refus": 0, "ignoré": 0}, [])
    assert not errors, "\n\n".join(errors)


@pytest.mark.parametrize("tool", [t for t in TOOLS if text_fuzz_test.tested(t)], ids=ids)
def test_text_fuzz(tool):
    errors = text_fuzz_test.check_tool(tool, {"ok": 0, "refus": 0}, [])
    assert not errors, "\n\n".join(errors)
