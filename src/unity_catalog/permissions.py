"""
Unity Catalog permission manager — audits and remediates access for users,
groups, and service principals across catalogs, schemas, and tables.
Based on patterns used during large-scale Talos → Unity Catalog migrations in enterprise environments.
"""
from dataclasses import dataclass

from src.utils.databricks_client import DatabricksClient
from src.utils.logger import get_logger

log = get_logger(__name__)

PRIVILEGE_LEVELS = {
    "catalog": ["USE_CATALOG", "CREATE_SCHEMA", "CREATE_TABLE", "SELECT", "MODIFY", "ALL_PRIVILEGES"],
    "schema":  ["USE_SCHEMA", "CREATE_TABLE", "CREATE_VIEW", "SELECT", "MODIFY", "ALL_PRIVILEGES"],
    "table":   ["SELECT", "MODIFY", "ALL_PRIVILEGES"],
}


@dataclass
class PermissionEntry:
    principal:      str
    principal_type: str  # USER | GROUP | SERVICE_PRINCIPAL
    privileges:     list[str]
    securable_type: str
    securable_name: str


def list_grants(client: DatabricksClient, securable_type: str, full_name: str) -> list[PermissionEntry]:
    """Retrieves all grants on a Unity Catalog securable."""
    securable_type = securable_type.lower()
    data = client.get(f"2.1/unity-catalog/permissions/{securable_type}/{full_name}")
    entries = []
    for g in data.get("privilege_assignments", []):
        entries.append(PermissionEntry(
            principal      = g["principal"],
            principal_type = g.get("principal_type", "USER"),
            privileges     = g.get("privileges", []),
            securable_type = securable_type,
            securable_name = full_name,
        ))
    return entries


def grant_privilege(
    client: DatabricksClient,
    securable_type: str,
    full_name: str,
    principal: str,
    privileges: list[str],
) -> None:
    valid = PRIVILEGE_LEVELS.get(securable_type.lower(), [])
    invalid = [p for p in privileges if p not in valid]
    if invalid:
        raise ValueError(f"Invalid privileges for {securable_type}: {invalid}. Valid: {valid}")

    client.post(
        f"2.1/unity-catalog/permissions/{securable_type.lower()}/{full_name}",
        {"changes": [{"principal": principal, "add": privileges}]},
    )
    log.info(f"Granted {privileges} on {securable_type} '{full_name}' to '{principal}'")


def revoke_privilege(
    client: DatabricksClient,
    securable_type: str,
    full_name: str,
    principal: str,
    privileges: list[str],
) -> None:
    client.post(
        f"2.1/unity-catalog/permissions/{securable_type.lower()}/{full_name}",
        {"changes": [{"principal": principal, "remove": privileges}]},
    )
    log.info(f"Revoked {privileges} on {securable_type} '{full_name}' from '{principal}'")


def audit_overprivileged(entries: list[PermissionEntry]) -> list[PermissionEntry]:
    """Flags principals with ALL_PRIVILEGES — should be reviewed per least-privilege policy."""
    return [e for e in entries if "ALL_PRIVILEGES" in e.privileges]


def sync_schema_permissions(
    client: DatabricksClient,
    catalog: str,
    schema: str,
    desired: list[dict],
) -> None:
    """
    Reconciles desired permissions against current state.
    desired = [{"principal": "...", "principal_type": "GROUP", "privileges": [...]}]
    """
    full_name = f"{catalog}.{schema}"
    current   = list_grants(client, "schema", full_name)
    current_map = {e.principal: set(e.privileges) for e in current}

    for entry in desired:
        principal  = entry["principal"]
        wanted     = set(entry["privileges"])
        current_ps = current_map.get(principal, set())

        to_grant  = wanted - current_ps
        to_revoke = current_ps - wanted

        if to_grant:
            grant_privilege(client, "schema", full_name, principal, list(to_grant))
        if to_revoke:
            revoke_privilege(client, "schema", full_name, principal, list(to_revoke))
