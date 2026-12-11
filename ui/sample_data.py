"""Tab descriptions for the AI Insights page.

These entries are interface copy. They are not financial records and they are
not written to the database.
"""

INSIGHTS = [
    {
        "id": "alerts",
        "tab": "Alerts",
        "icon": ":material/notification_important:",
        "title": "Financial Monitoring Agent",
        "summary": "Critical alerts, bill reminders, and alert history from the monitoring agent.",
    },
    {
        "id": "ucs",
        "tab": "Bill order",
        "icon": ":material/account_balance_wallet:",
        "title": "Bill Payment Optimization (UCS)",
        "summary": "Recommends which outstanding bills to pay when cash cannot cover all of them.",
    },
    {
        "id": "risk",
        "tab": "Risk",
        "icon": ":material/crisis_alert:",
        "title": "Financial Risk Detection",
        "summary": "Classifies customers and the cash position as Low, Medium, or High risk using logical rules.",
    },
    {
        "id": "knn",
        "tab": "Predictions",
        "icon": ":material/query_stats:",
        "title": "Customer Payment Prediction (KNN)",
        "summary": "Estimates whether an open invoice is likely to be paid late.",
    },
    {
        "id": "assistant",
        "tab": "Assistant",
        "icon": ":material/support_agent:",
        "title": "Financial Assistant",
        "summary": "Answers plain-language questions about this business's own records.",
    },
]
