"""Serveur MCP (Model Context Protocol) : met les outils d'OpenToolbox à disposition des assistants IA.

Lancement : ``OpenToolbox --mcp`` (ou ``python -m opentoolbox --mcp``). Transport stdio : JSON-RPC 2.0,
un message JSON par ligne. Aucune dépendance : le protocole est implémenté ici.

Exposés automatiquement :
- les outils « lot de fichiers » (BatchTool) : fichiers + options → fichiers produits dans un nouveau dossier ;
- les outils texte (TransformTool) : texte + options → texte ;
- les générateurs (GeneratorTool) : options → texte.
Les pages interactives (enregistreurs, tests matériels, calculateurs à onglets…) ne le sont pas.
Les fichiers d'origine ne sont jamais modifiés, sauf si l'utilisateur l'autorise dans l'application
(Aide › Connecter à une IA) : les options concernées (BatchTool.modifies_inputs) sont alors exposées.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from .core import (
    APP_NAME, APP_VERSION, IS_WINDOWS, BatchTool, Cancelled, Job, Opt, Tool, ToolError, dated_output_dir, run_batch,
    fold, set_output_root,
)

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SERVER_NAME = "opentoolbox"
# appels exécutés en même temps : les suivants attendent (une IA peut lancer des dizaines de FFmpeg / OCR d'un coup)
SLOTS = threading.BoundedSemaphore(max(1, (os.cpu_count() or 2) // 2))

INSTRUCTIONS = (
    "OpenToolbox : boîte à outils locale et hors ligne (PDF, images, vidéo, audio, documents, texte, fichiers). "
    "Les outils de fichiers prennent des chemins ABSOLUS dans `files` et écrivent leurs résultats dans un nouveau "
    "dossier (ou dans `output_dir`) : les fichiers d'origine ne sont pas modifiés. Le résultat liste les fichiers "
    "produits. Les outils texte prennent `input_text`. Tout est traité sur la machine de l'utilisateur.\n"
    "OpenToolbox is a local, offline toolbox. File tools take ABSOLUTE paths in `files` and write new files; "
    "text tools take `input_text`. Option labels are in French."
)


# --------------------------------------------------------------------------- réglages


def mcp_settings() -> dict:
    from .theme import prefs

    p = prefs()
    def str_list(key: str) -> list[str] | None:
        try:
            v = json.loads(p.get(key, "[]") or "[]")
        except (ValueError, RecursionError):
            return None
        return v if isinstance(v, list) and all(isinstance(x, str) for x in v) else None

    disabled, roots = str_list("mcp/disabled_categories"), str_list("mcp/allowed_roots")
    if disabled is None or roots is None:
        # réglages abîmés (modifiés à la main) : on ferme tout plutôt que de tout ouvrir
        from .tools import CATEGORIES

        return {"allow_modify": False, "disabled": {c for c, _ in CATEGORIES}, "roots": [], "damaged": True}
    return {"allow_modify": p.get("mcp/allow_modify", False, bool), "disabled": set(disabled), "roots": roots,
            "unrestricted": p.get("mcp/unrestricted", False, bool), "damaged": False}


def default_roots() -> list[str]:
    """Dossiers accessibles quand l'utilisateur n'en a choisi aucun : ses dossiers de documents et celui des
    résultats, jamais tout le disque (~/.ssh, profils de navigateur…) sans qu'il l'ait demandé."""
    from PySide6.QtCore import QStandardPaths

    from .core import output_root

    L = QStandardPaths.StandardLocation
    dirs = [QStandardPaths.writableLocation(k) for k in (L.DocumentsLocation, L.DesktopLocation, L.DownloadLocation,
                                                          L.PicturesLocation, L.MoviesLocation, L.MusicLocation)]
    home = str(Path.home())
    # sans dossiers standards (certains Linux), writableLocation renvoie le dossier personnel : on l'écarte
    return list(dict.fromkeys(d for d in dirs + [str(output_root())] if d and d != home))


# Dossiers auxquels l'assistant est limité (Aide › Connecter à une IA ; sans choix : default_roots()) ; vide : aucune
# limite (case « aucune limite » cochée). Chargé par serve().
ALLOWED_ROOTS: list[Path] = []


def effective_roots(st: dict) -> list[str]:
    """Dossiers retenus : ceux de l'utilisateur, sinon les dossiers usuels ; aucun (pas de limite) seulement si
    l'utilisateur a coché « aucune limite »."""
    return [] if st.get("unrestricted") else (st["roots"] or default_roots())


def resolved_root(raw: str) -> Path | None:
    """Un chemin de préférence inutilisable ne doit ni arrêter le serveur, ni élargir les accès."""
    if "\x00" in raw or raw.replace("\\", "/").startswith("//"):
        return None
    try:
        p = Path(raw).expanduser()
        return p.resolve() if p.is_absolute() else None
    except (OSError, ValueError, RuntimeError):
        return None


def set_allowed_roots(roots: list[str], *, require_roots: bool = False) -> None:
    ALLOWED_ROOTS.clear()
    for r in roots:
        if (p := resolved_root(r)) is not None:
            ALLOWED_ROOTS.append(p)
    if (roots or require_roots) and not ALLOWED_ROOTS:
        # des dossiers étaient demandés mais aucun n'est utilisable : tout refuser (et non « aucune limite »)
        ALLOWED_ROOTS.append(Path(os.devnull).resolve() / "aucun-dossier-autorise")


def launch_command(compact: bool = False) -> list[str]:
    """Commande à donner aux clients MCP pour lancer ce serveur."""
    base = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "opentoolbox"]
    return base + ["--mcp"] + (["--compact"] if compact else [])


# --------------------------------------------------------------------------- options → schéma JSON


def _choices(o: Opt) -> list[tuple[Any, str]]:
    return [c if isinstance(c, tuple) else (c, str(c)) for c in (o.choices or [])]


def _json_value(v: Any) -> Any:
    return v if isinstance(v, (str, int, float, bool)) or v is None else str(v)


def opt_default(o: Opt) -> Any:
    """Valeur par défaut telle que le formulaire de l'application l'aurait initialisée."""
    if o.kind == "bool":
        return bool(o.default)
    if o.kind == "int":
        return min(max(int(o.default or 0), int(o.minimum)), int(o.maximum))
    if o.kind == "float":
        return min(max(float(o.default or 0), o.minimum), o.maximum)
    if o.kind == "choice":
        vals = [v for v, _ in _choices(o)]
        return o.default if o.default in vals else (vals[0] if vals else None)
    return str(o.default or "")


def opt_schema(o: Opt) -> dict:
    desc = o.label.rstrip(" :")
    if o.help:
        desc += f". {o.help}"
    if o.kind == "bool":
        s: dict = {"type": "boolean"}
    elif o.kind == "int":
        s = {"type": "integer", "minimum": int(o.minimum), "maximum": int(o.maximum)}
    elif o.kind == "float":
        s = {"type": "number", "minimum": o.minimum, "maximum": o.maximum}
    elif o.kind == "choice":
        ch = _choices(o)
        s = {"enum": [_json_value(v) for v, _ in ch]}
        labels = [f"{json.dumps(_json_value(v), ensure_ascii=False)} = {lab}" for v, lab in ch if str(v) != lab]
        if labels:
            desc += " (" + " ; ".join(labels) + ")"
    elif o.kind == "file":
        s = {"type": "string"}
        desc += " (chemin absolu d'un fichier" + (f", {o.file_filter}" if o.file_filter else "") + ")"
    elif o.kind == "folder":
        s = {"type": "string"}
        desc += " (chemin absolu d'un dossier)"
    else:
        s = {"type": "string"}
    if o.suffix.strip():
        desc += f" [unité : {o.suffix.strip()}]"
    if o.visible_if:
        key, vals = o.visible_if
        desc += f" — utilisé seulement si {key} ∈ {[_json_value(v) for v in vals]}"
    s["description"] = desc
    d = opt_default(o)
    if d is not None and o.kind != "password":
        s["default"] = _json_value(d)
    return s


def local_path(raw: Any, what: str) -> Path:
    r"""Chemin local absolu venant de l'IA. Refuse les adresses web (FFmpeg les téléchargerait) et les chemins réseau
    Windows (\\serveur\partage : leur simple consultation envoie l'empreinte NTLM de l'utilisateur au serveur)."""
    if not isinstance(raw, str):
        raise ToolError(f"{what} : chemin attendu sous forme de texte.")
    s = raw.strip()
    if "\x00" in s:
        raise ToolError(f"{what} : chemin invalide (caractère nul).")
    unc = s.replace("/", "\\").startswith("\\\\")  # « \srv », « //srv », « /\srv »… : partage réseau
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", s) or unc:
        raise ToolError(f"{what} : seuls les fichiers locaux sont acceptés (pas d'adresse web ni de partage réseau).")
    try:
        p = Path(s).expanduser()
        if not p.is_absolute():
            raise ToolError(f"{what} : chemin relatif refusé (« {s} ») ; donnez un chemin absolu.")
        inside = within_allowed(p)  # résolu : un lien symbolique ou « .. » ne fait pas sortir des dossiers autorisés
    except (OSError, ValueError, RuntimeError):
        raise ToolError(f"{what} : chemin invalide.")
    if not inside:
        raise ToolError(f"{what} : en dehors des dossiers autorisés par l'utilisateur ("
                        + ", ".join(str(x) for x in ALLOWED_ROOTS) + ").")
    return p


def within_allowed(p: Path) -> bool:
    if not ALLOWED_ROOTS:
        return True
    r = p.resolve()
    return any(r == root or r.is_relative_to(root) for root in ALLOWED_ROOTS)


def check_links(d: Path) -> None:
    """Un dossier donné par l'IA ne doit pas contenir de lien (symbolique ou jonction) vers l'extérieur des dossiers
    autorisés : les outils qui le parcourent (archive ZIP, liste…) liraient le fichier visé."""
    if not ALLOWED_ROOTS:
        return
    for x in d.rglob("*"):
        if not (x.is_symlink() or x.is_junction()):
            continue
        try:
            inside = within_allowed(x)
        except (OSError, ValueError, RuntimeError):  # boucle de liens, chemin illisible
            inside = False
        if not inside:
            raise ToolError(f"dossier {d} : le lien {x} mène en dehors des dossiers autorisés par l'utilisateur.")


def _forbidden_outputs() -> list[Path]:
    """Dossiers où une IA ne doit jamais écrire : démarrage automatique (un script déposé là s'exécuterait à chaque
    session) et dossiers du système ou des programmes."""
    from .tools.fichiers.effacement import _system_dirs

    home = Path.home()
    env = os.environ.get
    dirs = [home / ".config" / "autostart", home / ".config" / "systemd", home / "Library" / "LaunchAgents",
            Path("/Library/LaunchAgents"), Path("/Library/LaunchDaemons"), Path("/etc")]
    if IS_WINDOWS:
        dirs += [Path(env("APPDATA") or home / "AppData" / "Roaming") / "Microsoft" / "Windows" / "Start Menu",
                 Path(env("ProgramData") or r"C:\ProgramData") / "Microsoft" / "Windows" / "Start Menu"]
    out = []
    for d in dirs + _system_dirs():
        try:
            out.append(d.resolve())
        except OSError:
            pass
    return out


def output_dir_path(raw: Any) -> Path:
    """Dossier de destination choisi par l'IA : local, absolu, et hors des dossiers de démarrage et du système."""
    p = local_path(raw, "« output_dir »")
    try:
        r = p.resolve()
    except (OSError, ValueError, RuntimeError):
        raise ToolError("« output_dir » : chemin invalide.")
    for d in _forbidden_outputs():
        if r == d or r.is_relative_to(d):
            raise ToolError(f"« output_dir » : écriture refusée dans {d} (dossier de démarrage automatique ou du "
                            "système). Choisissez un dossier de documents.")
    return p


def coerce(o: Opt, value: Any) -> Any:
    try:
        if o.kind == "bool":
            if isinstance(value, (bool, int)) and value in (0, 1):
                return bool(value)
            if isinstance(value, str):
                s = value.strip().lower()
                if s in ("1", "true", "oui", "yes", "vrai", "on"):
                    return True
                if s in ("0", "false", "non", "no", "faux", "off"):
                    return False
            raise ToolError(f"« {o.key} » attend un booléen (true ou false).")
        if o.kind == "int":
            number = float(value)
            if isinstance(value, bool) or not number.is_integer():
                raise ValueError
            v = int(number)
            if not o.minimum <= v <= o.maximum:
                raise ToolError(f"« {o.key} » doit être entre {int(o.minimum)} et {int(o.maximum)}.")
            return v
        if o.kind == "float":
            f = float(str(value).replace(",", "."))
            if not o.minimum <= f <= o.maximum:
                raise ToolError(f"« {o.key} » doit être entre {o.minimum:g} et {o.maximum:g}.")
            return f
        if o.kind == "choice":
            for v, _ in _choices(o):
                if v == value or str(v) == str(value):
                    return v
            allowed = ", ".join(json.dumps(_json_value(v), ensure_ascii=False) for v, _ in _choices(o))
            raise ToolError(f"valeur invalide pour « {o.key} » : {value!r}. Valeurs possibles : {allowed}")
        if o.kind in ("file", "folder") and value not in (None, ""):
            return str(local_path(value, f"« {o.key} »"))
        if o.kind == "password" and not isinstance(value, str):
            raise ToolError(f"« {o.key} » attend du texte.")
        return "" if value is None else str(value)
    except (TypeError, ValueError, OverflowError):  # OverflowError : int(1e309)
        raise ToolError(f"valeur invalide pour « {o.key} » : {value!r}") from None


# --------------------------------------------------------------------------- outils exposés


def _text_tool_classes():
    from .tools.texte.essentiels import GeneratorTool, TransformTool

    return TransformTool, GeneratorTool


class Exposed:
    """Un outil d'OpenToolbox vu comme un outil MCP."""

    def __init__(self, tool: Tool, kind: str, allow_modify: bool):
        self.tool = tool
        self.kind = kind  # batch, transform, generator
        opts: list[Opt] = list(getattr(tool, "options", []) or [])
        self.hidden: dict[str, Any] = {}
        mod = getattr(tool, "modifies_inputs", ()) if kind == "batch" else ()
        self.destructive = bool(mod) and allow_modify
        if mod and not allow_modify:
            for o in opts:
                if o.key in mod:
                    self.hidden[o.key] = False if o.kind == "bool" else opt_default(o)
            opts = [o for o in opts if o.key not in mod]
        self.opts = opts
        self.all_opts = list(getattr(tool, "options", []) or [])

    @property
    def name(self) -> str:
        return self.tool.id

    def describe(self) -> dict:
        t = self.tool
        props: dict[str, dict] = {}
        required: list[str] = []
        desc = t.description.strip()
        if self.kind == "batch":
            assert isinstance(t, BatchTool)
            item = "chemin absolu d'un fichier" + (" ou d'un dossier" if t.accept_dirs else "")
            fdesc = f"Fichiers à traiter ({item})."
            if t.extensions:
                fdesc += " Formats acceptés : " + ", ".join(t.extensions) + "."
            if not t.accept_dirs:
                fdesc += " Un dossier est remplacé par les fichiers compatibles qu'il contient."
            if t.combine:
                fdesc += " Tous les fichiers sont traités ensemble (dans l'ordre donné)."
            props["files"] = {"type": "array", "items": {"type": "string"}, "minItems": max(1, t.min_files),
                              "description": fdesc}
            required.append("files")
            if t.writes_output:
                props["output_dir"] = {"type": "string", "description":
                                       "Dossier de destination (chemin absolu, créé si besoin). Par défaut : un "
                                       "dossier daté dans le dossier de résultats d'OpenToolbox."}
                desc += " Écrit de nouveaux fichiers ; les originaux ne sont pas modifiés."
            elif self.destructive:
                desc += " Peut modifier les fichiers d'origine selon les options."
            else:
                desc += " Ne crée aucun fichier : le résultat est un rapport texte."
            if self.destructive and t.writes_output:
                desc += " Certaines options modifient les fichiers d'origine."
        elif self.kind == "transform":
            props["input_text"] = {"type": "string", "description": f"{getattr(t, 'input_label', 'Entrée')} (texte)."}
            required.append("input_text")
        for o in self.opts:
            if o.key in props:
                continue
            props[o.key] = opt_schema(o)
        return {
            "name": self.name,
            "title": t.name,
            "description": f"{desc} [{t.category}]",
            "inputSchema": {"type": "object", "properties": props, "required": required, "additionalProperties": False},
            "annotations": {
                "title": t.name,
                "readOnlyHint": self.kind != "batch" or (not getattr(t, "writes_output", True) and not self.destructive),
                "destructiveHint": self.destructive,
                "idempotentHint": self.kind != "batch",
                "openWorldHint": False,
            },
        }

    def options_from(self, args: dict) -> dict:
        known = {o.key for o in self.opts} | {"files", "output_dir", "input_text"}
        unknown = sorted(set(args) - known)
        if unknown:
            raise ToolError(f"paramètre(s) inconnu(s) : {', '.join(unknown)}. Paramètres possibles : "
                            f"{', '.join(sorted(known & set(self.describe()['inputSchema']['properties'])))}")
        vals = {}
        for o in self.all_opts:
            if o.key in self.hidden:
                vals[o.key] = self.hidden[o.key]
            elif o.key in args:
                vals[o.key] = coerce(o, args[o.key])
            else:
                vals[o.key] = opt_default(o)
        return vals


def collect_files(tool: BatchTool, raw: Any) -> list[Path]:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        raise ToolError("« files » doit être une liste de chemins de fichiers.")
    exts = tuple(e.lower().lstrip(".") for e in tool.extensions)

    def ok(p: Path) -> bool:
        return not exts or p.suffix.lower().lstrip(".") in exts

    paths: list[Path] = []
    for r in raw:
        p = local_path(r, "fichier")
        if not p.exists():
            raise ToolError(f"fichier introuvable : {p}")
        if p.is_dir():
            check_links(p)
            if tool.accept_dirs:
                paths.append(p)
            else:
                found = sorted(x for x in p.rglob("*") if x.is_file() and ok(x))
                if not found:
                    raise ToolError(f"aucun fichier compatible dans le dossier {p}")
                paths += found
        elif ok(p):
            paths.append(p)
        else:
            raise ToolError(f"format non pris en charge par « {tool.name} » : {p.name} "
                            f"(formats acceptés : {', '.join(exts)})")
    uniq = list(dict.fromkeys(paths))  # sans doublons, dans l'ordre
    if len(uniq) < tool.min_files:
        raise ToolError(f"« {tool.name} » demande au moins {tool.min_files} fichiers.")
    return uniq


def exposed_tools() -> dict[str, Exposed]:
    from .tools import load_all

    TransformTool, GeneratorTool = _text_tool_classes()
    st = mcp_settings()
    res: dict[str, Exposed] = {}
    for t in load_all():
        if t.category in st["disabled"] or getattr(t, "mcp_exclude", False):
            continue
        if isinstance(t, BatchTool):
            kind = "batch"
        elif isinstance(t, TransformTool):
            kind = "transform"
        elif isinstance(t, GeneratorTool):
            kind = "generator"
        else:
            continue
        res[t.id] = Exposed(t, kind, st["allow_modify"])
    return res


# --------------------------------------------------------------------------- mode compact

COMPACT_TOOLS = [
    {
        "name": "find_tools",
        "title": "Chercher un outil OpenToolbox",
        "description": "Liste les outils d'OpenToolbox (PDF, images, vidéo, audio, documents, texte, fichiers) qui "
                       "correspondent à une recherche en français ou en anglais (mots-clés : « fusionner pdf », "
                       "« compresser vidéo », « base64 »…). Sans requête : tous les outils. Ensuite, appelez "
                       "get_tool_schema puis run_tool.",
        "inputSchema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Mots-clés (facultatif)."},
            "category": {"type": "string", "description": "Catégorie (facultatif) : PDF, Images, Vidéo et audio, "
                         "Documents, Texte et développement, Fichiers, Utilitaires."}},
            "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "get_tool_schema",
        "title": "Paramètres d'un outil OpenToolbox",
        "description": "Donne la description et le schéma JSON des paramètres d'un outil (nom obtenu avec find_tools).",
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                        "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "run_tool",
        "title": "Lancer un outil OpenToolbox",
        "description": "Exécute un outil d'OpenToolbox sur la machine de l'utilisateur. `arguments` suit le schéma "
                       "donné par get_tool_schema (fichiers en chemins absolus dans `files`, texte dans `input_text`). "
                       "Les résultats sont écrits dans de nouveaux fichiers.",
        "inputSchema": {"type": "object", "properties": {
            "name": {"type": "string"}, "arguments": {"type": "object"}}, "required": ["name"],
            "additionalProperties": False},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
    },
]


_fold = fold


def find_tools(tools: dict[str, Exposed], query: str = "", category: str = "") -> str:
    words = _fold(query).split()
    hits = []
    for e in tools.values():
        t = e.tool
        if category and _fold(category) not in _fold(t.category):
            continue
        hay = _fold(f"{t.id} {t.name} {t.description} {t.keywords} {t.category}")
        score = sum(w in hay for w in words)
        if words and score == 0:
            continue
        hits.append((-score, t.category, t.id, f"- {t.id} — {t.name} : {t.description} [{t.category}]"))
    if not hits:
        return "Aucun outil ne correspond. Essayez d'autres mots-clés, ou find_tools sans requête."
    hits.sort()
    return f"{len(hits)} outil(s) :\n" + "\n".join(h[3] for h in hits[:60])


# --------------------------------------------------------------------------- exécution


class McpJob(Job):
    """Tâche exécutée hors de l'interface : journal en mémoire, progression envoyée au client."""

    def __init__(self, server: "Server", progress_token: Any = None):
        super().__init__(lambda j: None)
        self.server = server
        self.token = progress_token
        self.lines: list[str] = []
        self._last = (0.0, -1)

    def log(self, msg: str) -> None:
        self.lines.append(str(msg))

    def fraction(self, f: float) -> None:
        if self.token is None:
            return
        f = min(max(f, 0.0), 1.0)
        v = int((self._base + f * self._span) * 1000)
        now = time.monotonic()
        if v != self._last[1] and (now - self._last[0] > 0.5 or v >= 1000):
            self._last = (now, v)
            self.server.notify("notifications/progress", {"progressToken": self.token, "progress": v, "total": 1000})


class Server:
    def __init__(self, out, compact: bool = False):
        self.out = out
        self.compact = compact
        self.lock = threading.Lock()
        self.jobs: dict[Any, McpJob] = {}
        self.threads: list[threading.Thread] = []
        self.tools: dict[str, Exposed] | None = None
        self.protocol = PROTOCOLS[0]

    # transport
    def send(self, msg: dict) -> None:
        data = (json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self.lock:
            self.out.write(data)
            self.out.flush()

    def notify(self, method: str, params: dict) -> None:
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def reply(self, rid: Any, result: dict) -> None:
        self.send({"jsonrpc": "2.0", "id": rid, "result": result})

    def fail(self, rid: Any, code: int, message: str) -> None:
        self.send({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})

    def get_tools(self) -> dict[str, Exposed]:
        if self.tools is None:
            self.tools = exposed_tools()
        return self.tools

    # protocole
    def handle(self, msg: Any) -> None:
        if isinstance(msg, list):  # lot JSON-RPC (anciennes versions du protocole) : un seul niveau
            for m in msg:
                if isinstance(m, list):  # un lot dans un lot est invalide (et la récursion arrêterait le serveur)
                    self.fail(None, -32600, "Requête invalide : lot imbriqué.")
                else:
                    self.handle(m)
            return
        if not isinstance(msg, dict):
            self.fail(None, -32600, "Requête invalide")
            return
        method = msg.get("method")
        rid = msg.get("id")
        params = msg.get("params")
        if method is None:  # réponse à une requête du serveur : on n'en envoie pas
            return
        is_request = "id" in msg
        if is_request and not (rid is None or isinstance(rid, (str, int))):  # JSON-RPC : identifiant texte ou nombre
            self.fail(None, -32600, "Requête invalide : « id » doit être un texte ou un nombre.")
            return
        if params is None:
            params = {}
        elif not isinstance(params, dict):
            if is_request:
                self.fail(rid, -32602, "Paramètres invalides : « params » doit être un objet.")
            return
        try:
            self.dispatch(method, rid, params, is_request)
        except Exception as e:  # noqa: BLE001
            if is_request:
                self.fail(rid, -32603, f"{type(e).__name__}: {e}")

    def dispatch(self, method: str, rid: Any, params: dict, is_request: bool) -> None:
        """Une requête ou notification déjà validée par handle()."""
        if method == "initialize":
            asked = params.get("protocolVersion")
            self.protocol = asked if asked in PROTOCOLS else PROTOCOLS[0]
            self.reply(rid, {
                "protocolVersion": self.protocol,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": APP_NAME, "version": APP_VERSION},
                "instructions": INSTRUCTIONS,
            })
        elif method == "ping":
            self.reply(rid, {})
        elif method == "tools/list":
            if self.compact:
                self.reply(rid, {"tools": COMPACT_TOOLS})
            else:
                self.reply(rid, {"tools": [e.describe() for e in self.get_tools().values()]})
        elif method == "tools/call":
            if is_request:  # une notification n'attend pas de réponse : un appel d'outil n'en est pas une
                self.start_call(rid, params)
        elif method == "notifications/cancelled":
            req = params.get("requestId") if isinstance(params, dict) else None
            job = self.jobs.get(req) if isinstance(req, (str, int)) else None
            if job:
                job.cancel()
        elif method.startswith("notifications/"):
            pass
        elif is_request:
            self.fail(rid, -32601, f"Méthode inconnue : {method}")

    def start_call(self, rid: Any, params: dict) -> None:
        name = params.get("name")
        args = params.get("arguments", {})
        if self.compact:
            if not isinstance(args, dict):
                self.fail(rid, -32602, "« arguments » doit être un objet.")
                return
            if name == "find_tools":
                text = find_tools(self.get_tools(), str(args.get("query") or ""), str(args.get("category") or ""))
                self.reply(rid, {"content": [{"type": "text", "text": text}]})
                return
            if name in ("get_tool_schema", "run_tool"):
                target = self.get_tools().get(str(args.get("name") or ""))
                if target is None:
                    self.reply(rid, {"content": [{"type": "text", "text": f"Outil inconnu : {args.get('name')!r}. "
                                                  "Utilisez find_tools pour trouver son nom."}], "isError": True})
                    return
                if name == "get_tool_schema":
                    d = target.describe()
                    self.reply(rid, {"content": [{"type": "text", "text": json.dumps(
                        {"name": d["name"], "title": d["title"], "description": d["description"],
                         "inputSchema": d["inputSchema"]}, ensure_ascii=False, indent=1)}]})
                    return
                name, args = target.name, args.get("arguments", {})
            else:
                self.fail(rid, -32602, f"Outil inconnu : {name}")
                return
        ex = self.get_tools().get(name) if isinstance(name, str) else None
        if ex is None:
            self.fail(rid, -32602, f"Outil inconnu : {name}")
            return
        if not isinstance(args, dict):
            self.fail(rid, -32602, "« arguments » doit être un objet.")
            return
        token = (params.get("_meta") or {}).get("progressToken")
        job = McpJob(self, token)
        self.jobs[rid] = job
        th = threading.Thread(target=self.run_call, args=(rid, ex, args, job), daemon=True)
        self.threads = [t for t in self.threads if t.is_alive()] + [th]
        th.start()

    def run_call(self, rid: Any, ex: Exposed, args: dict, job: McpJob) -> None:
        from . import core

        core._CURRENT.job = job
        try:
            with SLOTS:
                job.check()  # annulé pendant l'attente
                result = self.execute(ex, args, job)
        except Cancelled:
            return  # le client a annulé : pas de réponse
        except ToolError as e:
            result = self.error_result(str(e), job)
        except Exception as e:  # noqa: BLE001
            # Le client ne doit pas recevoir les chemins du code ni les valeurs de l'exception.
            if sys.stderr is not None:
                traceback.print_tb(e.__traceback__, limit=6, file=sys.stderr)
            result = self.error_result(f"Erreur interne de l'outil « {ex.name} » ({type(e).__name__}).", job)
        finally:
            self.jobs.pop(rid, None)
        if job.cancelled:
            return
        self.reply(rid, result)

    @staticmethod
    def error_result(message: str, job: McpJob) -> dict:
        text = f"Erreur : {message}"
        if job.lines:
            text += "\n\nJournal :\n" + "\n".join(job.lines[-40:])
        return {"content": [{"type": "text", "text": text}], "isError": True}

    def execute(self, ex: Exposed, args: dict, job: McpJob) -> dict:
        t = ex.tool
        opts = ex.options_from(args)
        if ex.kind == "transform":
            text = args.get("input_text")
            if not isinstance(text, str):
                raise ToolError("« input_text » (texte) est obligatoire.")
            out = t.transform(text, opts)  # type: ignore[attr-defined]
            return {"content": [{"type": "text", "text": out}], "structuredContent": {"result": out}}
        if ex.kind == "generator":
            out = t.generate(opts)  # type: ignore[attr-defined]
            return {"content": [{"type": "text", "text": out}], "structuredContent": {"result": out}}
        assert isinstance(t, BatchTool)
        paths = collect_files(t, args.get("files"))
        msg = t.validate(opts)
        if msg:
            raise ToolError(msg)
        from .components import get_component

        # Depuis une IA, OpenToolbox ne se connecte jamais à Internet : pas de téléchargement automatique.
        for k in t.needs_install(paths, opts):
            comp = get_component(k)
            if not comp.installed():
                raise ToolError(f"« {t.name} » a besoin de {comp.name} ({comp.size}), qui n'est pas installé. "
                                "Demandez à l'utilisateur de l'installer depuis OpenToolbox : Aide › Composants "
                                "(le serveur MCP ne télécharge rien lui-même).")
        out_dir: Path | None = None
        if t.writes_output:
            # Même contrôle pour la destination par défaut, avant tout mkdir dans run_batch.
            raw = args["output_dir"] if "output_dir" in args else str(dated_output_dir(t.name))
            out_dir = output_dir_path(raw)
        job.segment(0, 1)
        results = run_batch(job, t, paths, opts, out_dir, False)
        files = [str(p) for p in results]
        lines = [f"{t.name} : {len(paths)} fichier(s) traité(s)."]
        if files:
            lines.append(f"{len(files)} résultat(s)" + (f" dans {out_dir}" if out_dir else "") + " :")
            lines += [f"- {f}" for f in files]
        report = [ln for ln in job.lines if not ln.startswith("→ ")]
        if report:
            lines += ["", "Journal :"] + report[-200:]
        structured: dict[str, Any] = {"files": files, "log": job.lines[-200:]}
        if out_dir:
            structured["output_dir"] = str(out_dir)
        return {"content": [{"type": "text", "text": "\n".join(lines)}], "structuredContent": structured}


# --------------------------------------------------------------------------- aperçu


class _Capture:
    """Sortie du serveur gardée en mémoire (aperçu) au lieu d'être envoyée à un assistant."""

    def __init__(self) -> None:
        self.lines: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.lines.append(data)

    def flush(self) -> None:
        pass


def preview(compact: bool = False) -> dict:
    """Exactement ce que l'assistant reçoit avec les réglages actuels : les réponses du vrai serveur à
    « initialize » et « tools/list », plus les limites appliquées sans lui être décrites (dossiers, réseau,
    fichiers d'origine). Ni réseau, ni processus séparé."""
    out = _Capture()
    server = Server(out, compact=compact)
    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": PROTOCOLS[0]}})
    server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    init, tools = (json.loads(line)["result"] for line in out.lines)
    st = mcp_settings()
    roots = effective_roots(st)
    return {
        "command": launch_command(compact),
        "initialize": init,
        "tools/list": tools,
        "limits": {
            "folders": "aucune limite : tous les fichiers de l'ordinateur" if st.get("unrestricted") else roots,
            "network": "bloqué (aucune connexion, aucun téléchargement de composant)",
            "modify_originals": bool(st["allow_modify"]),
            "disabled_categories": sorted(st["disabled"]),
            "settings_damaged": bool(st.get("damaged")),
        },
    }


def preview_main(args: list[str]) -> int:
    """OpenToolbox --mcp-preview [--compact] [fichier.json] : l'aperçu en JSON (sortie standard ou fichier)."""
    from .core import headless_qt_env

    headless_qt_env()
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([sys.argv[0], "-platform", "offscreen"])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    _load_output_root()
    text = json.dumps(preview("--compact" in args), ensure_ascii=False, indent=2) + "\n"
    dest = [a for a in args if not a.startswith("--")]
    if dest:
        Path(dest[0]).write_text(text, encoding="utf-8")
    elif sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        sys.stdout.write(text)
    else:  # exécutable fenêtré sous Windows : pas de console
        return 2
    return 0


# --------------------------------------------------------------------------- point d'entrée


def _std_streams():
    """(entrée, sortie) binaires du protocole ; la sortie standard Python est ensuite redirigée vers stderr pour
    qu'aucun print() ou bibliothèque ne puisse corrompre le flux JSON."""
    if sys.stdin is not None and sys.stdout is not None:
        try:
            fin = sys.stdin.buffer
            fout = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
            try:
                os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
            except (OSError, AttributeError, ValueError):
                pass
            sys.stdout = sys.stderr
            return fin, fout
        except (OSError, AttributeError, ValueError):
            pass
    if IS_WINDOWS:  # exécutable « fenêtré » : pas de sys.stdin/stdout, mais les tubes du client existent
        import ctypes
        import msvcrt

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        k32.GetStdHandle.restype = ctypes.c_void_p  # HANDLE 64 bits (int par défaut : tronqué)
        fin = os.fdopen(msvcrt.open_osfhandle(k32.GetStdHandle(-10), os.O_RDONLY | os.O_BINARY), "rb")  # type: ignore[attr-defined]
        fout = os.fdopen(msvcrt.open_osfhandle(k32.GetStdHandle(-11), os.O_WRONLY | os.O_BINARY), "wb")  # type: ignore[attr-defined, assignment]
        devnull = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = devnull
        if sys.stderr is None:
            sys.stderr = devnull
        return fin, fout
    raise SystemExit("Pas d'entrée/sortie standard : le serveur MCP doit être lancé par un client MCP.")


def _block_network() -> None:
    """Filet de sécurité : toute connexion réseau ouverte depuis Python échoue (le protocole passe par stdin/stdout)."""
    import socket

    msg = "accès réseau désactivé : OpenToolbox reste hors ligne quand il est piloté par une IA"
    inet = (socket.AF_INET, socket.AF_INET6)
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def guard(orig):
        def wrapper(self, *a, **k):
            if self.family in inet:  # les sockets locaux (AF_UNIX) restent permis
                raise OSError(msg)
            return orig(self, *a, **k)
        return wrapper

    def refuse(*_a, **_k):
        raise OSError(msg)

    socket.socket.connect = guard(connect)  # type: ignore[method-assign]
    socket.socket.connect_ex = guard(connect_ex)  # type: ignore[method-assign]
    socket.getaddrinfo = refuse  # type: ignore[assignment]


def _load_output_root() -> None:
    from .theme import prefs

    root = prefs().get("output_root", "")
    set_output_root(Path(root) if root else None)


def serve() -> int:
    from . import components

    components.OFFLINE = True  # piloté par une IA : aucun accès à Internet
    # Microsoft Office pourrait suivre les liens d'un document (modèle distant, images) : LibreOffice seulement
    os.environ["OPENTOOLBOX_NO_MSOFFICE"] = "1"
    _block_network()
    fin, fout = _std_streams()
    from .core import headless_qt_env, headless_qt_fonts

    headless_qt_env()
    from PySide6.QtWidgets import QApplication

    app = QApplication([sys.argv[0], "-platform", "offscreen"])  # polices, QPdfWriter, QTextDocument…
    headless_qt_fonts()
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    _load_output_root()
    settings = mcp_settings()
    set_allowed_roots(effective_roots(settings), require_roots=not settings.get("unrestricted"))
    server = Server(fout, compact="--compact" in sys.argv[1:])
    for raw in iter(fin.readline, b""):
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):  # RecursionError : imbrication démesurée ([[[[…), sinon arrêt du serveur
            server.fail(None, -32700, "JSON invalide")
            continue
        server.handle(msg)
    for job in list(server.jobs.values()):  # le client s'est déconnecté
        job.cancel()
    # on laisse les traitements annulés supprimer leurs fichiers incomplets avant de quitter (30 s au plus)
    deadline = time.monotonic() + 30
    for th in server.threads:
        th.join(max(0.0, deadline - time.monotonic()))
    return 0
