"""Installation Linux depuis l'archive, puis les sources, avec un HOME temporaire."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if not sys.platform.startswith("linux"):
        print("Installation du lanceur réservée à Linux.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / "profil & tests"
        src = Path(tmp) / "sources $test"
        bundle = Path(tmp) / "OpenToolbox"
        binary = home / ".local/bin/opentoolbox"
        desktop = home / ".local/share/applications/opentoolbox.desktop"

        def run(*cmd):
            return subprocess.run(cmd, check=True, env={**os.environ, "HOME": str(home)},
                                  stdout=subprocess.PIPE, text=True, cwd=tmp).stdout

        (bundle / "_internal/assets").mkdir(parents=True)
        icon = ROOT / "opentoolbox/assets/icon.png"
        shutil.copy(icon, bundle / "_internal/assets")
        installer = shutil.copy(ROOT / "packaging/install.sh", bundle)
        program = bundle / "OpenToolbox"
        program.write_text("#!/bin/sh\necho archive\n")
        program.chmod(0o755)
        run(installer)
        target = binary.resolve()
        assert binary.is_symlink() and run(binary).strip() == "archive"
        expected = f'Exec="{binary}" %F'
        assert expected in desktop.read_text(encoding="utf-8").splitlines()

        (src / "packaging").mkdir(parents=True)
        (src / "opentoolbox/assets").mkdir(parents=True)
        shutil.copy(icon, src / "opentoolbox/assets")
        shutil.copy(ROOT / "packaging/opentoolbox.desktop", src / "packaging")
        script = shutil.copy(ROOT / "install_linux.sh", src)
        python = src / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
        python.chmod(0o755)
        run(script)
        assert not binary.is_symlink() and target.read_bytes() == program.read_bytes()
        assert run(binary, "deux mots").splitlines() == ["-m", "opentoolbox", "deux mots"]
        assert expected in desktop.read_text(encoding="utf-8").splitlines()
        run(script, "--remove")
        assert not os.path.lexists(binary) and not desktop.exists() and not target.exists()
        assert python.exists() and program.exists()
    print("Installation Linux : OK")


if __name__ == "__main__":
    main()
