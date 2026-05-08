"""Unit tests for cluster health monitor — no Databricks connection required."""
import pytest
from unittest.mock import MagicMock

from src.cluster_health.monitor import (
    fetch_cluster_health,
    health_summary,
    ClusterHealthEntry,
    HEALTHY_STATES,
    UNHEALTHY_STATES,
)


MOCK_CLUSTERS = [
    {
        "cluster_id": "c1", "cluster_name": "prod-etl", "state": "RUNNING",
        "creator_user_name": "alice@example.com", "node_type_id": "m5.xlarge",
        "num_workers": 4, "last_activity_time": "1700000000000",
        "spark_version": "13.3.x-scala2.12", "custom_tags": {},
    },
    {
        "cluster_id": "c2", "cluster_name": "dev-notebook", "state": "ERROR",
        "creator_user_name": "bob@example.com", "node_type_id": "r5.2xlarge",
        "num_workers": 2, "last_activity_time": "1700000000000",
        "spark_version": "13.3.x-scala2.12", "custom_tags": {"team": "data-science"},
    },
    {
        "cluster_id": "c3", "cluster_name": "old-job-cluster", "state": "TERMINATED",
        "creator_user_name": "svc-pipeline@example.com", "node_type_id": "m5.2xlarge",
        "num_workers": 0, "last_activity_time": "1699000000000",
        "spark_version": "12.2.x-scala2.12", "custom_tags": {},
    },
]


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.get.return_value = {"clusters": MOCK_CLUSTERS}
    return client


def test_fetch_returns_all_clusters(mock_client):
    entries = fetch_cluster_health(mock_client)
    assert len(entries) == 3


def test_healthy_cluster_flagged_correctly(mock_client):
    entries = fetch_cluster_health(mock_client)
    running = next(e for e in entries if e.cluster_id == "c1")
    assert running.is_healthy is True
    assert running.is_terminal is False


def test_error_cluster_flagged_as_unhealthy(mock_client):
    entries = fetch_cluster_health(mock_client)
    error = next(e for e in entries if e.cluster_id == "c2")
    assert error.is_healthy is False
    assert error.state == "ERROR"


def test_terminated_cluster_is_terminal(mock_client):
    entries = fetch_cluster_health(mock_client)
    terminated = next(e for e in entries if e.cluster_id == "c3")
    assert terminated.is_terminal is True
    assert terminated.is_healthy is False


def test_health_summary_counts(mock_client):
    entries = fetch_cluster_health(mock_client)
    summary = health_summary(entries)
    assert summary["total"] == 3
    assert summary["healthy"] == 1
    assert summary["unhealthy"] == 1
    assert summary["terminal"] == 1


def test_tags_preserved(mock_client):
    entries = fetch_cluster_health(mock_client)
    ds_cluster = next(e for e in entries if e.cluster_id == "c2")
    assert ds_cluster.tags == {"team": "data-science"}
