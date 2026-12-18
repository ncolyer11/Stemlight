import json
import os
import sys
from pathlib import Path

from src.core.constants import FOLIAGE_COLLECTION_EFFIC, OPTIMAL_TOL_ANNEAL


def _fallback_preferences_path() -> Path:
    """Return the fallback per-user preferences file path in the home directory."""
    return Path.home() / ".stemlight_prefs.json"


def _preferences_path() -> Path:
    """Return the cross-session JSON preferences file path for the current OS."""
    try:
        if os.name == "nt" or sys.platform.startswith("win"):
            appdata = os.environ.get("APPDATA", "").strip()
            if appdata:
                return Path(appdata) / "Stemlight" / "preferences.json"
            return Path.home() / "AppData" / "Roaming" / "Stemlight" / "preferences.json"

        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        config_dir = Path(xdg_cfg) if xdg_cfg else (Path.home() / ".config")
        primary = config_dir / "Stemlight" / "preferences.json"
        fallback = _fallback_preferences_path()
        if (config_dir.exists() and not config_dir.is_dir()) or (
            fallback.exists() and not primary.exists()
        ):
            return fallback
        return primary
    except Exception:
        return Path(".stemlight_prefs.json")


_PREF_LISTENERS: list = []


def subscribe_preference_changes(callback) -> None:
    """Register an in-process listener invoked as callback(key, value) on save_preference."""
    if callable(callback) and callback not in _PREF_LISTENERS:
        _PREF_LISTENERS.append(callback)


def unsubscribe_preference_changes(callback) -> None:
    """Unregister a previously subscribed preference-change listener."""
    try:
        _PREF_LISTENERS.remove(callback)
    except ValueError:
        pass


def load_preferences() -> dict:
    """Load persisted user preferences from JSON, returning {} on error."""
    try:
        path = _preferences_path()
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return dict(data) if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_preference(key: str, default=None):
    """Return a persisted preference value for *key*, or *default* if absent."""
    return load_preferences().get(key, default)


def save_preference(key: str, value) -> dict:
    """Persist *key* = *value* atomically to JSON and notify live listeners."""
    prefs = load_preferences()
    prefs[key] = value
    try:
        payload = json.dumps(prefs, indent=2, sort_keys=True)
    except Exception:
        return prefs

    candidates = []
    try:
        primary = _preferences_path()
        candidates.append(primary)
        fallback = _fallback_preferences_path()
        if fallback not in candidates:
            candidates.append(fallback)
    except Exception:
        pass

    for path in candidates:
        tmp_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, path)
            break
        except Exception:
            try:  # (on Windows os.replace fails while another program has the file open)
                if tmp_path is not None:
                    tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            try:
                path.write_text(payload, encoding="utf-8")
                break
            except Exception:
                continue

    for listener in list(_PREF_LISTENERS):
        try:
            listener(key, value)
        except Exception:
            pass
    return prefs


def get_default_schematics_dir():
    """Return the user's .minecraft/schematics folder if it exists, else current working directory."""
    home = os.path.expanduser("~")
    candidates = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        mc_win = os.path.join(appdata, ".minecraft")
        candidates.extend([os.path.join(mc_win, "schematics"), mc_win])
    elif sys.platform == "darwin":
        mc_mac = os.path.join(home, "Library", "Application Support", "minecraft")
        candidates.extend([os.path.join(mc_mac, "schematics"), mc_mac])
    mc_home = os.path.join(home, ".minecraft")
    candidates.extend([os.path.join(mc_home, "schematics"), mc_home])
    for path in candidates:
        try:
            if path and os.path.isdir(path):
                return path
        except Exception:
            pass
    return os.getcwd()


def resource_path(relative_path):
    """Get absolute path to resource, works for dev (any CWD) and PyInstaller bundles."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir is not None:
        return os.path.join(bundle_dir, relative_path)

    cwd_candidate = os.path.abspath(relative_path)
    if os.path.exists(cwd_candidate):
        return cwd_candidate

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(repo_root, relative_path)


FOLIAGE_COLLECTION_PREF = "foliage_collection_percent"
_foliage_collection_effic = None  # cached 0..1 value; worker processes load it from the preferences


def _clamp_fraction_from_percent(percent) -> float:
    try:
        value = float(percent)
    except (TypeError, ValueError):
        return FOLIAGE_COLLECTION_EFFIC
    if value != value:  # NaN
        return FOLIAGE_COLLECTION_EFFIC
    return max(0.0, min(100.0, value)) / 100.0


def get_foliage_collection_effic() -> float:
    """Fraction (0..1) of excess foliage that gets collected and composted into bone meal."""
    global _foliage_collection_effic
    if _foliage_collection_effic is None:
        _foliage_collection_effic = _clamp_fraction_from_percent(
            get_preference(FOLIAGE_COLLECTION_PREF, FOLIAGE_COLLECTION_EFFIC * 100.0)
        )
    return _foliage_collection_effic


def set_foliage_collection_effic(percent) -> float:
    """Set and persist the collected foliage percentage (0..100); returns the new fraction."""
    global _foliage_collection_effic
    _foliage_collection_effic = _clamp_fraction_from_percent(percent)
    save_preference(FOLIAGE_COLLECTION_PREF, round(_foliage_collection_effic * 100.0, 4))
    return _foliage_collection_effic


NET_BM_USE_LINEAR_PREF = "net_bm_use_linear"
_net_bm_use_linear = None  # cached bool; worker processes load it from preferences / parent


def get_net_bm_use_linear() -> bool:
    """Whether Net Bone Meal constraints use the linear AVG_WARTS model instead of the 3D heatmap."""
    global _net_bm_use_linear
    if _net_bm_use_linear is None:
        _net_bm_use_linear = bool(get_preference(NET_BM_USE_LINEAR_PREF, False))
    return _net_bm_use_linear


def set_net_bm_use_linear(use_linear: bool) -> bool:
    """Set and persist whether Net Bone Meal constraints use linear wart blocks (False = exact 3D heatmap)."""
    global _net_bm_use_linear
    _net_bm_use_linear = bool(use_linear)
    save_preference(NET_BM_USE_LINEAR_PREF, _net_bm_use_linear)
    return _net_bm_use_linear


# Overrides the default outputs folder (used by the tests)
OUTPUTS_ROOT = None


def outputs_dir(*parts):
    """Folder for generated files: outputs/ in the repo, or beside the executable in a built app."""
    if OUTPUTS_ROOT is not None:
        root = str(OUTPUTS_ROOT)
    elif getattr(sys, "frozen", False):
        root = os.path.join(os.path.dirname(sys.executable), "outputs")
    else:
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outputs")
    path = os.path.join(root, *parts)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return os.getcwd()
    return path


ALT_LAYOUT_TOLERANCE_PREF = "alt_layout_tolerance_pct"
ALT_LAYOUT_TOLERANCES_PCT = (0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0)


def get_alt_layout_tolerance_pct() -> float:
    """How close to the best (in percent) a Simulated Annealing layout must score to be listed as an alternative."""
    try:
        pct = float(get_preference(ALT_LAYOUT_TOLERANCE_PREF, OPTIMAL_TOL_ANNEAL * 100.0))
    except (TypeError, ValueError):
        return OPTIMAL_TOL_ANNEAL * 100.0
    return pct if 0.0 < pct <= 5.0 else OPTIMAL_TOL_ANNEAL * 100.0


def get_alt_layout_tolerance() -> float:
    """``get_alt_layout_tolerance_pct`` as a fraction."""
    return get_alt_layout_tolerance_pct() / 100.0
