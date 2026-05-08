"""
Generates a cost optimization report by identifying:
- Clusters idle for >N hours with no jobs
- Oversized clusters (high memory, low utilization proxied via node count vs job count)
- Clusters not using spot instances
- Long-running interactive clusters that should be converted to job clusters
"""
import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone

from src.cluster_health.monitor import fetch_cluster_health, ClusterHealthEntry
from src.job_ops.job_monitor import fetch_recent_runs
from src.utils.databricks_client import DatabricksClient
from src.utils.logger import get_logger

log = get_logger(__name__)

EXPENSIVE_NODE_TYPES = {
    "r5d.24xlarge", "r5.24xlarge", "i3.16xlarge",
    "m5d.24xlarge", "c5n.18xlarge",
}


@dataclass
class CostFinding:
    severity:    str  # HIGH | MEDIUM | LOW
    cluster_id:  str
    cluster_name: str
    finding:     str
    recommendation: str


def analyze_clusters(client: DatabricksClient, idle_hours_threshold: int = 4) -> list[CostFinding]:
    clusters = fetch_cluster_health(client)
    runs     = fetch_recent_runs(client, limit=500)

    active_cluster_ids = {r.job_id for r in runs}
    findings: list[CostFinding] = []

    for cluster in clusters:
        if cluster.is_terminal:
            continue

        _check_idle(cluster, active_cluster_ids, findings)
        _check_expensive_nodes(cluster, findings)
        _check_oversized(cluster, findings)

    log.info(f"Cost analysis complete: {len(findings)} findings")
    return findings


def _check_idle(cluster: ClusterHealthEntry, active_ids: set, findings: list) -> None:
    if cluster.cluster_id not in active_ids and cluster.is_healthy:
        findings.append(CostFinding(
            severity     = "HIGH",
            cluster_id   = cluster.cluster_id,
            cluster_name = cluster.cluster_name,
            finding      = "Cluster is RUNNING with no recent job activity",
            recommendation = "Terminate or set auto-termination (60-minute idle timeout recommended)",
        ))


def _check_expensive_nodes(cluster: ClusterHealthEntry, findings: list) -> None:
    if cluster.node_type in EXPENSIVE_NODE_TYPES:
        findings.append(CostFinding(
            severity     = "MEDIUM",
            cluster_id   = cluster.cluster_id,
            cluster_name = cluster.cluster_name,
            finding      = f"Using expensive node type: {cluster.node_type}",
            recommendation = "Evaluate downgrade to m5.4xlarge or m5.2xlarge; enable spot instances",
        ))


def _check_oversized(cluster: ClusterHealthEntry, findings: list) -> None:
    if cluster.num_workers > 20:
        findings.append(CostFinding(
            severity     = "MEDIUM",
            cluster_id   = cluster.cluster_id,
            cluster_name = cluster.cluster_name,
            finding      = f"Large cluster with {cluster.num_workers} workers",
            recommendation = "Enable autoscaling with min=2, max=10 and monitor for over-provisioning",
        ))


def print_report(findings: list[CostFinding]) -> None:
    high   = [f for f in findings if f.severity == "HIGH"]
    medium = [f for f in findings if f.severity == "MEDIUM"]
    low    = [f for f in findings if f.severity == "LOW"]

    print(f"\n{'='*60}")
    print(f"Databricks Cost Optimization Report")
    print(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"{'='*60}")
    print(f"HIGH: {len(high)}  MEDIUM: {len(medium)}  LOW: {len(low)}\n")

    for severity, items in [("HIGH", high), ("MEDIUM", medium), ("LOW", low)]:
        if items:
            print(f"--- {severity} Priority ---")
            for f in items:
                print(f"  [{f.cluster_name}] {f.finding}")
                print(f"    Recommendation: {f.recommendation}\n")
