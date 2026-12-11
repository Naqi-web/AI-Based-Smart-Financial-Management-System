"""Create, refresh, and resolve alerts without deleting history."""

from pathlib import Path
import json

from database.connection import connect
from database.errors import ConflictError
from database.repositories import monitoring_repository as alerts
from ai.monitoring.monitoring_rules import CRITICAL, Finding


def reconcile(
    findings: list[Finding],
    checked_at: str,
    *,
    db_path: Path | None = None,
) -> dict:
    """Match findings to active alerts. Resolved rows stay in the table."""
    accepted = [finding for finding in findings if _usable(finding)]
    ignored = len(findings) - len(accepted)
    created = 0
    updated = 0
    resolved = 0
    with connect(db_path) as connection:
        active = alerts.active_alerts(connection)
        seen: set[str] = set()
        for finding in accepted:
            seen.add(finding.fingerprint)
            payload = _payload(finding, checked_at)
            current = active.get(finding.fingerprint)
            if current is None:
                try:
                    alerts.insert_alert(connection, payload)
                    created += 1
                except ConflictError:
                    current = alerts.active_alerts(connection).get(finding.fingerprint)
                    if current is None:
                        raise
                    alerts.update_active_alert(connection, int(current["id"]), payload)
                    updated += 1
            else:
                alerts.update_active_alert(connection, int(current["id"]), payload)
                updated += 1
        for fingerprint, current in active.items():
            if fingerprint not in seen:
                alerts.resolve_alert(connection, int(current["id"]), checked_at)
                resolved += 1
    return {"created": created, "updated": updated, "resolved": resolved, "ignored": ignored}


def _usable(finding: Finding) -> bool:
    return (
        finding.severity == CRITICAL
        and bool(finding.fingerprint.strip())
        and bool(finding.title.strip())
        and bool(finding.description.strip())
        and bool(finding.recommendation.strip())
    )


def _payload(finding: Finding, checked_at: str) -> dict:
    return {
        "fingerprint": finding.fingerprint,
        "alert_type": finding.alert_type,
        "title": finding.title,
        "description": finding.description,
        "recommendation": finding.recommendation,
        "subject_type": finding.subject_type,
        "subject_id": finding.subject_id,
        "subject_label": finding.subject_label,
        "details_json": json.dumps(finding.details, sort_keys=True),
        "detected_at": checked_at,
        "last_checked_at": checked_at,
        "updated_at": checked_at,
    }
