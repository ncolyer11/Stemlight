"""A line under the progress bar, in the research version, saying whether the GPU is in use and how busy it is."""
import threading
import tkinter as tk

from src.optimiser import gpu_scoring

from .constants import CARD_BG, MUTED_FG

SAMPLE_MS = 1000


class GpuMonitorMixin:
    def _build_gpu_indicator(self, parent):
        """Only the research version has one."""
        self._gpu_job = None
        self._gpu_util = None  # the last reading, filled in by a worker thread
        self._gpu_sampling = False
        if not gpu_scoring.RESEARCH:
            return
        self.gpu_usage_var = tk.StringVar(value="")
        self.gpu_usage_label = tk.Label(
            parent, textvariable=self.gpu_usage_var, bg=CARD_BG, fg=MUTED_FG, font=self._scaled_font("Segoe UI", 9),
            justify=tk.LEFT, anchor="w", pady=self._pad(1),
        )
        self.gpu_usage_label.pack(fill=tk.X)
        if gpu_scoring.gpu_wanted():  # look for the GPU now (it takes a while the first time), so the line is ready
            threading.Thread(target=gpu_scoring.gpu_status, daemon=True).start()
        self._tick_gpu_indicator()

    def _sample_gpu(self):
        self._gpu_util = gpu_scoring.gpu_utilisation()
        self._gpu_sampling = False

    def _gpu_indicator_text(self) -> str:
        job = self._active_job
        on_gpu = job is not None and job.status in ("running", "paused") and job.device.startswith("GPU")
        if on_gpu:
            name = job.device.partition(":")[2].strip()
            busy = self._gpu_util is not None and not job.is_paused
            if name and busy:
                return f"GPU in use ({name}) \u2022 {self._gpu_util}% busy"
            if name:
                return f"GPU in use ({name})"
            if busy:
                return f"GPU in use \u2022 {self._gpu_util}% busy"
            return "GPU in use"
        if job is not None and job.status in ("running", "paused"):
            return "GPU not in use (this search runs on the CPU)"
        status = gpu_scoring.gpu_status_if_ready()
        if status is None:
            return "GPU: not checked yet"
        if status.available:
            return f"GPU ready ({status.name})" if gpu_scoring.gpu_wanted() else f"GPU off in Config ({status.name})"
        return f"GPU unavailable ({status.reason})"

    def _tick_gpu_indicator(self):
        self._gpu_job = None
        if self._cleaned_up:
            return
        job = self._active_job
        if job is not None and job.device.startswith("GPU") and job.status == "running" and not self._gpu_sampling:
            self._gpu_sampling = True
            threading.Thread(target=self._sample_gpu, daemon=True).start()
        try:
            self.gpu_usage_var.set(self._gpu_indicator_text())
        except tk.TclError:
            return
        self._gpu_job = self.host_window.after(SAMPLE_MS, self._tick_gpu_indicator)
