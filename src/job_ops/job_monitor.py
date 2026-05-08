"""
Monitors Databricks job runs — surfaces failures, long-running jobs,
and top failing jobs by user/service principal. Mirrors the New Relic
dashboard faceted table widgets for large-scale Databricks environments.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from collections import defaultdict, Counter

from src.utils.databricks_client import DatabricksClient
from src.utils.logger import get_logger

log = get_logger(__name__)

FAILED_STATES      = {"FAILED", "TIMEDOUT", "INTERNAL_ERROR"}
ACTIVE_STATES      = {"RUNNING", "PENDING", "BLOCKED"}
SUCCESSFUL_STATES  = {"SUCCESS"}


@dataclass
class JobRunSummary:
    run_id:       int
    job_id:       int
    run_name:     str
    state:        str
    result_state: str | None
    start_time:   int
    duration_ms:  int
    creator:      str
    trigger:      str


def fetch_recent_runs(
    client: DatabricksClient,
    limit: int = 200,
    completed_only: bool = False,
) -> list[JobRunSummary]:
    params: dict = {"limit": min(limit, 25), "expand_tasks": False}
    if completed_only:
        params["active_only"] = False

    runs = client.paginate("2.1/jobs/runs/list", result_key="runs", params=params)
    runs = runs[:limit]

    summaries = []
    for r in runs:
        state      = r.get("state", {})
        life_cycle = state.get("life_cycle_state", "UNKNOWN")
        result     = state.get("result_state")
        start_ms   = r.get("start_time", 0)
        end_ms     = r.get("end_time", 0)
        duration   = (end_ms - start_ms) if end_ms else 0

        summaries.append(JobRunSummary(
            run_id       = r["run_id"],
            job_id       = r.get("job_id", 0),
            run_name     = r.get("run_name", "unknown"),
            state        = life_cycle,
            result_state = result,
            start_time   = start_ms,
            duration_ms  = duration,
            creator      = r.get("creator_user_name", "unknown"),
            trigger      = r.get("trigger", "UNKNOWN"),
        ))

    return summaries


def top_failing_jobs(runs: list[JobRunSummary], top_n: int = 10) -> list[dict]:
    failures = [r for r in runs if r.result_state in FAILED_STATES or r.state in FAILED_STATES]
    counts: Counter = Counter(r.run_name for r in failures)
    return [{"job_name": name, "failure_count": count} for name, count in counts.most_common(top_n)]


def top_failing_users(runs: list[JobRunSummary], top_n: int = 10) -> list[dict]:
    failures = [r for r in runs if r.result_state in FAILED_STATES or r.state in FAILED_STATES]
    counts: Counter = Counter(r.creator for r in failures)
    return [{"creator": user, "failure_count": count} for user, count in counts.most_common(top_n)]


def long_running_jobs(runs: list[JobRunSummary], threshold_minutes: int = 120) -> list[JobRunSummary]:
    threshold_ms = threshold_minutes * 60 * 1000
    active = [r for r in runs if r.state in ACTIVE_STATES and r.duration_ms > threshold_ms]
    return sorted(active, key=lambda r: r.duration_ms, reverse=True)


def run_report(runs: list[JobRunSummary]) -> dict:
    total    = len(runs)
    failed   = sum(1 for r in runs if r.result_state in FAILED_STATES or r.state in FAILED_STATES)
    success  = sum(1 for r in runs if r.result_state in SUCCESSFUL_STATES)
    active   = sum(1 for r in runs if r.state in ACTIVE_STATES)

    avg_duration = (
        sum(r.duration_ms for r in runs if r.duration_ms > 0) / max(total, 1)
    ) / 1000 / 60  # minutes

    return {
        "total_runs":    total,
        "failed":        failed,
        "successful":    success,
        "active":        active,
        "failure_rate":  round(failed / max(total, 1) * 100, 2),
        "avg_duration_minutes": round(avg_duration, 2),
        "scanned_at":    datetime.now(timezone.utc).isoformat(),
    }
