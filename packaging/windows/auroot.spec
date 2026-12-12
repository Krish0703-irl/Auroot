# PyInstaller spec for the Windows build: pyinstaller packaging/windows/auroot.spec
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))  # noqa: F821 (set by PyInstaller)

a = Analysis(
    [os.path.join(SPECPATH, "launch.py")],  # noqa: F821
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "assets"), "assets")],
    hiddenimports=collect_submodules("auroot") + [
        "gi.repository." + m for m in ("Gtk", "Gdk", "Gsk", "Graphene", "Gio", "GLib",
                                       "GObject", "Pango", "PangoCairo", "GdkPixbuf")],
    hooksconfig={"gi": {"module-versions": {"Gtk": "4.0", "Gdk": "4.0", "Gsk": "4.0"},
                        "icons": ["Adwaita"], "themes": ["Adwaita"], "languages": ["en_US"]}},
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Auroot", console=False,
          icon=os.path.join(ROOT, "assets", "auroot.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Auroot")
