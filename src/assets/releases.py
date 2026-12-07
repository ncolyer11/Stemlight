"""Links to Stemlight's releases on GitHub."""
import threading
import urllib.request

REPOSITORY = "ncolyer11/Stemlight"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"
_API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases"
_TIMEOUT_SECONDS = 4


def release_page_url(version: str) -> str:
    """The release page for exactly this version, or the list of releases if there isn't one.

    The version has to match the release's tag name exactly (e.g. "v1.2.0" or "v1.2.0-beta").
    Asks GitHub whether the release exists, so don't call this on the UI thread.
    """
    tag = version.strip()
    request = urllib.request.Request(f"{_API_URL}/tags/{tag}", headers={"User-Agent": "Stemlight"})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS):
            return f"{RELEASES_URL}/tag/{tag}"
    except (OSError, ValueError):  # no such release, offline, or rate limited
        return RELEASES_URL


def open_release_page(version: str, widget, open_url) -> None:
    """Look up the release page in the background, then open it with `open_url(url, widget)`."""
    found = []
    worker = threading.Thread(target=lambda: found.append(release_page_url(version)), daemon=True)
    worker.start()

    def _open_when_found():
        if worker.is_alive():
            widget.after(50, _open_when_found)
        else:
            open_url(found[0] if found else RELEASES_URL, widget)

    widget.after(50, _open_when_found)
