"""Pick the audio engine for this operating system."""
import sys

IS_WINDOWS = sys.platform == "win32"


def create_engine():
    if IS_WINDOWS:
        from .windows.engine import WindowsEngine
        return WindowsEngine()
    from .engine import Engine
    return Engine()


def open_bluetooth_settings():
    """Open the system's Bluetooth settings; False if no settings app was found."""
    import subprocess
    if IS_WINDOWS:
        import os
        os.startfile("ms-settings:bluetooth")
        return True
    for cmd in (["gnome-control-center", "bluetooth"], ["blueman-manager"]):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return True
        except OSError:
            continue
    return False
