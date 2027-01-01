"""Built-in self-updater for the Salty EDMC plugin.

Checks Duceowen/Salty for a newer GitHub release, asks before installing, and
replaces files in whatever folder this plugin is running from. Network and
install failures never raise into the plugin.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import threading
import tkinter as tk
import urllib.request
import zipfile
from typing import Any, Callable
from urllib.parse import urlparse

GITHUB_REPO = "Duceowen/Salty"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
USER_AGENT = "Salty-EDMC-plugin"
CHECK_TIMEOUT = 10
DOWNLOAD_TIMEOUT = 60
MAX_ZIP_BYTES = 20 * 1024 * 1024
BACKUP_PREFIX = ".salty-update-backup-"

# Files that belong to the user, not the release. Never overwrite or delete them.
USER_DATA_NAMES = frozenset(
    {
        "SaltyChat.log",
    }
)
USER_DATA_SUFFIXES = (".log",)

logger = logging.getLogger("EDMarketConnector.Salty.updater")

_check_started = False
_check_lock = threading.Lock()


def plugin_folder() -> str:
    """The folder this plugin is running from, whatever it is named."""
    return os.path.dirname(os.path.abspath(__file__))


def normalize_version(value: Any) -> str:
    """Strip a leading v/V and surrounding space from a version or tag."""
    text = str(value or "").strip()
    if text[:1] in ("v", "V"):
        text = text[1:].strip()
    return text


def version_tuple(value: Any) -> tuple[int, ...]:
    """Numeric parts of a version, so 1.10.0 compares above 1.9.0."""
    parts = re.findall(r"\d+", normalize_version(value))
    return tuple(int(part) for part in parts)


def is_newer(remote: Any, installed: Any) -> bool:
    """True when remote is a strictly newer version than installed."""
    remote_key = version_tuple(remote)
    installed_key = version_tuple(installed)
    if not remote_key or not installed_key:
        return False
    return remote_key > installed_key


def pick_download_url(release: dict[str, Any]) -> str | None:
    """Return the release zip's browser_download_url, or None."""
    assets = release.get("assets") or []
    zips: list[tuple[str, str]] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "").strip()
        if name.lower().endswith(".zip") and url:
            zips.append((name, url))
    if not zips:
        return None
    for name, url in zips:
        if name == "Salty.zip":
            return url
    for name, url in zips:
        lowered = name.lower()
        if lowered.startswith("salty-") and lowered.endswith(".zip"):
            return url
    return zips[0][1]


def plain_notes(body: str) -> str:
    """Release notes as plain text, without pictures or the install steps."""
    lines: list[str] = []
    skipping = False
    for line in (body or "").splitlines():
        heading = re.match(r"#+\s+(.+?)\s*#*$", line)
        if heading:
            skipping = heading.group(1).lower().startswith("install")
            line = heading.group(1)
        if skipping:
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"^(\s*)[-*]\s+", r"\1• ", line)
        lines.append(re.sub(r"\*\*|`", "", line).rstrip())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text


def is_user_data(relative_path: str) -> bool:
    """True when a path is user data that an update must leave alone."""
    name = os.path.basename(relative_path.replace("\\", "/"))
    if name in USER_DATA_NAMES:
        return True
    lowered = name.lower()
    return any(lowered.endswith(suffix) for suffix in USER_DATA_SUFFIXES)


def _http_get(url: str, timeout: float, accept: str | None = None) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_latest_release(getter: Callable[..., bytes] | None = None) -> dict[str, Any]:
    """Download and parse the latest GitHub release. Raises on failure."""
    get = getter or _http_get
    raw = get(LATEST_RELEASE_URL, CHECK_TIMEOUT, "application/vnd.github+json")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("GitHub release payload is not an object")
    return payload


class Update:
    """A release newer than the installed version."""

    def __init__(
        self,
        version: str,
        notes: str,
        download_url: str,
        plugin_dir: str,
        getter: Callable[..., bytes] | None = None,
    ) -> None:
        self.version = version
        self.notes = notes
        self.download_url = download_url
        self.plugin_dir = plugin_dir
        self._getter = getter

    def install(self) -> None:
        """Download the release zip and install it over the plugin folder."""
        install_from_url(
            self.download_url,
            self.plugin_dir,
            getter=self._getter,
        )


def find_update(
    installed_version: str,
    plugin_dir: str | None = None,
    getter: Callable[..., bytes] | None = None,
) -> Update | None:
    """Return an Update if GitHub has a newer release, else None.

    Network errors, rate limits and malformed payloads return None.
    """
    plugin_dir = plugin_dir or plugin_folder()
    try:
        release = fetch_latest_release(getter)
        if release.get("draft") or release.get("prerelease"):
            return None
        version = normalize_version(release.get("tag_name") or release.get("name") or "")
        if not is_newer(version, installed_version):
            return None
        download_url = pick_download_url(release)
        if not download_url:
            logger.debug("Salty update %s has no zip asset", version)
            return None
        notes = plain_notes(str(release.get("body") or ""))
        return Update(version, notes, download_url, plugin_dir, getter=getter)
    except Exception as exc:
        logger.debug("Salty update check failed: %s", exc)
        return None


def _safe_join(plugin_dir: str, relative: str) -> str:
    """Join relative onto plugin_dir, rejecting path traversal."""
    relative = relative.replace("\\", "/").lstrip("/")
    if not relative or relative.endswith("/"):
        raise ValueError(f"invalid archive path: {relative!r}")
    parts = [part for part in relative.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise ValueError(f"archive path escapes the plugin folder: {relative!r}")
    dest = os.path.abspath(os.path.join(plugin_dir, *parts))
    root = os.path.abspath(plugin_dir)
    if dest != root and not dest.startswith(root + os.sep):
        raise ValueError(f"archive path escapes the plugin folder: {relative!r}")
    return dest


def archive_prefix(names: list[str]) -> str:
    """Return the single top-level folder to strip, or '' if files sit at the root."""
    files = []
    for name in names:
        cleaned = name.replace("\\", "/").lstrip("/")
        if not cleaned or cleaned.endswith("/"):
            continue
        files.append(cleaned)
    if not files:
        return ""
    tops = {path.split("/", 1)[0] for path in files}
    if len(tops) != 1:
        return ""
    top = next(iter(tops))
    if all("/" in path for path in files):
        return top + "/"
    return ""


def validate_archive(zip_path: str) -> str:
    """Check that zip_path is a Salty release zip. Return the prefix to strip."""
    if not zipfile.is_zipfile(zip_path):
        raise ValueError("downloaded file is not a zip archive")
    with zipfile.ZipFile(zip_path) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise ValueError(f"corrupt zip member: {bad}")
        names = archive.namelist()
        prefix = archive_prefix(names)
        found_load = False
        for name in names:
            cleaned = name.replace("\\", "/").lstrip("/")
            if not cleaned or cleaned.endswith("/"):
                continue
            relative = cleaned[len(prefix) :] if prefix and cleaned.startswith(prefix) else cleaned
            if not relative or relative.endswith("/"):
                continue
            _safe_join("/plugin", relative)
            if relative == "load.py":
                found_load = True
        if not found_load:
            raise ValueError("release zip does not contain load.py")
        return prefix


def _copy_tree(source: str, dest: str) -> None:
    os.makedirs(dest, exist_ok=True)
    for root, dirs, files in os.walk(source):
        rel = os.path.relpath(root, source)
        target_root = dest if rel == "." else os.path.join(dest, rel)
        os.makedirs(target_root, exist_ok=True)
        for directory in dirs:
            os.makedirs(os.path.join(target_root, directory), exist_ok=True)
        for filename in files:
            shutil.copy2(os.path.join(root, filename), os.path.join(target_root, filename))


def _list_files(folder: str) -> set[str]:
    found: set[str] = set()
    for root, _dirs, files in os.walk(folder):
        for filename in files:
            path = os.path.join(root, filename)
            found.add(os.path.relpath(path, folder).replace("\\", "/"))
    return found


def _restore_backup(plugin_dir: str, backup_dir: str) -> None:
    """Put the plugin folder back to the backup, keeping user data."""
    before = _list_files(backup_dir)
    after = _list_files(plugin_dir)
    for relative in after - before:
        if is_user_data(relative):
            continue
        path = os.path.join(plugin_dir, *relative.split("/"))
        try:
            os.remove(path)
        except OSError:
            logger.debug("Could not remove leftover update file %s", path)
    _copy_tree(backup_dir, plugin_dir)


def _restore_user_data(plugin_dir: str, backup_dir: str) -> None:
    for relative in _list_files(backup_dir):
        if not is_user_data(relative):
            continue
        source = os.path.join(backup_dir, *relative.split("/"))
        dest = os.path.join(plugin_dir, *relative.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(source, dest)


def extract_release(zip_path: str, plugin_dir: str) -> None:
    """Extract a validated release zip into plugin_dir, stripping a top-level folder."""
    prefix = validate_archive(zip_path)
    os.makedirs(plugin_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            cleaned = info.filename.replace("\\", "/").lstrip("/")
            if not cleaned or cleaned.endswith("/"):
                continue
            relative = cleaned[len(prefix) :] if prefix and cleaned.startswith(prefix) else cleaned
            if not relative or relative.endswith("/"):
                continue
            if is_user_data(relative):
                continue
            dest = _safe_join(plugin_dir, relative)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with archive.open(info) as source, open(dest, "wb") as out:
                shutil.copyfileobj(source, out)


def install_from_zip(zip_path: str, plugin_dir: str) -> None:
    """Install a local release zip over plugin_dir, with backup and rollback."""
    plugin_dir = os.path.abspath(plugin_dir)
    if not os.path.isdir(plugin_dir):
        raise ValueError(f"plugin folder does not exist: {plugin_dir}")
    validate_archive(zip_path)

    parent = os.path.dirname(plugin_dir)
    backup_dir = tempfile.mkdtemp(prefix=BACKUP_PREFIX, dir=parent)
    try:
        _copy_tree(plugin_dir, backup_dir)
        try:
            extract_release(zip_path, plugin_dir)
            _restore_user_data(plugin_dir, backup_dir)
            load_py = os.path.join(plugin_dir, "load.py")
            if not os.path.isfile(load_py):
                raise ValueError("update finished without load.py")
        except Exception:
            try:
                _restore_backup(plugin_dir, backup_dir)
            except Exception:
                logger.exception("Salty update rollback failed")
            raise
    finally:
        shutil.rmtree(backup_dir, ignore_errors=True)


def _download_zip(url: str, dest: str, getter: Callable[..., bytes] | None = None) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http"):
        raise ValueError(f"refusing download URL: {url}")
    get = getter or _http_get
    data = get(url, DOWNLOAD_TIMEOUT, "application/octet-stream")
    if not data:
        raise ValueError("empty download")
    if len(data) > MAX_ZIP_BYTES:
        raise ValueError("release zip is larger than expected")
    with open(dest, "wb") as handle:
        handle.write(data)


def install_from_url(
    url: str,
    plugin_dir: str,
    getter: Callable[..., bytes] | None = None,
) -> None:
    """Download a release zip and install it over plugin_dir."""
    fd, zip_path = tempfile.mkstemp(prefix="salty-update-", suffix=".zip")
    os.close(fd)
    try:
        _download_zip(url, zip_path, getter=getter)
        install_from_zip(zip_path, plugin_dir)
    finally:
        try:
            os.remove(zip_path)
        except OSError:
            pass


def _widget_alive(widget: tk.Misc | None) -> bool:
    if widget is None:
        return False
    try:
        return bool(widget.winfo_exists())
    except Exception:
        return False


def _app_root(widget: tk.Misc | None) -> tk.Misc | None:
    for candidate in (widget, getattr(tk, "_default_root", None)):
        if candidate is None:
            continue
        try:
            root = candidate._root()
        except Exception:
            root = None
        if root is not None:
            return root
    return None


def _window_is_topmost(window: tk.Misc | None) -> bool:
    if not _widget_alive(window):
        return False
    try:
        return bool(int(window.wm_attributes("-topmost")))
    except Exception:
        return False


def _iter_app_toplevels(widget: tk.Misc | None) -> list[tk.Misc]:
    root = _app_root(widget)
    found: list[tk.Misc] = []
    if root is None:
        return found
    stack: list[tk.Misc] = [root]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        ident = id(current)
        if ident in seen:
            continue
        seen.add(ident)
        try:
            if current is root or isinstance(current, tk.Toplevel):
                found.append(current)
            stack.extend(current.winfo_children())
        except Exception:
            continue
    return found


def _app_has_topmost(widget: tk.Misc | None) -> bool:
    for window in _iter_app_toplevels(widget):
        try:
            if window.winfo_viewable() and _window_is_topmost(window):
                return True
        except Exception:
            continue
    return False


def _prompt_owner(parent: tk.Misc) -> tk.Misc:
    """Pick the window the update prompt should sit in front of."""
    root = _app_root(parent) or parent.winfo_toplevel()
    try:
        focused = root.focus_get()
    except Exception:
        focused = None
    if focused is not None:
        try:
            top = focused.winfo_toplevel()
            if top.winfo_viewable():
                return top
        except Exception:
            pass
    topmost: tk.Misc | None = None
    for window in _iter_app_toplevels(parent):
        try:
            if window.winfo_viewable() and _window_is_topmost(window):
                topmost = window
        except Exception:
            continue
    return topmost or root


def _raise_prompt(dialog: tk.Toplevel, parent: tk.Misc) -> None:
    """Keep an updater window in front of EDMC, Salty, and always-on-top windows."""
    owner = _prompt_owner(parent)
    try:
        dialog.transient(owner)
    except Exception:
        pass
    inherit_topmost = _window_is_topmost(owner) or _app_has_topmost(parent)
    if inherit_topmost:
        try:
            dialog.wm_attributes("-topmost", True)
        except Exception:
            pass
    try:
        dialog.deiconify()
        dialog.lift()
    except Exception:
        pass

    def _keep_in_front(_event: tk.Event | None = None) -> None:
        if not _widget_alive(dialog):
            return
        try:
            if inherit_topmost or _window_is_topmost(owner) or _app_has_topmost(parent):
                dialog.wm_attributes("-topmost", True)
            dialog.lift()
        except Exception:
            pass

    owner_bind = None
    try:
        dialog.bind("<Map>", _keep_in_front, add="+")
        dialog.bind("<FocusIn>", _keep_in_front, add="+")
        owner_bind = owner.bind("<FocusIn>", _keep_in_front, add="+")
    except Exception:
        owner_bind = None

    def _drop_owner_bind(event: tk.Event) -> None:
        if event.widget is not dialog or not owner_bind:
            return
        try:
            owner.unbind("<FocusIn>", owner_bind)
        except Exception:
            pass

    try:
        dialog.bind("<Destroy>", _drop_owner_bind, add="+")
    except Exception:
        pass
    _keep_in_front()


def _run_on_ui(widget: tk.Misc, callback: Callable[[], None]) -> None:
    try:
        widget.after(0, callback)
    except Exception:
        logger.debug("Salty updater could not reach the Tk thread", exc_info=True)


def _ask_install(parent: tk.Misc, update: Update) -> bool:
    """Show release notes and ask whether to install. Declining is harmless."""
    result = {"value": False}
    try:
        dialog = tk.Toplevel(parent.winfo_toplevel())
    except Exception:
        return False

    dialog.title("Salty")
    dialog.resizable(True, True)

    header = tk.Label(
        dialog,
        text=(
            f"New Salty update available! ({update.version})\n"
            "If you choose to install it, EDMC will close so the new files can load."
        ),
        justify="left",
        anchor="w",
        padx=16,
        pady=12,
    )
    header.pack(fill="x")

    notes = update.notes or "No release notes were published for this version."
    text = tk.Text(dialog, wrap="word", height=16, width=64, padx=8, pady=8)
    text.insert("1.0", notes)
    text.configure(state="disabled")
    text.pack(fill="both", expand=True, padx=12)

    prompt = tk.Label(dialog, text="Install?", padx=16, pady=8, anchor="w")
    prompt.pack(fill="x")

    buttons = tk.Frame(dialog)
    buttons.pack(fill="x", padx=12, pady=(0, 12))

    def _close(value: bool) -> None:
        result["value"] = value
        try:
            dialog.destroy()
        except Exception:
            pass

    tk.Button(buttons, text="Not now", width=10, command=lambda: _close(False)).pack(
        side="right", padx=(8, 0)
    )
    tk.Button(buttons, text="Install", width=10, command=lambda: _close(True)).pack(side="right")
    dialog.protocol("WM_DELETE_WINDOW", lambda: _close(False))
    dialog.bind("<Escape>", lambda _event: _close(False))

    try:
        dialog.update_idletasks()
        _raise_prompt(dialog, parent)
        dialog.wait_window()
    except Exception:
        return False
    return bool(result["value"])


def _show_message(parent: tk.Misc, message: str) -> None:
    try:
        dialog = tk.Toplevel(parent.winfo_toplevel())
    except Exception:
        return
    dialog.title("Salty")
    dialog.resizable(False, False)
    tk.Label(dialog, text=message, padx=24, pady=16, justify="left").pack()
    done = tk.Button(dialog, text="OK", width=10, command=dialog.destroy)
    done.pack(pady=(0, 12))
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    try:
        _raise_prompt(dialog, parent)
        dialog.wait_window()
    except Exception:
        pass


def _offer(parent: tk.Misc, update: Update) -> None:
    if not _widget_alive(parent):
        return
    if not _ask_install(parent, update):
        return

    waiting = None
    try:
        waiting = tk.Toplevel(parent.winfo_toplevel())
        waiting.title("Salty")
        waiting.resizable(False, False)
        tk.Label(
            waiting,
            text="Downloading and installing update, please wait…",
            padx=24,
            pady=16,
        ).pack()
        waiting.update_idletasks()
        _raise_prompt(waiting, parent)
    except Exception:
        waiting = None

    def _installed(error: BaseException | None) -> None:
        if waiting is not None:
            try:
                waiting.destroy()
            except Exception:
                pass
        if not _widget_alive(parent):
            return
        if error is not None:
            logger.debug("Salty update failed: %s", error)
            _show_message(parent, "Update failed. The previous Salty files were left in place.")
            return
        _show_message(parent, "Update installed. EDMC will now close.")
        try:
            parent.winfo_toplevel().event_generate("<<Quit>>")
        except Exception:
            logger.debug("Salty updater could not ask EDMC to quit", exc_info=True)

    def _worker() -> None:
        error: BaseException | None = None
        try:
            update.install()
        except Exception as exc:
            error = exc
        _run_on_ui(parent, lambda: _installed(error))

    threading.Thread(target=_worker, name="SaltyUpdateInstall", daemon=True).start()


def check_for_update(
    parent: tk.Misc,
    installed_version: str,
    plugin_dir: str | None = None,
    getter: Callable[..., bytes] | None = None,
) -> None:
    """Start a background update check. Failures stay silent."""
    global _check_started
    with _check_lock:
        if _check_started:
            return
        _check_started = True

    plugin_dir = plugin_dir or plugin_folder()

    def _worker() -> None:
        update = None
        try:
            update = find_update(installed_version, plugin_dir, getter=getter)
        except Exception as exc:
            logger.debug("Salty update check failed: %s", exc)
            update = None

        def _done() -> None:
            if update is None or not _widget_alive(parent):
                return
            try:
                _offer(parent, update)
            except Exception:
                logger.debug("Salty update prompt failed", exc_info=True)

        _run_on_ui(parent, _done)

    try:
        threading.Thread(target=_worker, name="SaltyUpdateCheck", daemon=True).start()
    except Exception:
        logger.debug("Salty update check thread failed to start", exc_info=True)


def reset_check_for_tests() -> None:
    """Allow another check_for_update call. Tests only."""
    global _check_started
    with _check_lock:
        _check_started = False
