"""Hide the Salty pop-out during DSS/FSS (Status.json GuiFocus 9 or 10)."""

import importlib.util
import pathlib
import sys
import types
import unittest

if sys.version_info < (3, 10):
    sys.exit("test_scanner_hide.py needs Python 3.10+")

nb = types.ModuleType("myNotebook")
nb.Frame = object
nb.Checkbutton = object
nb.Label = object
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
theme_mod.theme = types.SimpleNamespace(current={})
sys.modules["theme"] = theme_mod

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from status_flags import GUI_FOCUS_FSS, GUI_FOCUS_SAA, is_scanner_focus  # noqa: E402

spec = importlib.util.spec_from_file_location("salty_scanner_hide", REPO_ROOT / "load.py")
salty = importlib.util.module_from_spec(spec)
spec.loader.exec_module(salty)


class FakeWindow:
    def __init__(self, *, viewable=True, exists=True, x=100, y=120, width=560, height=360):
        self.events = []
        self._exists = exists
        self._viewable = viewable
        self._x = x
        self._y = y
        self._width = width
        self._height = height
        self.after_jobs = []

    def winfo_exists(self):
        return self._exists

    def winfo_viewable(self):
        return self._viewable

    def winfo_x(self):
        return self._x

    def winfo_y(self):
        return self._y

    def winfo_width(self):
        return self._width

    def winfo_height(self):
        return self._height

    def winfo_id(self):
        return 4242

    def withdraw(self):
        self._viewable = False
        self.events.append("withdraw")

    def deiconify(self):
        self._viewable = True
        self.events.append("deiconify")

    def geometry(self, value=None):
        if value is None:
            return f"{self._width}x{self._height}+{self._x}+{self._y}"
        self.events.append(("geometry", value))
        try:
            size, _, pos = value.partition("+")
            width, height = size.split("x")
            x, y = pos.split("+")
            self._width, self._height, self._x, self._y = int(width), int(height), int(x), int(y)
        except Exception:
            pass

    def wm_attributes(self, *args, **kwargs):
        self.events.append(("wm_attributes", args, kwargs))

    def attributes(self, *args, **kwargs):
        self.events.append(("attributes", args, kwargs))

    def lift(self):
        self.events.append("lift")

    def title(self, text=None):
        self.events.append(("title", text))

    def update_idletasks(self):
        self.events.append("update_idletasks")

    def after(self, ms, fn=None):
        self.after_jobs.append((ms, fn))
        return f"job-{len(self.after_jobs)}"

    def after_cancel(self, job):
        self.events.append(("after_cancel", job))


class ScannerFocus(unittest.TestCase):
    def test_dss_and_fss_are_scanner_modes(self):
        self.assertEqual(GUI_FOCUS_SAA, 9)
        self.assertEqual(GUI_FOCUS_FSS, 10)
        self.assertTrue(is_scanner_focus(9))
        self.assertTrue(is_scanner_focus(10))
        self.assertTrue(is_scanner_focus("9"))
        self.assertTrue(is_scanner_focus("10"))

    def test_other_focus_is_not_scanner(self):
        for value in (0, 1, 2, 5, 7, 8, 11, None, "", "bad"):
            self.assertFalse(is_scanner_focus(value), value)


class ScannerHidePopout(unittest.TestCase):
    def setUp(self):
        config_mod.config._d = {}
        salty._popout = FakeWindow()
        salty._in_scanner = False
        salty._scanner_hidden = False
        salty._scanner_geometry = None
        salty._scanner_restoring = False
        salty._hide_manual = "auto"
        salty._hide_on_foot = False

    def tearDown(self):
        salty._popout = None
        salty._in_scanner = False
        salty._scanner_hidden = False
        salty._scanner_geometry = None
        salty._scanner_restoring = False

    def test_default_setting_is_on(self):
        self.assertTrue(salty._hide_during_dss_fss_enabled())

    def test_withdraws_on_dss_and_restores_geometry_on_leave(self):
        salty.dashboard_entry("CMDR Test", False, {"Flags": 0, "GuiFocus": 9})
        self.assertTrue(salty._scanner_hidden)
        self.assertIn("withdraw", salty._popout.events)
        self.assertFalse(salty._popout.winfo_viewable())
        self.assertEqual(config_mod.config._d["salty_popout_x"], 100)
        self.assertEqual(config_mod.config._d["salty_popout_y"], 120)
        self.assertEqual(config_mod.config._d["salty_popout_width"], 560)
        self.assertEqual(config_mod.config._d["salty_popout_height"], 360)

        salty.dashboard_entry("CMDR Test", False, {"Flags": 0, "GuiFocus": 0})
        self.assertFalse(salty._scanner_hidden)
        self.assertIn(("geometry", "560x360+100+120"), salty._popout.events)
        self.assertIn("deiconify", salty._popout.events)
        self.assertTrue(salty._popout.winfo_viewable())
        self.assertNotIn("lift", salty._popout.events)

    def test_stays_hidden_when_moving_from_dss_to_fss(self):
        salty._set_scanner_focus({"GuiFocus": 9})
        salty._popout.events.clear()
        salty._set_scanner_focus({"GuiFocus": 10})
        self.assertTrue(salty._scanner_hidden)
        self.assertNotIn("deiconify", salty._popout.events)
        self.assertNotIn("withdraw", salty._popout.events)

    def test_setting_off_does_not_hide(self):
        config_mod.config.set("salty_hide_during_dss_fss", False)
        salty._set_scanner_focus({"GuiFocus": 10})
        self.assertFalse(salty._scanner_hidden)
        self.assertNotIn("withdraw", salty._popout.events)

    def test_toggle_off_restores_while_still_in_scanner(self):
        salty._set_scanner_focus({"GuiFocus": 9})
        config_mod.config.set("salty_hide_during_dss_fss", False)
        salty._apply_scanner_visibility()
        self.assertFalse(salty._scanner_hidden)
        self.assertIn("deiconify", salty._popout.events)

    def test_closed_window_is_not_restored(self):
        salty._popout = None
        salty._set_scanner_focus({"GuiFocus": 9})
        self.assertFalse(salty._scanner_hidden)
        salty._set_scanner_focus({"GuiFocus": 0})
        self.assertFalse(salty._scanner_hidden)

    def test_minimized_or_unmapped_window_is_left_alone(self):
        salty._popout._viewable = False
        salty._set_scanner_focus({"GuiFocus": 9})
        self.assertFalse(salty._scanner_hidden)
        self.assertNotIn("withdraw", salty._popout.events)

    def test_hides_if_popout_opens_while_already_in_fss(self):
        salty._popout = None
        salty._set_scanner_focus({"GuiFocus": 10})
        self.assertFalse(salty._scanner_hidden)
        salty._popout = FakeWindow()
        salty._apply_scanner_visibility()
        self.assertTrue(salty._scanner_hidden)
        self.assertIn("withdraw", salty._popout.events)

    def test_dashboard_entry_forwards_gui_focus(self):
        entry = {"Flags": 0, "Flags2": 0, "GuiFocus": 9}
        salty.dashboard_entry("CMDR Test", False, entry)
        self.assertTrue(salty._in_scanner)
        self.assertTrue(salty._scanner_hidden)


if __name__ == "__main__":
    unittest.main()