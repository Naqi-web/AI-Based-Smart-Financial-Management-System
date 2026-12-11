"""CLO 1 monitoring agent.

PEAS:
- Performance: raise a critical alert only while its condition is true, refresh it
  when the figures change, and avoid a second active copy.
- Environment: the SmartFinance database of cash, bills, and invoices.
- Actuators: create, update, and resolve alerts, each with a recommended action.
- Sensors: available cash, bill balances, and invoice balances from the existing
  financial services.

The rules are explicit. This agent does not predict payments and does not move money.
"""

from datetime import date
from pathlib import Path

from database.repositories._common import utc_now
from database.repositories.monitoring_repository import get_settings
from database.services.catalog import list_bill_views, list_invoice_views
from database.services.financial_service import calculate_cash_flow_summary
from ai.monitoring.alert_manager import reconcile
from ai.monitoring.monitoring_rules import evaluate_rules


def run_check(
    *,
    as_of: date | None = None,
    db_path: Path | None = None,
    checked_at: str | None = None,
) -> dict:
    """Read the finances, apply the critical rules, and sync alerts."""
    today = as_of or date.today()
    moment = checked_at or utc_now()
    settings = get_settings(db_path=db_path)
    summary = calculate_cash_flow_summary(db_path=db_path)
    bills = list_bill_views(as_of=today.isoformat(), db_path=db_path)
    invoices = list_invoice_views(as_of=today.isoformat(), db_path=db_path)
    findings = evaluate_rules(
        available=int(summary["available_balance"]),
        minimum_cash=settings["minimum_cash"],
        upcoming_bill_days=int(settings["upcoming_bill_days"]),
        invoice_overdue_days=int(settings["invoice_overdue_days"]),
        bills=bills,
        invoices=invoices,
        as_of=today,
    )
    sync = reconcile(findings, moment, db_path=db_path)
    return {
        "checked_at": moment,
        "as_of": today.isoformat(),
        "available_balance": int(summary["available_balance"]),
        "cash_threshold_configured": settings["minimum_cash"] is not None,
        "minimum_cash": settings["minimum_cash"],
        "findings": findings,
        "sync": sync,
    }
