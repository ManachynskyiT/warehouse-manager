"""Lab 09: measuring helpers — timing, cProfile and tracemalloc."""

import cProfile
import io
import pstats
import statistics
import time
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True)
class Measurement:
    runs: list[float]

    @property
    def mean(self) -> float:
        return statistics.fmean(self.runs)

    @property
    def stdev(self) -> float:
        return statistics.stdev(self.runs) if len(self.runs) > 1 else 0.0


def measure_time(func: Callable[[], object], repeats: int = 5) -> Measurement:
    """Run func `repeats` times and return every run time (perf_counter)."""
    runs = []
    for _ in range(repeats):
        start = time.perf_counter()
        func()
        runs.append(time.perf_counter() - start)
    return Measurement(runs)


def measure_peak_memory(func: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> tuple[R, float]:
    """Peak memory (MB) allocated by Python during func; child processes are not tracked."""
    tracemalloc.start()
    try:
        result = func(*args, **kwargs)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, peak / 1024 / 1024


def profile_call(
    func: Callable[P, R], *args: P.args, **kwargs: P.kwargs
) -> tuple[R, pstats.Stats, str]:
    """Run func under cProfile; returns the result, Stats and a text table of the top calls."""
    profiler = cProfile.Profile()
    result = profiler.runcall(func, *args, **kwargs)
    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream)
    stats.strip_dirs().sort_stats(pstats.SortKey.CUMULATIVE).print_stats(12)
    return result, stats, stream.getvalue()


def speedup(baseline: float, optimized: float) -> float:
    return baseline / optimized if optimized > 0 else float("inf")
