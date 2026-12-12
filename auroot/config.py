"""Settings saved between sessions: ~/.config/auroot.json, or %APPDATA%\\Auroot on Windows."""
import json
import os

if os.name == "nt":
    PATH = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Auroot", "auroot.json")
    OLD_PATHS = []
else:
    PATH = os.path.expanduser("~/.config/auroot.json")
    # Earlier names of this app, read when the current file does not exist yet.
    OLD_PATHS = [os.path.expanduser("~/.config/audiroot.json"),
                 os.path.expanduser("~/.config/auditree.json"),
                 os.path.expanduser("~/.config/bt-multi-audio.json")]

DEFAULTS = {
    "auto": True,       # Auto sync on
    "delays": {},       # device key -> manual delay in ms
    "deselected": [],   # device keys the user switched off
    "known": {},        # device key -> {"label", "kind", "address"}, shown when disconnected
    "theme": "light",
}


def load(path=PATH, fallbacks=None):
    if fallbacks is None:
        fallbacks = OLD_PATHS if path == PATH else []
    cfg = {}
    for candidate in [path] + list(fallbacks):
        try:
            with open(candidate) as f:
                cfg = json.load(f)
            if candidate != path and isinstance(cfg, dict):
                save(cfg, path)  # move settings over to the current name once
            break
        except (OSError, json.JSONDecodeError):
            continue
    if not isinstance(cfg, dict):
        cfg = {}
    for key, value in DEFAULTS.items():
        if not isinstance(cfg.get(key), type(value)):
            cfg[key] = json.loads(json.dumps(value))  # fresh copy
    return cfg


def save(cfg, path=PATH):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass
