"""Serveur MCP face à des messages malformés ou hostiles.

    python tests/mcp_test.py

Chaque requête (message avec « id ») doit recevoir exactement une réponse JSON-RPC valide ; une notification
(sans « id ») aucune ; le serveur ne doit jamais s'arrêter ni renvoyer de trace Python à la place d'un message.
Échoue (code 1) sinon.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from opentoolbox import mcp_server as m  # noqa: E402

failures: list[str] = []


class Capture(io.RawIOBase):
    def __init__(self):
        self.data = bytearray()
        self.lock = threading.Lock()

    def writable(self):
        return True

    def write(self, b):
        with self.lock:
            self.data += b
        return len(b)

    def messages(self) -> list[dict]:
        with self.lock:
            return [json.loads(x) for x in self.data.decode("utf-8").splitlines() if x.strip()]


def session(raw_lines: list[str | bytes], compact: bool = False) -> list[dict]:
    """Rejoue des lignes comme serve() (même décodage), attend la fin des appels, renvoie les messages émis."""
    out = Capture()
    srv = m.Server(out, compact=compact)
    for raw in raw_lines:
        line = raw.strip() if isinstance(raw, bytes) else raw.strip().encode("utf-8")
        if not line:
            continue
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):
            srv.fail(None, -32700, "JSON invalide")
            continue
        srv.handle(msg)
    deadline = time.monotonic() + 120
    for th in srv.threads:
        th.join(max(0.0, deadline - time.monotonic()))
    return [x for x in out.messages() if "method" not in x]  # réponses seulement (pas les notifications)


def expect(label: str, lines: list[str], n_replies: int, error: bool | None = None, compact: bool = False):
    try:
        got = session(lines, compact)
    except BaseException as e:  # noqa: BLE001  (le serveur s'arrêterait)
        failures.append(f"{label} : le serveur s'arrête ({type(e).__name__}: {str(e)[:120]})")
        return []
    if len(got) != n_replies:
        failures.append(f"{label} : {len(got)} réponse(s) au lieu de {n_replies} : {json.dumps(got)[:300]}")
    for r in got:
        if r.get("jsonrpc") != "2.0" or ("result" in r) == ("error" in r):
            failures.append(f"{label} : réponse JSON-RPC invalide : {json.dumps(r)[:200]}")
        text = json.dumps(r, ensure_ascii=False)
        if "Traceback" in text:
            failures.append(f"{label} : trace Python renvoyée au client : {text[:300]}")
        if error is not None:
            is_err = "error" in r or bool(r.get("result", {}).get("isError"))
            if is_err != error:
                failures.append(f"{label} : {'erreur' if error else 'succès'} attendu : {text[:300]}")
    return got


def call(rid, name, args, **extra) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                       "params": {"name": name, "arguments": args, **extra}})


# protocole
expect("initialize", ['{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'], 1, False)
expect("JSON invalide", ["{pas du json"], 1, True)
expect("imbrication démesurée (analyse)", ["[" * 100_000], 1, True)
for depth in (2, 900, 1100, 2500):  # au-delà de ~1000 niveaux, la récursion arrêtait le serveur
    expect(f"lot imbriqué ({depth} niveaux)", ["[" * depth + '{"jsonrpc":"2.0","id":1,"method":"ping"}' + "]" * depth], 1)
expect("message non objet", ["42", '"texte"', "null", "true"], 4, True)
expect("lot vide", ["[]"], 0)
expect("méthode inconnue", ['{"jsonrpc":"2.0","id":1,"method":"nimporte/quoi"}'], 1, True)
expect("méthode non texte", ['{"jsonrpc":"2.0","id":1,"method":5}'], 1, True)
expect("méthode null avec id", ['{"jsonrpc":"2.0","id":1,"method":null}'], 0)
expect("id objet", ['{"jsonrpc":"2.0","id":{"a":1},"method":"ping"}'], 1, True)
expect("params liste", ['{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[1,2]}'], 1, True)
expect("params texte", ['{"jsonrpc":"2.0","id":1,"method":"initialize","params":"x"}'], 1)
expect("notification inconnue", ['{"jsonrpc":"2.0","method":"notifications/xyz"}'], 0)
expect("notification tools/call", ['{"jsonrpc":"2.0","method":"tools/call","params":{"name":"case",'
                                   '"arguments":{"input_text":"a"}}}'], 0)
expect("annulation d'une requête inconnue", ['{"jsonrpc":"2.0","method":"notifications/cancelled",'
                                             '"params":{"requestId":[1]}}'], 0)
expect("ligne non UTF-8", [b"\xff\xfe\x00{"], 1, True)

# appels d'outils
expect("outil inconnu", [call(1, "nexiste-pas", {})], 1, True)
expect("nom d'outil non texte", [call(1, ["case"], {})], 1, True)
for invalid_args in ([1], [], False, 0, ""):
    expect(f"arguments invalides {invalid_args!r}", [call(1, "uuid", invalid_args)], 1, True)
expect("arguments texte", [call(1, "case", "x")], 1, True)
expect("_meta texte", [call(1, "case", {"input_text": "a"}, _meta="x")], 1)
expect("texte manquant", [call(1, "case", {})], 1, True)
expect("texte non texte", [call(1, "case", {"input_text": 5})], 1, True)
expect("texte correct", [call(1, "case", {"input_text": "abc"})], 1, False)
with patch.object(m.Server, "execute", side_effect=ValueError("détail confidentiel")), patch("sys.stderr", io.StringIO()):
    reply = expect("erreur interne", [call(1, "case", {"input_text": "abc"})], 1, True)
    if "détail confidentiel" in str(reply):
        failures.append("MCP : contenu de l'exception renvoyé au client")
expect("entier infini", [call(1, "password", {"len": 1e309})], 1, True)
expect("entier NaN", [call(1, "password", {"len": "nan"})], 1, True)
expect("entier liste", [call(1, "password", {"len": [1]})], 1, True)
expect("entier objet", [call(1, "password", {"len": {"a": 1}})], 1, True)
expect("choix inexistant", [call(1, "hash-text", {"input_text": "a", "algo": "nexistepas"})], 1)
for value in ("peut-être", [False], {"valeur": False}, 2, None):
    expect(f"booléen invalide {value!r}", [call(1, "json", {"input_text": "{}", "sort": value})], 1, True)
for value in (True, False, 1, 0, "oui", "false"):
    expect(f"booléen valide {value!r}", [call(1, "json", {"input_text": "{}", "sort": value})], 1, False)
expect("entier fractionnaire", [call(1, "password", {"len": 12.5})], 1, True)
expect("mot de passe non textuel", [call(1, "hash-text", {"input_text": "test", "hmac": [1]})], 1, True)
expect("option inconnue", [call(1, "case", {"input_text": "a", "nimporte": 1})], 1)
expect("fichiers absents", [call(1, "pdf-info", {})], 1, True)
expect("fichiers non liste", [call(1, "pdf-info", {"files": 5})], 1, True)
expect("fichiers liste d'objets", [call(1, "pdf-info", {"files": [{"a": 1}]})], 1, True)
expect("fichier inexistant", [call(1, "pdf-info", {"files": ["Z:/nexiste/pas.pdf"]})], 1, True)
expect("adresse web", [call(1, "pdf-info", {"files": ["https://exemple.fr/a.pdf"]})], 1, True)
expect("partage réseau", [call(1, "pdf-info", {"files": ["\\\\serveur\\partage\\a.pdf"]})], 1, True)
expect("chemin relatif", [call(1, "pdf-info", {"files": ["a.pdf"]})], 1, True)
expect("octet nul dans le chemin", [call(1, "pdf-info", {"files": ["C:/a\x00.pdf"]})], 1, True)
expect("utilisateur inconnu", [call(1, "pdf-info", {"files": ["~otb-inconnu/f.pdf"]})], 1, True)
with tempfile.TemporaryDirectory() as d:
    (Path(d) / "vide.pdf").write_bytes(b"")
    expect("PDF vide", [call(1, "pdf-info", {"files": [str(Path(d) / "vide.pdf")]})], 1, True)
    expect("dossier de sortie relatif", [call(1, "pdf-compress", {"files": [str(Path(d) / "vide.pdf")],
                                                                  "output_dir": "sortie"})], 1, True)
    root = Path(d) / "autorise"
    root.mkdir()
    src = root / "notes.txt"
    src.write_text("test", encoding="utf-8")
    args = {"files": [str(src)]}
    outside = Path(d) / "hors-limites"
    m.set_allowed_roots([str(root)])
    m.set_output_root(outside)
    try:
        expect("destination par défaut interdite", [call(1, "zip", args)], 1, True)
        expect("destination explicite interdite", [call(1, "zip", {**args, "output_dir": str(outside)})], 1, True)
        if outside.exists():
            failures.append("MCP a créé un dossier avant de vérifier les autorisations")
        expect("destination explicite autorisée", [call(1, "zip", {**args, "output_dir": str(root)})], 1, False)
        m.set_output_root(root)
        for invalid in (str(src), [], False):
            expect("destination invalide", [call(1, "zip", {**args, "output_dir": invalid})], 1, True)
        expect("destination datée autorisée", [call(1, "zip", args)], 1, False)
        if len(list(root.rglob("*.zip"))) != 2 or src.read_text(encoding="utf-8") != "test":
            failures.append("MCP : archives absentes ou original modifié")
    finally:
        m.set_output_root(None)
        m.set_allowed_roots([])
expect("deux appels même id", [call(7, "case", {"input_text": "a"}), call(7, "case", {"input_text": "b"})], 2)

# mode compact
expect("compact : find_tools", [call(1, "find_tools", {"query": "pdf"})], 1, False, compact=True)
expect("compact : requête non texte", [call(1, "find_tools", {"query": ["x"]})], 1, compact=True)
expect("compact : schéma inconnu", [call(1, "get_tool_schema", {"name": "x"})], 1, True, compact=True)
expect("compact : run_tool arguments liste", [call(1, "run_tool", {"name": "case", "arguments": [1]})], 1, True,
       compact=True)
expect("compact : tableau vide", [call(1, "run_tool", {"name": "uuid", "arguments": []})], 1, True, compact=True)
expect("compact : run_tool", [call(1, "run_tool", {"name": "case", "arguments": {"input_text": "a"}})], 1, False,
       compact=True)

# aperçu « Voir ce que l'assistant reçoit » : identique à ce que répond le vrai serveur, lancé comme par un
# assistant (processus séparé, mêmes préférences, lues sans être modifiées)
def real_server(compact: bool) -> tuple[dict, dict]:
    import subprocess

    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": m.PROTOCOLS[0]}},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "opentoolbox", "--mcp"] + (["--compact"] if compact else []),
                       input="".join(json.dumps(x) + "\n" for x in lines), capture_output=True, text=True,
                       encoding="utf-8", env=env, timeout=120, cwd=Path(__file__).resolve().parent.parent)
    got = {x["id"]: x["result"] for x in map(json.loads, r.stdout.splitlines()) if "id" in x}
    return got[1], got[2]


app.setOrganizationName(m.APP_NAME)  # préférences de l'application, comme le serveur
app.setApplicationName(m.APP_NAME)
for compact in (False, True):
    label = "aperçu MCP" + (" compact" if compact else "")
    try:
        p = m.preview(compact)
        init, tools = real_server(compact)
        if p["tools/list"] != tools:
            failures.append(f"{label} : liste d'outils différente de celle du serveur")
        if p["initialize"] != init:
            failures.append(f"{label} : réponse « initialize » différente de celle du serveur")
        if p["command"][-1] != ("--compact" if compact else "--mcp"):
            failures.append(f"{label} : commande de lancement inattendue {p['command']}")
    except Exception as e:  # noqa: BLE001
        failures.append(f"{label} : {type(e).__name__}: {e}")

for f in failures:
    print(f"✖ {f}")
print("serveur MCP : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
sys.exit(1 if failures else 0)
