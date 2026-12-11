"""Page registry."""

from ui.pages.bills import render as render_bills
from ui.pages.customers import render as render_customers
from ui.pages.insights import render as render_insights
from ui.pages.overview import render as render_overview
from ui.pages.reports import render as render_reports
from ui.pages.settings import render as render_settings
from ui.pages.transactions import render as render_transactions

PAGES = {
    "overview": render_overview,
    "transactions": render_transactions,
    "customers": render_customers,
    "bills": render_bills,
    "insights": render_insights,
    "reports": render_reports,
    "settings": render_settings,
}
