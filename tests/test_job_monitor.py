"""Unit tests for job monitor — no Databricks connection required."""
import pytest
from src.job_ops.job_monitor import (
    top_failing_jobs,
    top_failing_users,
    long_running_jobs,
    run_report,
    JobRunSummary,
)


def make_run(run_id, name, state, result_state, creator, duration_ms=0):
    return JobRunSummary(
        run_id=run_id, job_id=1, run_name=name, state=state,
        result_state=result_state, start_time=0,
        duration_ms=duration_ms, creator=creator, trigger="MANUAL",
    )


RUNS = [
    make_run(1, "etl-daily",    "TERMINATED", "FAILED",   "alice@x.com"),
    make_run(2, "etl-daily",    "TERMINATED", "FAILED",   "alice@x.com"),
    make_run(3, "etl-daily",    "TERMINATED", "SUCCESS",  "alice@x.com"),
    make_run(4, "ml-train",     "TERMINATED", "FAILED",   "bob@x.com"),
    make_run(5, "ml-train",     "RUNNING",    None,       "bob@x.com", duration_ms=9_000_000),
    make_run(6, "report-gen",   "TERMINATED", "SUCCESS",  "carol@x.com"),
]


def test_top_failing_jobs():
    result = top_failing_jobs(RUNS)
    assert result[0]["job_name"] == "etl-daily"
    assert result[0]["failure_count"] == 2


def test_top_failing_users():
    result = top_failing_users(RUNS)
    assert result[0]["creator"] == "alice@x.com"
    assert result[0]["failure_count"] == 2


def test_long_running_jobs():
    result = long_running_jobs(RUNS, threshold_minutes=60)
    assert len(result) == 1
    assert result[0].run_id == 5


def test_run_report_failure_rate():
    report = run_report(RUNS)
    assert report["total_runs"] == 6
    assert report["failed"] == 3
    assert report["successful"] == 2
    assert report["failure_rate"] == 50.0
