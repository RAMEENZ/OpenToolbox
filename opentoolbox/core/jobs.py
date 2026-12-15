"""Tâches en arrière-plan (Job) : progression, annulation, lancement de programmes."""
from __future__ import annotations

import subprocess
import tempfile
from contextlib import contextmanager
import traceback
from pathlib import Path
from typing import Any, Callable, Iterator

from PySide6.QtCore import QThread, Signal

from .base import _CURRENT, Cancelled, ToolError, _popen_kwargs, ffmpeg_safe
from ..i18n import tr

# --------------------------------------------------------------------------- tâches


class Job(QThread):
    """Exécute fn(job) dans un thread ; fn peut appeler job.log / job.fraction / job.check."""

    logged = Signal(str)
    progressed = Signal(int)  # 0..1000
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[["Job"], Any], parent=None):
        super().__init__(parent)
        self.fn = fn
        self.cancelled = False
        self._proc: subprocess.Popen | None = None
        self._base = 0.0
        self._span = 1.0
        # traces des exceptions inattendues d'un lot (ni ToolError, ni fichier abîmé) : un bug, pas un refus ;
        # les tests échouent dessus au lieu de les compter comme des refus
        self.unexpected: list[str] = []

    # API utilisable par les outils
    def log(self, msg: str) -> None:
        self.logged.emit(str(msg))

    def segment(self, index: int, total: int) -> None:
        """Déclare qu'on travaille sur l'élément index/total (pour la barre globale)."""
        self._base = index / max(total, 1)
        self._span = 1 / max(total, 1)
        self.fraction(0)

    def fraction(self, f: float) -> None:
        f = min(max(f, 0.0), 1.0)
        self.progressed.emit(int((self._base + f * self._span) * 1000))

    def check(self) -> None:
        if self.cancelled:
            raise Cancelled()

    def cancel(self) -> None:
        self.cancelled = True
        proc = self._proc  # lu une seule fois : le fil de travail peut le remettre à None
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass

    @contextmanager
    def track(self, proc: subprocess.Popen) -> Iterator[subprocess.Popen]:
        """Processus lancé par l'outil lui-même (lecture en flux…) : cancel() l'arrête aussi."""
        self._proc = proc
        if self.cancelled:  # annulé pendant le lancement
            proc.kill()
        try:
            yield proc
        finally:
            self._proc = None

    def exec_cmd(self, args: list[str], on_line: Callable[[str], None] | None = None,
                 cwd: str | None = None, env: dict | None = None, stdin_text: str | None = None) -> str:
        """Lance une commande ; on_line reçoit la sortie standard ligne par ligne. stdin_text : envoyé sur l'entrée
        standard (un mot de passe, par exemple, qui n'apparaît alors pas dans la liste des processus)."""
        self.check()
        args = ffmpeg_safe(args)
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
            self._proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=err,
                stdin=subprocess.DEVNULL if stdin_text is None else subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", cwd=cwd, **_popen_kwargs(env),
            )
            if self.cancelled:  # annulé pendant le lancement : cancel() n'a pas encore pu voir self._proc
                self._proc.kill()
            if stdin_text is not None:
                assert self._proc.stdin
                try:
                    self._proc.stdin.write(stdin_text)
                    self._proc.stdin.close()
                except OSError:
                    pass
            out_lines = []
            assert self._proc.stdout
            try:
                for line in self._proc.stdout:
                    out_lines.append(line)
                    if on_line:
                        on_line(line.rstrip("\n"))
                    if self.cancelled:
                        self._proc.kill()
            except BaseException:  # erreur ou annulation pendant la lecture : le programme ne reste pas lancé
                self._proc.kill()
                self._proc.wait()
                self._proc = None
                raise
            code = self._proc.wait()
            self._proc = None
            self.check()
            if code != 0:
                err.seek(0)
                msg = err.read().strip().splitlines()
                tail = "\n".join(msg[-12:])
                raise ToolError(tr("{stem} a échoué (code {code}) :\n{tail}", stem=Path(args[0]).stem, code=code, tail=tail))
            return "".join(out_lines)

    def run(self) -> None:  # QThread
        _CURRENT.job = self
        try:
            res = self.fn(self)
            self.progressed.emit(1000)
            self.succeeded.emit(res)
        except Cancelled:
            self.failed.emit(tr("Opération annulée."))
        except ToolError as e:
            self.failed.emit(str(e))
        except Exception:  # noqa: BLE001
            self.failed.emit(traceback.format_exc())
