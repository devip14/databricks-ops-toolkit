"""
Sends alerts for unhealthy clusters via stdout (for CloudWatch log ingestion),
email via SES, or webhook (Slack/PagerDuty). Configured via environment variables.
"""
import json
import os
from dataclasses import asdict

import boto3
import requests

from src.cluster_health.monitor import ClusterHealthEntry
from src.utils.logger import get_logger

log = get_logger(__name__)


def alert_unhealthy_clusters(entries: list[ClusterHealthEntry]) -> None:
    unhealthy = [e for e in entries if not e.is_healthy and not e.is_terminal]
    if not unhealthy:
        log.info("All active clusters are healthy.")
        return

    log.warning(f"{len(unhealthy)} clusters require attention")

    webhook_url = os.environ.get("ALERT_WEBHOOK_URL")
    ses_recipient = os.environ.get("ALERT_EMAIL")

    for entry in unhealthy:
        message = (
            f"[DATABRICKS ALERT] Cluster '{entry.cluster_name}' ({entry.cluster_id}) "
            f"is in state {entry.state}. Creator: {entry.creator}"
        )
        log.warning(message)

        if webhook_url:
            _send_webhook(webhook_url, entry, message)
        if ses_recipient:
            _send_ses_email(ses_recipient, entry, message)


def _send_webhook(url: str, entry: ClusterHealthEntry, message: str) -> None:
    payload = {
        "text": message,
        "attachments": [{
            "color":  "danger",
            "fields": [
                {"title": "Cluster",  "value": entry.cluster_name, "short": True},
                {"title": "State",    "value": entry.state,        "short": True},
                {"title": "Creator",  "value": entry.creator,      "short": True},
                {"title": "Node Type","value": entry.node_type,     "short": True},
            ],
        }],
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        log.info(f"Webhook alert sent for {entry.cluster_id}")
    except requests.RequestException as e:
        log.error(f"Webhook alert failed for {entry.cluster_id}: {e}")


def _send_ses_email(recipient: str, entry: ClusterHealthEntry, message: str) -> None:
    sender = os.environ.get("ALERT_EMAIL_FROM", recipient)
    ses = boto3.client("ses", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    try:
        ses.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": f"[Databricks Alert] Cluster {entry.cluster_name} — {entry.state}"},
                "Body":    {"Text": {"Data": message}},
            },
        )
        log.info(f"Email alert sent for {entry.cluster_id}")
    except Exception as e:
        log.error(f"SES alert failed for {entry.cluster_id}: {e}")
