"""Links to Stemlight's releases on GitHub, and the check for a newer one."""
import http.client
import json
import re
import threading
import urllib.request
from typing import Optional

REPOSITORY = "ncolyer11/Stemlight"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"
_API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases"
_TIMEOUT_SECONDS = 4


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"User-Agent": "Stemlight", "Accept": "application/vnd.github+json"})


def parse_version(tag: str) -> Optional[tuple]:
    """(major, minor, patch) of a full release such as "v1.2.0", or None for anything else.

    Tags with a suffix ("v1.1.12-beta") are never offered as updates.
    """
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag).strip())
    return tuple(map(int, match.groups())) if match else None


def newer_release(current: str) -> Optional[str]:
    """The tag of the highest full release above `current`, or None if there isn't one or GitHub can't be asked.

    A pre-release such as "v1.0.0-rc1" counts as just below its full release.
    Betas are told apart by their tag, as they may not be marked as pre-releases on GitHub.
    Blocks on the network, so don't call this on the UI thread.
    """
    try:
        with urllib.request.urlopen(_request(f"{_API_URL}?per_page=100"), timeout=_TIMEOUT_SECONDS) as response:
            found = json.load(response)
        number, suffix, _ = current.partition("-")
        newest, best = None, parse_version(number)
        if best and suffix:
            best = (*best[:2], best[2] - 0.5)
        for release in found:
            if release.get("draft") or release.get("prerelease"):
                continue
            number = parse_version(release.get("tag_name"))
            if number and best and number > best:
                newest, best = release["tag_name"], number
        return newest
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        return None  # offline, rate limited, or an unexpected reply: just don't offer an update


def tag_page_url(tag: str) -> str:
    return f"{RELEASES_URL}/tag/{tag}"


def _in_background(widget, work, then) -> None:
    """Run `work()` on a thread, then hand its result to `then` on the UI thread."""
    found = []
    worker = threading.Thread(target=lambda: found.append(work()), daemon=True)
    worker.start()

    def _poll():
        try:
            if worker.is_alive():
                widget.after(50, _poll)
            else:
                then(found[0] if found else None)
        except Exception:  # (tk.TclError) the window was closed while the check ran
            pass

    widget.after(50, _poll)


def check_for_update(current: str, widget, on_newer) -> None:
    """Look for a newer release in the background, calling `on_newer(tag)` only if there is one."""
    _in_background(widget, lambda: newer_release(current), lambda tag: tag and on_newer(tag))


def release_page_url(version: str) -> str:
    """The release page for exactly this version, or the list of releases if there isn't one.

    The version has to match the release's tag name exactly (e.g. "v1.2.0" or "v1.2.0-beta").
    Asks GitHub whether the release exists, so don't call this on the UI thread.
    """
    tag = version.strip()
    try:
        with urllib.request.urlopen(_request(f"{_API_URL}/tags/{tag}"), timeout=_TIMEOUT_SECONDS):
            return tag_page_url(tag)
    except (OSError, ValueError, http.client.HTTPException):  # no such release, offline, or rate limited
        return RELEASES_URL


def open_release_page(version: str, widget, open_url) -> None:
    """Look up the release page in the background, then open it with `open_url(url, widget)`."""
    _in_background(widget, lambda: release_page_url(version),
                   lambda url: open_url(url or RELEASES_URL, widget))
