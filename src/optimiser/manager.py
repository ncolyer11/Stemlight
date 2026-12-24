"""Shared background optimisation coordinator for single-job concurrency and Main Menu tracking."""

from dataclasses import dataclass
import queue
import threading
import time
from typing import Any, Optional, Tuple

from src.core.constants import OPTIMISER_BNB

GPU_NOTICE_SEC = 3.0


def format_eta(seconds: float) -> str:
    """Format an estimated remaining time concisely for progress displays."""
    sec = max(0, int(round(seconds)))
    if sec >= 50 * 3600:
        return "≥ 50 hours left (too long!!)"
    if sec < 60:
        return f"~{sec}s left"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"~{mins}m {rem}s left"
    hrs, mins = divmod(mins, 60)
    return f"~{hrs}h {mins}m left"


@dataclass
class BackgroundOptimisationJob:
    """Tracks a running or recently finished optimisation task across view switches."""

    job_id: int
    session_key: str
    embedded: bool
    platform_label: str
    chosen_mode: str
    eval_nylium: int
    nylium_type: int
    include_cleared: bool
    cancel_event: threading.Event
    pause_event: threading.Event
    progress_queue: queue.Queue
    start_time: float
    active_run_time: int
    paused_total_sec: float = 0.0
    pause_started_at: Optional[float] = None
    is_paused: bool = False
    cancelling: bool = False
    status: str = "running"  # running | paused | completed | cancelled | error
    last_progress_item: Optional[tuple] = None
    last_pct: float = 0.0
    last_text: str = "Starting optimisation..."
    alt_active: bool = False
    alt_pct: float = 0.0
    alt_text: str = ""
    done_payload: Optional[tuple] = None
    worker_thread: Optional[threading.Thread] = None
    result_delivered: bool = False
    saved_state_applied: bool = False
    brute_force: bool = False  # Brute Force runs through the Branch-and-Bound pipeline
    live_feed: Any = None  # what the search is looking at, for the live view
    view_info: Optional[dict] = None
    trace: Any = None  # the scores gone through so far, for the live view's graph
    device: str = ""  # "GPU: <name>" or "CPU", only set by the research version
    gpu_notice: str = ""  # why an eligible search isn't on the GPU, shown for its first few seconds
    gpu_notice_until: Optional[float] = None
    ended_at: Optional[float] = None  # stops the clock, for a live view opened afterwards

    def active_elapsed_seconds(self) -> float:
        now = self.ended_at if self.ended_at is not None else time.monotonic()
        paused_extra = (now - self.pause_started_at) if self.pause_started_at is not None else 0.0
        return max(0.0, now - self.start_time - self.paused_total_sec - paused_extra)

    def format_progress_status(self, item: tuple) -> Tuple[float, str]:
        _, mode, checked, total, best_val, pruned = item
        pct = (100.0 * checked / total) if total > 0 else 0.0
        elapsed = self.active_elapsed_seconds()
        el_int = int(elapsed)
        elapsed_str = f"{el_int}s" if el_int < 60 else f"{el_int // 60}m {el_int % 60}s"

        if mode == "bnb":
            if checked > 0 and total > checked and elapsed >= 0.2:
                rem_sec = (total - checked) / (checked / elapsed)
                eta_str = format_eta(rem_sec)
            elif total > 0 and checked >= total:
                eta_str = "~0s left"
            else:
                eta_str = "estimating..."
        else:
            rem_sec = max(0.0, self.active_run_time - elapsed)
            eta_str = format_eta(rem_sec)

        # one prefix at a time, so the translated progress lines still match
        paused_prefix = "Paused \u2022 " if self.is_paused else ""
        if not paused_prefix and self.device.startswith("GPU"):
            paused_prefix = "GPU \u2022 "
        head = paused_prefix
        if mode == "bnb":
            head += ("Brute Force" if self.brute_force else "Branch-and-Bound (Exact)") + "\n"
        if mode == "bnb" and not self.brute_force:
            text = (
                f"{head}Checked {checked:,} / {total:,} positions ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Pruned: {pruned:,}  \u2022  Best: {best_val:.5f}"
            )
        else:
            text = (
                f"{head}Checked {checked:,} / ~{total:,} layouts ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Best: {best_val:.5f}"
            )
        if self.gpu_notice and not self.is_paused:
            if self.gpu_notice_until is None:
                self.gpu_notice_until = elapsed + GPU_NOTICE_SEC
            if elapsed < self.gpu_notice_until:
                text = self.gpu_notice
        return min(100.0, pct), text

    @staticmethod
    def format_alt_progress_status(item: tuple) -> Tuple[float, str]:
        _, checked, _total, found, pct = item
        pct_val = min(100.0, max(0.0, float(pct)))
        ver_word = "layout" if int(found) == 1 else "layouts"
        text = (
            f"Searching for other optimal layouts ({pct_val:.0f}%): "
            f"{int(checked):,} checked \u2022 {int(found):,} unique {ver_word} found"
        )
        return pct_val, text

    def finalize_status_from_done(self, done_payload: tuple) -> Tuple[float, str]:
        """Compute final status, progress percentage, and summary text from done payload."""
        _, mode, best_coords, best_val, count, alt_count, unique_layouts, was_cancelled, error = done_payload
        self.done_payload = done_payload
        if self.ended_at is None:
            self.ended_at = time.monotonic()
        self.cancelling = False
        self.is_paused = False
        self.pause_started_at = None

        if error is not None:
            self.status = "error"
            self.last_pct = 0.0
            self.last_text = f"Optimisation error: {error}"
            return self.last_pct, self.last_text

        if not best_coords:
            self.status = "cancelled" if was_cancelled else "completed"
            self.last_pct = 0.0
            self.last_text = (
                "Cancelled before a feasible layout was found."
                if was_cancelled
                else "No layout found that meets the minimum Net Bone Meal."
            )
            return self.last_pct, self.last_text

        unit_word = "positions" if mode == OPTIMISER_BNB and not self.brute_force else "layouts"
        if was_cancelled:
            self.status = "cancelled"
            self.last_text = f"Cancelled after {count:,} {unit_word} — applied best found ({best_val:.5f})"
        else:
            self.status = "completed"
            self.last_pct = 100.0
            mode_name = "BnB" if mode == OPTIMISER_BNB else "Annealing"
            if mode == OPTIMISER_BNB and self.brute_force:
                mode_name = "Brute Force"
            self.last_text = f"{mode_name} complete: {count:,} {unit_word} checked, best {best_val:.5f}"
            if mode != OPTIMISER_BNB:
                n_u = len(unique_layouts) if unique_layouts is not None else (int(alt_count) if alt_count is not None else 1)
                ver_word = "layout" if n_u == 1 else "layouts"
                self.alt_active = True
                self.alt_pct = 100.0
                self.alt_text = f"Search finished: {n_u:,} unique optimal {ver_word} found."
        return self.last_pct, self.last_text


class OptimiserManager:
    """Thread-safe coordinator for the optimisations across windows & views.

    Any number of jobs can be paused at once but only one runs: a paused search can't be resumed while another
    is running, and a new one can start while others are paused."""

    def __init__(self):
        self._lock = threading.Lock()
        self._next_job_id = 1
        self.jobs: list = []  # every job whose result hasn't been delivered yet, oldest first

    @property
    def active_job(self) -> Optional[BackgroundOptimisationJob]:
        """The job the main menu card shows: the running one, else the latest paused one, else the latest."""
        for wanted in (("running",), ("paused",)):
            for job in reversed(self.jobs):
                if job.status in wanted:
                    return job
        return self.jobs[-1] if self.jobs else None

    def _finished_or_active(self) -> Optional[BackgroundOptimisationJob]:
        """Default target for delivering or dismissing: a finished job first, so a running one is never taken."""
        for job in reversed(self.jobs):
            if job.status not in ("running", "paused"):
                return job
        return self.active_job

    def _running_job(self, ignoring=None) -> Optional[BackgroundOptimisationJob]:
        for job in self.jobs:
            if job is not ignoring and (job.status == "running" or job.cancelling):  # one winding down still computes
                return job
        return None

    def next_job_id(self) -> int:
        with self._lock:
            jid = self._next_job_id
            self._next_job_id += 1
            return jid

    def is_running(self) -> bool:
        with self._lock:
            return any(job.status in ("running", "paused") for job in self.jobs)

    def has_visible_job(self) -> bool:
        with self._lock:
            return any(not job.result_delivered for job in self.jobs)

    def can_start_new(self) -> Tuple[bool, Optional[BackgroundOptimisationJob]]:
        """A new search can start unless one is running; paused ones don't count."""
        with self._lock:
            running = self._running_job()
            return (False, running) if running is not None else (True, None)

    def register_job(self, job: BackgroundOptimisationJob) -> None:
        with self._lock:
            if job not in self.jobs:
                self.jobs.append(job)

    def get_embedded_job(self) -> Optional[BackgroundOptimisationJob]:
        with self._lock:
            ordered = sorted(
                (j for j in self.jobs if j.embedded and not j.result_delivered),
                key=lambda j: j.status == "running",
            )
            return ordered[-1] if ordered else None

    def toggle_pause(self, job: Optional[BackgroundOptimisationJob] = None) -> Optional[BackgroundOptimisationJob]:
        """Pause or resume *job* (default: the active one). None if it can't change: not running or paused, or
        resuming while another search is running."""
        with self._lock:
            job = job if job is not None else self.active_job
            if job is None or job.status not in ("running", "paused") or job.cancelling:
                return None
            if job.pause_event.is_set():
                if self._running_job(ignoring=job) is not None:
                    return None
                if job.pause_started_at is not None:
                    job.paused_total_sec += max(0.0, time.monotonic() - job.pause_started_at)
                    job.pause_started_at = None
                job.is_paused = False
                job.status = "running"
                job.pause_event.clear()
                if job.last_progress_item is not None:
                    pct, text = job.format_progress_status(job.last_progress_item)
                    job.last_pct = pct
                    job.last_text = text
                else:
                    job.last_text = "Resuming optimisation..."
            else:
                job.pause_started_at = time.monotonic()
                job.is_paused = True
                job.status = "paused"
                job.pause_event.set()
                if job.last_progress_item is not None:
                    pct, text = job.format_progress_status(job.last_progress_item)
                    job.last_pct = pct
                    job.last_text = text
                else:
                    job.last_text = "Paused \u2022 Optimisation paused..."
            return job

    def cancel_active(self, job: Optional[BackgroundOptimisationJob] = None) -> Optional[BackgroundOptimisationJob]:
        with self._lock:
            job = job if job is not None else self.active_job
            if job is None or job.status not in ("running", "paused"):
                return None
            job.cancel_event.set()
            job.pause_event.clear()
            job.is_paused = False
            job.pause_started_at = None
            job.cancelling = True
            job.last_text = "Cancelling optimisation..."
            return job

    def poll_job(self, finalize_done: bool = True, job: Optional[BackgroundOptimisationJob] = None
                 ) -> Tuple[Optional[BackgroundOptimisationJob], Optional[tuple], Optional[tuple]]:
        """Drain queued updates from *job* (default: the active one) without blocking the UI thread."""
        with self._lock:
            job = job if job is not None else self.active_job
        if job is None:
            return None, None, None

        latest_progress = None
        latest_alt = None
        done_payload = None
        while True:
            try:
                item = job.progress_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == "progress":
                latest_progress = item
                job.last_progress_item = item
            elif item[0] == "alt_progress":
                latest_alt = item
            elif item[0] == "done":
                done_payload = item

        if latest_progress is not None:
            pct, text = job.format_progress_status(latest_progress)
            job.last_pct = pct
            job.last_text = text
        elif job.last_progress_item is not None and not job.is_paused and not job.cancelling and done_payload is None and job.status == "running" and not job.alt_active:
            pct, text = job.format_progress_status(job.last_progress_item)
            job.last_pct = pct
            job.last_text = text

        if latest_alt is not None and done_payload is None:
            alt_pct, alt_text = job.format_alt_progress_status(latest_alt)
            job.alt_active = True
            job.alt_pct = alt_pct
            job.alt_text = alt_text
            job.last_pct = 100.0
            job.last_text = "Annealing complete — checking for other optimal layouts..."

        if done_payload is not None and finalize_done:
            job.finalize_status_from_done(done_payload)

        return job, latest_progress, done_payload

    def mark_delivered(self, job: Optional[BackgroundOptimisationJob] = None) -> None:
        with self._lock:
            target = job if job is not None else self._finished_or_active()
            if target is not None:
                target.result_delivered = True
                if target in self.jobs:
                    self.jobs.remove(target)

    def dismiss_if_finished(self, job: Optional[BackgroundOptimisationJob] = None) -> bool:
        with self._lock:
            target = job if job is not None else self._finished_or_active()
            if target is None:
                return True
            if target.status in ("running", "paused"):
                return False
            target.result_delivered = True
            if target in self.jobs:
                self.jobs.remove(target)
            return True

    def cancel_all(self) -> None:
        with self._lock:
            for job in self.jobs:
                job.cancel_event.set()
                job.pause_event.clear()
                job.result_delivered = True
            self.jobs = []


_DEFAULT_MANAGER = OptimiserManager()


def get_optimiser_manager() -> OptimiserManager:
    """Return the process-wide shared OptimiserManager singleton."""
    return _DEFAULT_MANAGER


def reset_optimiser_manager() -> OptimiserManager:
    """Reset the shared manager (cancelling any active job); primarily for tests."""
    _DEFAULT_MANAGER.cancel_all()
    _DEFAULT_MANAGER._next_job_id = 1
    return _DEFAULT_MANAGER
