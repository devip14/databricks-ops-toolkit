# databricks-ops-toolkit

Python automation toolkit for Databricks platform operations — cluster health monitoring, job failure detection, Unity Catalog permission management, and cost optimization reporting. Built from real-world patterns supporting large-scale Databricks deployments in regulated financial environments.

Works with **Databricks Community Edition** (free) — no enterprise license needed to run the core toolkit.

## Architecture

```mermaid
graph LR
    subgraph "Databricks REST API"
        API_CLUSTERS[2.0/clusters]
        API_JOBS[2.1/jobs/runs]
        API_UC[2.1/unity-catalog]
    end

    subgraph "Toolkit Modules"
        MONITOR[cluster_health/monitor.py]
        ALERTS[cluster_health/alerts.py]
        JOB_MON[job_ops/job_monitor.py]
        UC_PERM[unity_catalog/permissions.py]
        COST[cost_optimization/report.py]
    end

    subgraph "Outputs"
        SLACK[Slack/PagerDuty Webhook]
        SES[AWS SES Email]
        STDOUT[CloudWatch Log Ingestion]
        REPORT[Cost Report]
    end

    API_CLUSTERS --> MONITOR --> ALERTS --> SLACK
    ALERTS --> SES
    ALERTS --> STDOUT
    API_JOBS --> JOB_MON
    API_UC --> UC_PERM
    MONITOR --> COST --> REPORT
    API_JOBS --> COST
```

## Modules

| Module | Description |
|--------|-------------|
| [`cluster_health/monitor.py`](./src/cluster_health/monitor.py) | Polls all clusters, classifies health state, returns structured report |
| [`cluster_health/alerts.py`](./src/cluster_health/alerts.py) | Sends alerts via Slack webhook or AWS SES for unhealthy clusters |
| [`job_ops/job_monitor.py`](./src/job_ops/job_monitor.py) | Surfaces failed runs, top failing jobs/users, long-running jobs |
| [`unity_catalog/permissions.py`](./src/unity_catalog/permissions.py) | Audits and reconciles UC grants for users, groups, service principals |
| [`cost_optimization/report.py`](./src/cost_optimization/report.py) | Identifies idle clusters, oversized nodes, missing spot configuration |

## Quick Start

### Prerequisites
- Python 3.11+
- Databricks workspace (Community Edition works)
- Databricks personal access token

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Configure
```bash
cp config/config.example.yml config/config.yml
export DATABRICKS_HOST="https://your-workspace.azuredatabricks.net"
export DATABRICKS_TOKEN="your-token-here"
```

### 3. Run cluster health check
```python
from src.utils.databricks_client import DatabricksClient
from src.cluster_health.monitor import fetch_cluster_health, health_summary
from src.cluster_health.alerts import alert_unhealthy_clusters

client  = DatabricksClient()
entries = fetch_cluster_health(client)
summary = health_summary(entries)
print(summary)
alert_unhealthy_clusters(entries)
```

### 4. Run job failure report
```python
from src.job_ops.job_monitor import fetch_recent_runs, top_failing_jobs, run_report

client = DatabricksClient()
runs   = fetch_recent_runs(client, limit=200)
print(run_report(runs))
print(top_failing_jobs(runs, top_n=5))
```

### 5. Run cost optimization report
```python
from src.cost_optimization.report import analyze_clusters, print_report

client   = DatabricksClient()
findings = analyze_clusters(client)
print_report(findings)
```

### 6. Manage Unity Catalog permissions
```python
from src.unity_catalog.permissions import grant_privilege, audit_overprivileged, list_grants

client = DatabricksClient()

# Audit a schema
grants = list_grants(client, "schema", "main.analytics")
overprivileged = audit_overprivileged(grants)

# Grant SELECT to a group
grant_privilege(client, "schema", "main.analytics", "data-analysts", ["SELECT", "USE_SCHEMA"])
```

## Running Tests

```bash
pytest tests/ -v --cov=src --cov-report=term-missing
```

Tests use mocks — no Databricks connection needed.

## CI/CD

GitHub Actions runs lint and tests on every push across Python 3.11 and 3.12 with coverage reporting.
