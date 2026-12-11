-- Local financial schema. Amounts are integer minor units (paisa for PKR).

CREATE TABLE IF NOT EXISTS business_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    business_name TEXT NOT NULL,
    owner_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'PKR' CHECK (currency = 'PKR'),
    opening_balance INTEGER NOT NULL DEFAULT 0 CHECK (opening_balance >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customer_invoices (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers (id),
    invoice_number TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    total_amount INTEGER NOT NULL CHECK (total_amount > 0),
    issue_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (due_date >= issue_date)
);

CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY,
    bill_number TEXT NOT NULL UNIQUE,
    vendor_name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN (
            'warehouse_rent',
            'electricity',
            'gas',
            'water',
            'salaries',
            'maintenance',
            'other'
        )
    ),
    description TEXT NOT NULL DEFAULT '',
    total_amount INTEGER NOT NULL CHECK (total_amount > 0),
    issue_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (due_date >= issue_date)
);

CREATE TABLE IF NOT EXISTS financial_transactions (
    id INTEGER PRIMARY KEY,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('income', 'expense')),
    category TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount INTEGER NOT NULL CHECK (amount > 0),
    transaction_date TEXT NOT NULL,
    payment_method TEXT NOT NULL DEFAULT '',
    reference TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customer_payments (
    id INTEGER PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES customer_invoices (id),
    financial_transaction_id INTEGER NOT NULL UNIQUE REFERENCES financial_transactions (id),
    amount INTEGER NOT NULL CHECK (amount > 0),
    payment_date TEXT NOT NULL,
    payment_method TEXT NOT NULL DEFAULT '',
    reference TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bill_payments (
    id INTEGER PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES bills (id),
    financial_transaction_id INTEGER NOT NULL UNIQUE REFERENCES financial_transactions (id),
    amount INTEGER NOT NULL CHECK (amount > 0),
    payment_date TEXT NOT NULL,
    payment_method TEXT NOT NULL DEFAULT '',
    reference TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    allow_reset INTEGER NOT NULL DEFAULT 0 CHECK (allow_reset IN (0, 1))
);

INSERT OR IGNORE INTO maintenance_state (id, allow_reset) VALUES (1, 0);

CREATE TABLE IF NOT EXISTS monitoring_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    minimum_cash INTEGER CHECK (minimum_cash IS NULL OR minimum_cash >= 0),
    upcoming_bill_days INTEGER NOT NULL DEFAULT 3 CHECK (upcoming_bill_days >= 0 AND upcoming_bill_days <= 365),
    invoice_overdue_days INTEGER NOT NULL DEFAULT 30 CHECK (invoice_overdue_days >= 1 AND invoice_overdue_days <= 3650),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monitoring_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_success_at TEXT,
    last_error TEXT NOT NULL DEFAULT '',
    last_error_at TEXT,
    interval_seconds INTEGER NOT NULL DEFAULT 60 CHECK (interval_seconds > 0)
);

CREATE TABLE IF NOT EXISTS monitoring_alerts (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity = 'critical'),
    status TEXT NOT NULL CHECK (status IN ('active', 'resolved')),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    subject_type TEXT NOT NULL DEFAULT '',
    subject_id INTEGER,
    subject_label TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    detected_at TEXT NOT NULL,
    last_checked_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_invoices_customer ON customer_invoices (customer_id);
CREATE INDEX IF NOT EXISTS idx_monitoring_alerts_status ON monitoring_alerts (status, detected_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_monitoring_alerts_one_active
    ON monitoring_alerts (fingerprint)
    WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_customer_payments_invoice ON customer_payments (invoice_id);
CREATE INDEX IF NOT EXISTS idx_bill_payments_bill ON bill_payments (bill_id);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON financial_transactions (transaction_date);

DROP TRIGGER IF EXISTS prevent_customer_delete;
CREATE TRIGGER prevent_customer_delete
BEFORE DELETE ON customers
BEGIN
    SELECT CASE
        WHEN COALESCE((SELECT allow_reset FROM maintenance_state WHERE id = 1), 0) != 1
        THEN RAISE(ABORT, 'customers cannot be deleted; archive them instead')
    END;
END;

DROP TRIGGER IF EXISTS prevent_invoice_delete;
CREATE TRIGGER prevent_invoice_delete
BEFORE DELETE ON customer_invoices
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM customer_payments WHERE invoice_id = OLD.id
        )
        THEN RAISE(ABORT, 'invoices with payments cannot be deleted')
    END;
END;

DROP TRIGGER IF EXISTS prevent_bill_delete;
CREATE TRIGGER prevent_bill_delete
BEFORE DELETE ON bills
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM bill_payments WHERE bill_id = OLD.id
        )
        THEN RAISE(ABORT, 'bills with payments cannot be deleted')
    END;
END;

DROP TRIGGER IF EXISTS prevent_transaction_delete;
CREATE TRIGGER prevent_transaction_delete
BEFORE DELETE ON financial_transactions
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM customer_payments WHERE financial_transaction_id = OLD.id
        )
        OR EXISTS (
            SELECT 1 FROM bill_payments WHERE financial_transaction_id = OLD.id
        )
        THEN RAISE(ABORT, 'linked financial transactions cannot be deleted')
    END;
END;

DROP TRIGGER IF EXISTS prevent_customer_payment_delete;
CREATE TRIGGER prevent_customer_payment_delete
BEFORE DELETE ON customer_payments
BEGIN
    SELECT CASE
        WHEN COALESCE((SELECT allow_reset FROM maintenance_state WHERE id = 1), 0) != 1
        THEN RAISE(ABORT, 'financial records cannot be deleted')
    END;
END;

DROP TRIGGER IF EXISTS prevent_bill_payment_delete;
CREATE TRIGGER prevent_bill_payment_delete
BEFORE DELETE ON bill_payments
BEGIN
    SELECT CASE
        WHEN COALESCE((SELECT allow_reset FROM maintenance_state WHERE id = 1), 0) != 1
        THEN RAISE(ABORT, 'financial records cannot be deleted')
    END;
END;

CREATE TRIGGER IF NOT EXISTS customer_payment_rules
BEFORE INSERT ON customer_payments
FOR EACH ROW
BEGIN
    SELECT CASE
        WHEN (
            SELECT transaction_type
            FROM financial_transactions
            WHERE id = NEW.financial_transaction_id
        ) IS NOT 'income'
        THEN RAISE(ABORT, 'customer payment requires an income transaction')
        WHEN (
            SELECT amount
            FROM financial_transactions
            WHERE id = NEW.financial_transaction_id
        ) IS NOT NEW.amount
        THEN RAISE(ABORT, 'payment amount must match the financial transaction')
        WHEN EXISTS (
            SELECT 1
            FROM bill_payments
            WHERE financial_transaction_id = NEW.financial_transaction_id
        )
        THEN RAISE(ABORT, 'financial transaction is already linked to a payment')
        WHEN NEW.amount > (
            SELECT customer_invoices.total_amount - COALESCE((
                SELECT SUM(customer_payments.amount)
                FROM customer_payments
                WHERE customer_payments.invoice_id = NEW.invoice_id
            ), 0)
            FROM customer_invoices
            WHERE customer_invoices.id = NEW.invoice_id
        )
        THEN RAISE(ABORT, 'payment exceeds the invoice outstanding balance')
    END;
END;

CREATE TRIGGER IF NOT EXISTS bill_payment_rules
BEFORE INSERT ON bill_payments
FOR EACH ROW
BEGIN
    SELECT CASE
        WHEN (
            SELECT transaction_type
            FROM financial_transactions
            WHERE id = NEW.financial_transaction_id
        ) IS NOT 'expense'
        THEN RAISE(ABORT, 'bill payment requires an expense transaction')
        WHEN (
            SELECT amount
            FROM financial_transactions
            WHERE id = NEW.financial_transaction_id
        ) IS NOT NEW.amount
        THEN RAISE(ABORT, 'payment amount must match the financial transaction')
        WHEN EXISTS (
            SELECT 1
            FROM customer_payments
            WHERE financial_transaction_id = NEW.financial_transaction_id
        )
        THEN RAISE(ABORT, 'financial transaction is already linked to a payment')
        WHEN NEW.amount > (
            SELECT bills.total_amount - COALESCE((
                SELECT SUM(bill_payments.amount)
                FROM bill_payments
                WHERE bill_payments.bill_id = NEW.bill_id
            ), 0)
            FROM bills
            WHERE bills.id = NEW.bill_id
        )
        THEN RAISE(ABORT, 'payment exceeds the bill outstanding balance')
    END;
END;
