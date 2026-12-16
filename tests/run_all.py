"""Lance tous les tests (tests/*_test.py), chacun dans son propre processus, et résume.

    python tests/run_all.py              (tous)
    python tests/run_all.py mcp regress  (ceux dont le nom contient l'un des mots)

office_links_test demande un argument (soffice ou version compilée) : lancé à part, à la construction d'une version.
offline_test aussi (--app dist/OpenToolbox --strict) : depuis les sources, un composant absent s'installerait
pendant le test, ce que le réseau coupé interdit.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = {"office_links_test.py", "offline_test.py"}


def main() -> int:
    words = sys.argv[1:]
    tests = [p for p in sorted(HERE.glob("*_test.py"))
             if p.name not in SKIP and (not words or any(w in p.stem for w in words))]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    failed = []
    for p in tests:
        t0 = time.monotonic()
        r = subprocess.run([sys.executable, str(p)], env=env, capture_output=True, text=True, errors="replace")
        last = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or [""])[-1]
        print(f"{'✔' if r.returncode == 0 else '✖'} {p.stem:<18} {time.monotonic() - t0:5.0f} s  {last}")
        if r.returncode != 0:
            failed.append(p.stem)
            print(r.stdout[-3000:] + r.stderr[-3000:])
    print(f"\n{len(tests) - len(failed)}/{len(tests)} réussis" + (f" ; en échec : {', '.join(failed)}" if failed else ""))
    return 1 if failed or not tests else 0


if __name__ == "__main__":
    sys.exit(main())
