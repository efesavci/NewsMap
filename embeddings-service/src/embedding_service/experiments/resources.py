"""Wall time and peak memory measurement that works on Linux, macOS and Windows."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager

try:
    import psutil
except ImportError:  # psutil is in requirements-experiments.txt; degrade gracefully without it
    psutil = None


class PeakMemory:
    """Samples this process's resident memory in a background thread."""

    def __init__(self, interval: float = 0.02) -> None:
        self.interval = interval
        self.peak_rss = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _sample(self) -> None:
        process = psutil.Process()
        while not self._stop.is_set():
            self.peak_rss = max(self.peak_rss, process.memory_info().rss)
            self._stop.wait(self.interval)

    def __enter__(self) -> "PeakMemory":
        if psutil is not None:
            self.peak_rss = psutil.Process().memory_info().rss
            self._thread = threading.Thread(target=self._sample, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()


def cuda_reset() -> None:
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
    except ImportError:
        pass


def cuda_peak() -> dict:
    try:
        import torch
    except ImportError:
        return {}
    if not torch.cuda.is_available():
        return {}
    torch.cuda.synchronize()
    return {"cudaPeakAllocatedMiB": round(torch.cuda.max_memory_allocated() / 2**20, 1),
            "cudaPeakReservedMiB": round(torch.cuda.max_memory_reserved() / 2**20, 1),
            "cudaDevice": torch.cuda.get_device_name(0)}


@contextmanager
def measured(result: dict, prefix: str):
    """Adds <prefix>Seconds and <prefix>PeakRssMiB to result."""
    started = time.perf_counter()
    with PeakMemory() as memory:
        yield
    result[f"{prefix}Seconds"] = round(time.perf_counter() - started, 3)
    if memory.peak_rss:
        result[f"{prefix}PeakRssMiB"] = round(memory.peak_rss / 2**20, 1)
