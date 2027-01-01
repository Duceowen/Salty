"""Self-updater checks for the Salty EDMC plugin.

These tests do not need GitHub. They cover version compare, zip layout,
user-data preservation, rollback, and a silent failed check.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import tkinter as tk
import zipfile

if sys.version_info < (3, 10):
    sys.exit("test_updater.py needs Python 3.10+")

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import salty_updater as updater  # noqa: E402


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _write_zip(path: str, members: dict[str, bytes]) -> None:
    with open(path, "wb") as handle:
        handle.write(_zip_bytes(members))


def test_version_compare() -> None:
    assert updater.normalize_version("v1.3.1") == "1.3.1"
    assert updater.normalize_version("V1.3.1") == "1.3.1"
    assert updater.normalize_version(" 1.3.1 ") == "1.3.1"
    assert updater.is_newer("v1.4.0", "1.3.1")
    assert updater.is_newer("1.10.0", "1.9.9")
    assert not updater.is_newer("v1.3.1", "1.3.1")
    assert not updater.is_newer("1.3.1", "v1.4.0")
    assert not updater.is_newer("", "1.3.1")
    assert not updater.is_newer("not-a-version", "1.3.1")
    print("version compare OK")


def test_repo_and_asset_url() -> None:
    assert updater.GITHUB_REPO == "Duceowen/Salty"
    assert "Duceowen/Salty" in updater.LATEST_RELEASE_URL
    assert "Xjph" not in updater.LATEST_RELEASE_URL
    assert "ObservatoryCore" not in updater.LATEST_RELEASE_URL

    release = {
        "assets": [
            {
                "name": "notes.txt",
                "browser_download_url": "https://example.invalid/notes.txt",
            },
            {
                "name": "Salty-1.4.0.zip",
                "browser_download_url": "https://github.com/Duceowen/Salty/releases/download/v1.4.0/Salty-1.4.0.zip",
            },
            {
                "name": "Salty.zip",
                "browser_download_url": "https://github.com/Duceowen/Salty/releases/download/v1.4.0/Salty.zip",
            },
        ]
    }
    assert (
        updater.pick_download_url(release)
        == "https://github.com/Duceowen/Salty/releases/download/v1.4.0/Salty.zip"
    )
    rebuilt = "https://github.com/Duceowen/Salty/releases/download/1.4.0/Salty.zip"
    assert updater.pick_download_url(release) != rebuilt
    print("repo and asset URL OK")


def test_find_update_uses_release_payload() -> None:
    payload = {
        "tag_name": "v1.4.0",
        "name": "1.4.0",
        "draft": False,
        "prerelease": False,
        "body": "## Install\n\nDo not show this.\n\n## What's new\n\n- Hello\n",
        "assets": [
            {
                "name": "Salty.zip",
                "browser_download_url": "https://cdn.example/Salty.zip",
            }
        ],
    }

    def getter(url, timeout, accept=None):
        assert url == updater.LATEST_RELEASE_URL
        return json.dumps(payload).encode("utf-8")

    update = updater.find_update("1.3.1", "/tmp/salty", getter=getter)
    assert update is not None
    assert update.version == "1.4.0"
    assert update.download_url == "https://cdn.example/Salty.zip"
    assert "Do not show this" not in update.notes
    assert "Hello" in update.notes

    same = updater.find_update("1.4.0", "/tmp/salty", getter=getter)
    assert same is None
    print("find_update payload OK")


def test_find_update_silent_on_failure() -> None:
    def boom(url, timeout, accept=None):
        raise OSError("offline")

    assert updater.find_update("1.3.1", "/tmp/salty", getter=boom) is None

    def rate_limited(url, timeout, accept=None):
        raise OSError("HTTP Error 403: rate limit")

    assert updater.find_update("1.3.1", "/tmp/salty", getter=rate_limited) is None
    print("silent check failure OK")


def test_extract_strips_top_level_folder() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "Salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("old")
        zip_path = os.path.join(tmp, "Salty.zip")
        _write_zip(
            zip_path,
            {
                "salty/load.py": b"new-load",
                "salty/salty_updater.py": b"updater",
                "salty/README.md": b"readme",
            },
        )
        updater.install_from_zip(zip_path, plugin_dir)
        assert os.path.isfile(os.path.join(plugin_dir, "load.py"))
        assert not os.path.exists(os.path.join(plugin_dir, "salty", "load.py"))
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "new-load"
        with open(os.path.join(plugin_dir, "salty_updater.py"), encoding="utf-8") as handle:
            assert handle.read() == "updater"
    print("strip top-level folder OK")


def test_megapack_folder_name() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("old")
        zip_path = os.path.join(tmp, "Salty.zip")
        _write_zip(zip_path, {"salty/load.py": b"megapack-new"})
        updater.install_from_zip(zip_path, plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "megapack-new"
        assert os.path.basename(plugin_dir) == "salty"
    print("megapack folder name OK")


def test_keeps_user_data_and_extra_files() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        log_path = os.path.join(plugin_dir, "SaltyChat.log")
        extra_path = os.path.join(plugin_dir, "notes-from-user.txt")
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("old")
        with open(log_path, "w", encoding="utf-8") as handle:
            handle.write("keep-this-chat")
        with open(extra_path, "w", encoding="utf-8") as handle:
            handle.write("user-notes")
        zip_path = os.path.join(tmp, "Salty.zip")
        _write_zip(
            zip_path,
            {
                "salty/load.py": b"new",
                "salty/SaltyChat.log": b"from-zip-should-not-land",
            },
        )
        updater.install_from_zip(zip_path, plugin_dir)
        with open(log_path, encoding="utf-8") as handle:
            assert handle.read() == "keep-this-chat"
        with open(extra_path, encoding="utf-8") as handle:
            assert handle.read() == "user-notes"
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "new"
    print("user data preserved OK")


def test_invalid_zip_leaves_files() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("original")
        with open(os.path.join(plugin_dir, "SaltyChat.log"), "w", encoding="utf-8") as handle:
            handle.write("chat")
        zip_path = os.path.join(tmp, "bad.zip")
        _write_zip(zip_path, {"salty/README.md": b"no load.py here"})
        try:
            updater.install_from_zip(zip_path, plugin_dir)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid zip should fail")
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "original"
        with open(os.path.join(plugin_dir, "SaltyChat.log"), encoding="utf-8") as handle:
            assert handle.read() == "chat"
        leftovers = [
            name
            for name in os.listdir(tmp)
            if name.startswith(updater.BACKUP_PREFIX)
        ]
        assert leftovers == []
    print("invalid zip leaves files OK")


def test_rollback_on_failure() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("original")
        with open(os.path.join(plugin_dir, "salty_look.py"), "w", encoding="utf-8") as handle:
            handle.write("look-original")
        zip_path = os.path.join(tmp, "Salty.zip")
        _write_zip(
            zip_path,
            {
                "salty/load.py": b"new",
                "salty/salty_look.py": b"look-new",
            },
        )
        original_extract = updater.extract_release

        def boom(path, dest):
            original_extract(path, dest)
            raise RuntimeError("disk full")

        updater.extract_release = boom
        try:
            try:
                updater.install_from_zip(zip_path, plugin_dir)
            except RuntimeError:
                pass
            else:
                raise AssertionError("extract failure should propagate")
        finally:
            updater.extract_release = original_extract
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "original"
        with open(os.path.join(plugin_dir, "salty_look.py"), encoding="utf-8") as handle:
            assert handle.read() == "look-original"
        leftovers = [
            name
            for name in os.listdir(tmp)
            if name.startswith(updater.BACKUP_PREFIX)
        ]
        assert leftovers == []
    print("rollback OK")


def test_rejects_path_traversal() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("original")
        zip_path = os.path.join(tmp, "evil.zip")
        _write_zip(
            zip_path,
            {
                "salty/load.py": b"new",
                "salty/../../outside.txt": b"nope",
            },
        )
        try:
            updater.install_from_zip(zip_path, plugin_dir)
        except ValueError:
            pass
        else:
            raise AssertionError("path traversal should fail")
        assert not os.path.exists(os.path.join(tmp, "outside.txt"))
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "original"
    print("path traversal rejected OK")


def test_root_level_zip() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_dir = os.path.join(tmp, "salty")
        os.makedirs(plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), "w", encoding="utf-8") as handle:
            handle.write("old")
        zip_path = os.path.join(tmp, "flat.zip")
        _write_zip(zip_path, {"load.py": b"flat-new", "README.md": b"flat"})
        updater.install_from_zip(zip_path, plugin_dir)
        with open(os.path.join(plugin_dir, "load.py"), encoding="utf-8") as handle:
            assert handle.read() == "flat-new"
    print("root-level zip OK")


def test_check_for_update_is_background_and_silent() -> None:
    updater.reset_check_for_tests()
    root = tk.Tk()
    root.withdraw()
    frame = tk.Frame(root)
    frame.pack()
    started = {"thread": None}

    def boom(url, timeout, accept=None):
        started["thread"] = threading.current_thread().name
        raise OSError("offline")

    updater.check_for_update(frame, "1.3.1", plugin_dir=str(REPO_ROOT), getter=boom)
    deadline = time.time() + 3
    while started["thread"] is None and time.time() < deadline:
        root.update()
        time.sleep(0.05)
    root.update()
    assert started["thread"] == "SaltyUpdateCheck"
    assert started["thread"] != threading.current_thread().name
    root.destroy()
    updater.reset_check_for_tests()
    print("background silent check OK")


def test_prompt_stays_in_front_of_topmost_window() -> None:
    updater.reset_check_for_tests()
    root = tk.Tk()
    root.geometry("640x400+40+40")
    root.title("E:D Market Connector")
    frame = tk.Frame(root)
    frame.pack()
    popout = tk.Toplevel(root)
    popout.title("Salty")
    popout.geometry("320x200+80+80")
    popout.wm_attributes("-topmost", True)
    popout.lift()
    root.update()

    class FakeUpdate:
        version = "9.9.9"
        notes = "notes"
        download_url = "https://example.invalid/Salty.zip"
        plugin_dir = str(REPO_ROOT)

        def install(self):
            raise AssertionError("prompt test should not install")

    seen = {}

    def _inspect() -> None:
        dialog = None
        for window in root.winfo_children():
            if isinstance(window, tk.Toplevel) and window is not popout and window.winfo_exists():
                dialog = window
                break
        try:
            assert dialog is not None, "updater prompt did not open"
            root.update()
            seen["transient"] = str(dialog.wm_transient())
            seen["owner_topmost"] = updater._window_is_topmost(popout)
            seen["needs_topmost"] = updater._app_has_topmost(root)
            dialog.destroy()
        except Exception as exc:
            seen["error"] = exc
            try:
                if dialog is not None:
                    dialog.destroy()
            except Exception:
                pass

    root.after(200, _inspect)
    updater._ask_install(frame, FakeUpdate())
    if seen.get("error"):
        raise seen["error"]
    assert seen.get("needs_topmost") is True
    assert seen.get("transient") in {str(popout), str(root)}
    root.destroy()
    updater.reset_check_for_tests()
    print("updater prompt stays in front OK")


def test_decline_does_not_install() -> None:
    updater.reset_check_for_tests()
    root = tk.Tk()
    root.withdraw()
    frame = tk.Frame(root)
    installed = {"called": False}

    class FakeUpdate:
        version = "9.9.9"
        notes = "notes"
        download_url = "https://example.invalid/Salty.zip"
        plugin_dir = str(REPO_ROOT)

        def install(self):
            installed["called"] = True

    original_ask = updater._ask_install
    updater._ask_install = lambda parent, update: False
    try:
        updater._offer(frame, FakeUpdate())
        root.update()
        assert installed["called"] is False
    finally:
        updater._ask_install = original_ask
        root.destroy()
        updater.reset_check_for_tests()
    print("decline is harmless OK")


def test_live_latest_release_if_online() -> None:
    try:
        release = updater.fetch_latest_release()
    except Exception as exc:
        print(f"live GitHub check skipped: {exc}")
        return
    tag = updater.normalize_version(release.get("tag_name"))
    assert tag, release.get("tag_name")
    url = updater.pick_download_url(release)
    assert url, "latest release has no zip browser_download_url"
    assert url.startswith("https://")
    assert "browser_download_url" not in url
    print(f"live latest release {tag} -> {url}")
    current = updater.find_update("1.4.0")
    if updater.is_newer(tag, "1.4.0"):
        assert current is not None
        assert current.download_url == url
    else:
        assert current is None


def main() -> None:
    test_version_compare()
    test_repo_and_asset_url()
    test_find_update_uses_release_payload()
    test_find_update_silent_on_failure()
    test_extract_strips_top_level_folder()
    test_megapack_folder_name()
    test_keeps_user_data_and_extra_files()
    test_invalid_zip_leaves_files()
    test_rollback_on_failure()
    test_rejects_path_traversal()
    test_root_level_zip()
    test_check_for_update_is_background_and_silent()
    test_prompt_stays_in_front_of_topmost_window()
    test_decline_does_not_install()
    test_live_latest_release_if_online()
    print("ALL UPDATER CHECKS PASS")


if __name__ == "__main__":
    main()
