"""Process pool with a watchdog: a stuck request cannot stop a whole run.

A request to Earthdata can stay open without bytes and without error (seen
twice on 2026-12-14: workers at 0 % CPU for hours after an HTTP error page).
``run_jobs`` maps a worker function over jobs like ``ProcessPoolExecutor.map``,
but if no job finishes for ``stall_s`` seconds it kills the pool and returns
``on_stall(job)`` for every unfinished job; the run goes on with the next storm,
and running the same command again retries those fixes.
"""

from __future__ import annotations

import logging
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

log = logging.getLogger(__name__)

DEFAULT_STALL_S = 600.0


def stall_seconds(cfg: dict) -> float:
    return float(cfg.get("run", {}).get("stall_timeout_s", DEFAULT_STALL_S))


def run_jobs(func, jobs: list, workers: int, stall_s: float, on_stall) -> list:
    """Results of ``func(job)`` in the order of ``jobs``."""
    if workers <= 1 or len(jobs) <= 1:
        return [func(job) for job in jobs]
    results = [None] * len(jobs)
    pool = ProcessPoolExecutor(max_workers=workers)
    try:
        pending = {pool.submit(func, job): k for k, job in enumerate(jobs)}
        while pending:
            done, _ = wait(pending, timeout=stall_s, return_when=FIRST_COMPLETED)
            if not done:  # nothing finished for stall_s: the pool is stuck
                log.error("no fix finished in %.0f s: stopping the pool, %d fixes "
                          "left for the next run", stall_s, len(pending))
                for k in pending.values():
                    results[k] = on_stall(jobs[k])
                for proc in list(getattr(pool, "_processes", {}).values()):
                    proc.kill()
                break
            for future in done:
                results[pending.pop(future)] = future.result()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return results
