"""Outils de texte et générateurs face à des entrées ciblées, pour chaque variante de leurs options.

    python tests/text_fuzz_test.py            (tous)
    python tests/text_fuzz_test.py timestamp  (un seul)

Outils de texte : un corpus d'entrées (dates et nombres extrêmes, JSON/CSV/YAML étranges, regex piégées, binaire…)
avec chaque valeur de chaque option. Générateurs : chaque option au minimum et au maximum, champs texte vides ou
hostiles. Attendu : un résultat ou un refus explicite (ToolError), jamais d'autre exception (code 1), et pas de
calcul interminable (plus de 10 s : signalé).
"""
from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])  # déjà créée si importé avec smoke_test (pytest)

from opentoolbox.core import ToolError  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

CORPUS = [
    "", " ", "\n", "0", "-1", "1", "-0", "1e309", "-1e309", "NaN", "inf", "99999999999999999999999999",
    "-99999999999999", "253402300800", "-62135596800", "18446744073709551616", "0.1", "1,5", "1 000 000",
    "0001-01-01", "9999-12-31T23:59:59Z", "2026-02-30", "31/12/1899", "1970-01-01T00:00:00+14:00", "now",
    "{}", "[]", "null", "true", '"x"', '{"a": {"b": [1, {"c": null}]}}', "[1, [2, [3]]]", '[{"a":1},2,"x",null]',
    '{"a": NaN}', "[" * 5000, "a,b\n1", "a;b;c\n1;2\n;;;\n\"x\"\"y\";2", "﻿nom,âge\nÉmile,41",
    "key: [unclosed", "a: &a [*a]", "- - - -", "!!python/object/apply:os.system ['echo x']",
    "<a><b></a>", "<?xml version='1.0'?><!DOCTYPE x [<!ENTITY e SYSTEM 'file:///etc/passwd'>]><x>&e;</x>",
    "(a+)+$", "(" * 300, "[z-a]", "\\", "%s%n%x", "{0}{1}", "${HOME}", "$(echo x)",
    "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0.", "a.b.c", "....", "x" * 100_000, "é" * 10_000, "🎉" * 500,
    "\x00\x01\x02", "\ud800", "é́́", "‮abc", "Ⅻ", "٣", "²", "½",
    "https://exemple.fr/?utm_source=a&utm_source=b#x", "mailto:a@b", "javascript:alert(1)",
    "FR76 3000 6000 0112 3456 7890 189", "4111 1111 1111 1111", "1 85 05 78 006 084 36",
    "SELECT * FROM t WHERE a = 'x''y' -- c", "* * * * *", "61 25 32 13 8", "@yearly", "0/0 * * * *",
    "192.168.1.1/33", "::1/128", "256.0.0.1", "10.0.0.0/0", "-.-- ---", "MMMMCMXCIX", "IIII", "ZZ",
]
SLOW = 10.0


def variants(t):
    base = {x.key: opt_default(x) for x in getattr(t, "options", [])}
    yield "défaut", base
    for x in getattr(t, "options", []):
        if x.kind == "choice":
            for c in x.choices or []:
                v = c[0] if isinstance(c, tuple) else c
                if v != base[x.key]:
                    yield f"{x.key}={v!r}", {**base, x.key: v}
        elif x.kind == "bool":
            yield f"{x.key}={not base[x.key]}", {**base, x.key: not base[x.key]}
        elif x.kind in ("int", "float"):
            for v in (x.minimum, x.maximum):
                v = int(v) if x.kind == "int" else float(v)
                if v != base[x.key]:
                    yield f"{x.key}={v}", {**base, x.key: v}
        elif x.kind in ("str", "password") and isinstance(t, GeneratorTool):
            for v in ("", " ", "0", "-5", "x" * 2000, "🎉é‮", "[(", "%s{0}"):
                yield f"{x.key}={v[:12]!r}", {**base, x.key: v}


def tested(t) -> bool:
    return isinstance(t, (TransformTool, GeneratorTool))


def check_tool(t, counts: dict, slow: list[str]) -> list[str]:
    """Corpus d'entrées × chaque variante d'options pour un outil (main et tests/test_tools.py) ; renvoie une trace
    par bug distinct (même exception, même ligne)."""
    errors: list[str] = []
    seen: set[str] = set()
    for label, o in variants(t):
        inputs = CORPUS if isinstance(t, TransformTool) else [None]
        for s in inputs:
            t0 = time.monotonic()
            try:
                t.transform(s, o) if s is not None else t.generate(o)
                counts["ok"] += 1
            except ToolError:
                counts["refus"] += 1
            except Exception as e:  # noqa: BLE001
                key = f"{type(e).__name__}:{traceback.extract_tb(e.__traceback__)[-1].lineno}"
                if key not in seen:  # une seule trace par bug (même exception, même ligne)
                    seen.add(key)
                    errors.append(f"{t.id} [{label}] entrée {s[:40] if s else s!r}\n"
                                  f"{traceback.format_exc()[-1200:]}")
                    print(f"✖ {errors[-1]}", flush=True)
            dt = time.monotonic() - t0
            if dt > SLOW:
                slow.append(f"{t.id} [{label}] entrée {(s or '')[:30]!r} : {dt:.0f} s")
                print(f"⏱ {slow[-1]}", flush=True)
    return errors


def main() -> int:
    only = set(sys.argv[1:])
    errors: list[str] = []
    slow: list[str] = []
    counts = {"ok": 0, "refus": 0}
    for t in load_all():
        if (only and t.id not in only) or not tested(t):
            continue
        errors += check_tool(t, counts, slow)
    if slow:
        print("\nLENTS :\n" + "\n".join(slow))
    print(f"\n{counts['ok']} réussis, {counts['refus']} refus, {len(errors)} ERREUR(S) distinctes")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
