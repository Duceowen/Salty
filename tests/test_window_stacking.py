"""Dialogs must open in front of the window that launched them.

Stay-on-top Salty windows sit in a higher band than a normal confirmation.
These checks open the real pop-out, settings and confirmation windows and
assert ownership, inherited always-on-top, and stacking order when a
window manager publishes _NET_CLIENT_LIST_STACKING.
"""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import time
import tkinter as tk
import types

if sys.version_info < (3, 10):
    sys.exit("test_window_stacking.py needs Python 3.10+")

nb = types.ModuleType("myNotebook")
nb.Frame = tk.Frame
nb.Checkbutton = tk.Checkbutton
nb.Label = tk.Label
nb.EntryMenu = tk.Entry
sys.modules["myNotebook"] = nb


class _Cfg:
    def __init__(self):
        self._d = {}

    def get_bool(self, key, default=None):
        value = self._d.get(key, default)
        return bool(value) if isinstance(value, bool) else default

    def get_int(self, key, default=None):
        value = self._d.get(key, default)
        return value if isinstance(value, int) else default

    def get_str(self, key, default=None):
        value = self._d.get(key, default)
        return value if isinstance(value, str) else default

    def set(self, key, value):
        self._d[key] = value


config_mod = types.ModuleType("config")
config_mod.appname = "EDMarketConnector"
config_mod.config = _Cfg()
sys.modules["config"] = config_mod

theme_mod = types.ModuleType("theme")


class _Theme:
    current = {"background": "grey4", "foreground": "#ff8000"}

    def update(self, _widget):
        return None


theme_mod.theme = _Theme()
sys.modules["theme"] = theme_mod

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
spec = importlib.util.spec_from_file_location("salty_stacking", REPO_ROOT / "load.py")
salty = importlib.util.module_from_spec(spec)
spec.loader.exec_module(salty)


def _stacking_ids() -> list[str]:
    try:
        raw = subprocess.check_output(
            ["xprop", "-root", "_NET_CLIENT_LIST_STACKING"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []
    if "#" not in raw:
        return []
    return [item.rstrip(",") for item in raw.split("#", 1)[1].split()]


def _frame_id(widget: tk.Misc) -> str:
    widget.update_idletasks()
    current = hex(int(widget.winfo_id()))
    stacking = set(_stacking_ids())
    for _ in range(6):
        if current in stacking:
            return current
        try:
            info = subprocess.check_output(
                ["xwininfo", "-id", current, "-tree"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            break
        parent = None
        for line in info.splitlines():
            if "Parent window id:" in line:
                parts = line.split()
                if len(parts) >= 4:
                    parent = parts[3]
                break
        if not parent or parent in ("0x0", current):
            break
        current = parent
    return current


def _assert_above(upper: tk.Misc, lower: tk.Misc, label: str) -> None:
    stacking = _stacking_ids()
    if not stacking:
        print(f"{label}: no WM stacking list, attribute checks only")
        return
    upper_id = _frame_id(upper)
    lower_id = _frame_id(lower)
    if upper_id not in stacking or lower_id not in stacking:
        print(f"{label}: windows not in stacking list ({upper_id}, {lower_id})")
        return
    assert stacking.index(upper_id) > stacking.index(lower_id), (
        f"{label}: {upper_id} is not above {lower_id} in {stacking}"
    )
    print(f"{label}: stacking OK")


def _confirm_window() -> tk.Toplevel:
    root = salty._host_root()
    for window in salty._iter_app_toplevels(root):
        if window is salty._popout or window is salty._settings_win:
            continue
        if isinstance(window, tk.Toplevel) and window.winfo_exists():
            try:
                redirected = window.wm_overrideredirect()
                if window.title() == salty.PLUGIN_DISPLAY_NAME and not redirected:
                    return window
            except Exception:
                continue
    raise AssertionError("confirmation window was not created")


root = tk.Tk()
root.geometry("900x700+40+40")
root.title("E:D Market Connector")
holder = tk.Frame(root)
holder.pack()
salty.plugin_app(holder).pack()
root.update_idletasks()
root.update()

salty._open_popout()
root.update()
salty._topmost_var.set(True)
salty._toggle_stay_on_top()
root.update()
salty._open_settings()
root.update()
time.sleep(0.15)
root.update()

assert salty._stay_on_top_enabled()
assert salty._dialog_needs_topmost(salty._popout)
assert salty._dialog_needs_topmost(salty._settings_win)
assert str(salty._popout.wm_transient()) == str(root)
assert str(salty._settings_win.wm_transient()) == str(root)
print("pop-out and settings stay owned by EDMC OK")

seen = {}


def _capture(bucket: dict, fn) -> None:
    try:
        fn()
    except Exception as exc:
        bucket["error"] = exc
    finally:
        for closer in list(salty._modal_closers):
            closer()


def _inspect_settings_confirm() -> None:
    dialog = _confirm_window()
    seen["dialog"] = dialog
    root.update()
    assert str(dialog.wm_transient()) == str(salty._settings_win), dialog.wm_transient()
    assert salty._dialog_needs_topmost(salty._settings_win, dialog)
    _assert_above(dialog, salty._settings_win, "confirm above settings")
    _assert_above(dialog, salty._popout, "confirm above pop-out")


root.after(200, lambda: _capture(seen, _inspect_settings_confirm))
assert salty._themed_confirm(salty._settings_win, "Clear the saved chat log?") is False
if seen.get("error"):
    raise seen["error"]
assert seen.get("dialog") is not None
print("settings confirmation stays in front OK")

salty._settings_win._salty_close()
root.update()


def _inspect_popout_confirm() -> None:
    dialog = _confirm_window()
    root.update()
    assert str(dialog.wm_transient()) == str(salty._popout), dialog.wm_transient()
    assert salty._dialog_needs_topmost(salty._popout, dialog)
    _assert_above(dialog, salty._popout, "confirm above pop-out")


root.after(200, lambda: _capture(seen, _inspect_popout_confirm))
assert salty._themed_confirm(salty._popout, "Clear the chat window?") is False
if seen.get("error"):
    raise seen["error"]
print("pop-out confirmation stays in front OK")

# A topmost window from "another plugin" should also keep the dialog in front.
other = tk.Toplevel(root)
other.title("Other plugin")
other.geometry("240x120+20+20")
other.wm_attributes("-topmost", True)
other.lift()
root.update()
salty._topmost_var.set(False)
salty._toggle_stay_on_top()
root.update()


def _inspect_other_plugin() -> None:
    dialog = _confirm_window()
    root.update()
    assert str(dialog.wm_transient()) == str(salty._popout), dialog.wm_transient()
    if salty._window_is_topmost(other):
        assert salty._dialog_needs_topmost(salty._popout, dialog)
    _assert_above(dialog, other, "confirm above other plugin")


seen.pop("error", None)
root.after(200, lambda: _capture(seen, _inspect_other_plugin))
assert salty._themed_confirm(salty._popout, "Clear the chat window?") is False
if seen.get("error"):
    raise seen["error"]
print("confirmation stays above another always-on-top window OK")

other.destroy()
root.destroy()
print("ALL WINDOW STACKING CHECKS PASS")
