"""Watchdog of the process pool (rocloud.pool)."""

import time

from rocloud.pool import run_jobs


def _work(job):
    if job == "stuck":
        time.sleep(60)          # a request that never answers
    return f"ok {job}"


def _stalled(job):
    return f"stalled {job}"


def test_run_jobs_keeps_order():
    jobs = list(range(6))
    assert run_jobs(_work, jobs, 3, 30, _stalled) == [f"ok {j}" for j in jobs]


def test_run_jobs_stops_a_stuck_pool():
    t0 = time.time()
    out = run_jobs(_work, ["a", "stuck", "b"], 2, 2, _stalled)
    assert time.time() - t0 < 20
    assert out == ["ok a", "stalled stuck", "ok b"]


def test_run_jobs_without_pool():
    assert run_jobs(_work, ["a"], 4, 1, _stalled) == ["ok a"]
