"""
Cluster health monitor — polls every cluster in the workspace, flags
abnormal states, and returns a structured health report. Used as the
basis for New Relic and CloudWatch dashboard data feeds.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

from src.utils.databricks_client import DatabricksClient
from src.utils.logger import get_logger

log = get_logger(__name__)

HEALTHY_STATES = {"RUNNING", "RESIZING"}
TERMINAL_STATES = {"TERMINATED", "TERMINATING"}
UNHEALTHY_STATES = {"ERROR", "UNKNOWN"}


class ClusterState(str, Enum):
    RUNNING    = "RUNNING"
    RESIZING   = "RESIZING"
    PENDING    = "PENDING"
    RESTARTING = "RESTARTING"
    TERMINATED = "TERMINATED"
    TERMINATING = "TERMINATING"
    ERROR      = "ERROR"
    UNKNOWN    = "UNKNOWN"


@dataclass
class ClusterHealthEntry:
    cluster_id:   str
    cluster_name: str
    state:        str
    creator:      str
    node_type:    str
    num_workers:  int
    is_healthy:   bool
    is_terminal:  bool
    last_activity: str
    spark_version: str
    tags:          dict = field(default_factory=dict)


def fetch_cluster_health(client: DatabricksClient) -> list[ClusterHealthEntry]:
    log.info("Fetching cluster list from Databricks...")
    data = client.get("2.0/clusters/list")
    clusters = data.get("clusters", [])
    log.info(f"Found {len(clusters)} clusters")

    entries = []
    for c in clusters:
        state = c.get("state", "UNKNOWN")
        entry = ClusterHealthEntry(
            cluster_id    = c["cluster_id"],
            cluster_name  = c.get("cluster_name", "unnamed"),
            state         = state,
            creator       = c.get("creator_user_name", "unknown"),
            node_type     = c.get("node_type_id", "unknown"),
            num_workers   = c.get("num_workers", 0),
            is_healthy    = state in HEALTHY_STATES,
            is_terminal   = state in TERMINAL_STATES,
            last_activity = c.get("last_activity_time", ""),
            spark_version = c.get("spark_version", "unknown"),
            tags          = c.get("custom_tags", {}),
        )
        if state in UNHEALTHY_STATES:
            log.warning(f"Unhealthy cluster: {entry.cluster_name} ({entry.cluster_id}) — state={state}")
        entries.append(entry)

    return entries


def health_summary(entries: list[ClusterHealthEntry]) -> dict:
    return {
        "total":     len(entries),
        "healthy":   sum(1 for e in entries if e.is_healthy),
        "unhealthy": sum(1 for e in entries if e.state in UNHEALTHY_STATES),
        "terminal":  sum(1 for e in entries if e.is_terminal),
        "pending":   sum(1 for e in entries if e.state == "PENDING"),
        "scanned_at": datetime.now(timezone.utc).isoformat(),
    }
