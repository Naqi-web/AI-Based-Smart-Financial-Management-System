"""Keyword patterns for the financial assistant (CLO 5).

Each intent lists keywords with weights. The matcher scores every intent by the
keywords found in the question and picks the highest score. This is the same
idea ELIZA used in 1966: surface keyword matching plus canned response
templates. There is no language model and nothing leaves the computer.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    name: str
    keywords: dict[str, int]
    example: str


INTENTS = (
    Intent("greeting", {"hello": 3, "hi": 3, "hey": 3, "salam": 3, "assalam": 3, "morning": 1}, "Hello"),
    Intent("help", {"help": 4, "what can you": 4, "can you do": 4, "commands": 3, "questions": 2}, "What can you do?"),
    Intent(
        "balance",
        {"balance": 4, "cash": 3, "available": 3, "money do i have": 5, "in hand": 3, "funds": 3, "bank": 1},
        "What is my available balance?",
    ),
    Intent(
        "income",
        {"income": 4, "earn": 4, "earned": 4, "revenue": 4, "sales": 3, "received": 2, "made": 1},
        "What is my total income?",
    ),
    Intent(
        "expenses",
        {"expense": 4, "expenses": 4, "spend": 4, "spent": 4, "spending": 4, "cost": 2, "paid out": 3},
        "How much did I spend this month?",
    ),
    Intent("profit", {"profit": 5, "net": 3, "loss": 4, "cash flow": 4, "surplus": 3}, "What is my net cash flow this month?"),
    Intent(
        "top_expense",
        {"biggest": 3, "largest": 3, "most": 2, "top": 3, "category": 3, "where": 1, "highest": 3},
        "What is my biggest expense category?",
    ),
    Intent(
        "pending_bills",
        {"bill": 3, "bills": 3, "pending": 4, "unpaid": 3, "owe": 1, "payable": 3, "utility": 2, "rent": 2},
        "Which bills are pending?",
    ),
    Intent(
        "due_soon",
        {"due soon": 6, "upcoming": 5, "next week": 4, "coming up": 4, "deadline": 4, "deadlines": 4, "due": 1},
        "Which bills are due soon?",
    ),
    Intent(
        "overdue_bills",
        {"overdue bill": 7, "overdue bills": 7, "late bill": 6, "missed": 3, "past due bill": 7},
        "Do I have overdue bills?",
    ),
    Intent(
        "overdue_payments",
        {"overdue": 4, "late payment": 5, "late payments": 5, "owes me": 5, "owe me": 5, "who owes": 6,
         "invoice": 2, "invoices": 2, "past due": 3, "not paid": 3, "haven't paid": 4},
        "Which customer payments are overdue?",
    ),
    Intent(
        "receivables",
        {"receivable": 5, "receivables": 5, "outstanding": 4, "customers owe": 6, "to collect": 5, "collect": 3},
        "How much do customers owe in total?",
    ),
    Intent("risk", {"risk": 6, "risky": 6, "danger": 4, "dangerous": 4, "safe": 2, "worried": 2}, "Which customers are high risk?"),
    Intent(
        "prediction",
        {"predict": 6, "prediction": 6, "likely": 4, "will pay late": 7, "pay late": 5, "forecast": 4, "knn": 6},
        "Who is likely to pay late?",
    ),
)

INTENTS_BY_NAME = {intent.name: intent for intent in INTENTS}

PERIOD_PATTERNS = (
    ("last_month", ("last month", "previous month")),
    ("this_month", ("this month", "monthly", "month so far", "current month", "this months")),
    ("this_week", ("this week", "weekly")),
    ("today", ("today",)),
    ("this_year", ("this year", "yearly", "annual")),
    ("all", ("total", "all time", "overall", "ever", "so far")),
)
