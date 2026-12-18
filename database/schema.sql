PRAGMA foreign_keys = ON;

-- Users table: stores borrowers, lenders, and platform administrators
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('borrower', 'lender', 'admin')),
    organization TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL
);

-- Demo digital identity credentials (synthetic only; no real ID documents)
CREATE TABLE IF NOT EXISTS identity_credentials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    did TEXT NOT NULL UNIQUE,
    verification_status TEXT NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending', 'verified', 'revoked')),
    credential_type TEXT NOT NULL DEFAULT 'SyntheticDemoCredential',
    synthetic_id_ref TEXT NOT NULL,
    persona_category TEXT NOT NULL DEFAULT 'micro_enterprise',
    proof_signature TEXT NOT NULL,
    proof_payload_json TEXT NOT NULL,
    verified_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Loan applications submitted by borrowers
CREATE TABLE IF NOT EXISTS loan_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    borrower_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    tenure_months INTEGER NOT NULL CHECK (tenure_months >= 3 AND tenure_months <= 60),
    purpose TEXT NOT NULL,
    monthly_income REAL NOT NULL CHECK (monthly_income >= 0),
    monthly_expenses REAL NOT NULL CHECK (monthly_expenses >= 0),
    employment_type TEXT NOT NULL CHECK (employment_type IN ('salaried', 'self_employed', 'micro_enterprise', 'student_part_time')),
    employment_years REAL NOT NULL CHECK (employment_years >= 0),
    existing_debt REAL NOT NULL DEFAULT 0 CHECK (existing_debt >= 0),
    past_loans_count INTEGER NOT NULL DEFAULT 0 CHECK (past_loans_count >= 0),
    on_time_repayments_pct REAL NOT NULL DEFAULT 100 CHECK (on_time_repayments_pct >= 0 AND on_time_repayments_pct <= 100),
    status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'under_review', 'approved', 'rejected', 'disbursed', 'repaying', 'completed')),
    contract_state TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK (contract_state IN ('SUBMITTED', 'APPROVED', 'REJECTED', 'DISBURSED', 'REPAYING', 'COMPLETED')),
    interest_rate_pct REAL NOT NULL DEFAULT 12.0,
    emi_amount REAL NOT NULL DEFAULT 0,
    total_repayable REAL NOT NULL DEFAULT 0,
    total_repaid REAL NOT NULL DEFAULT 0,
    disbursed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (borrower_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Explainable ML risk predictions tied to loan applications
CREATE TABLE IF NOT EXISTS ml_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    risk_category TEXT NOT NULL CHECK (risk_category IN ('Low', 'Medium', 'High')),
    risk_score REAL NOT NULL CHECK (risk_score >= 0 AND risk_score <= 100),
    approval_probability REAL NOT NULL CHECK (approval_probability >= 0 AND approval_probability <= 1),
    model_version TEXT NOT NULL,
    explanations_json TEXT NOT NULL,
    feature_snapshot_json TEXT NOT NULL,
    disclaimer TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES loan_applications(id) ON DELETE CASCADE
);

-- Lender approval or rejection decisions
CREATE TABLE IF NOT EXISTS lender_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    lender_id INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    reason TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES loan_applications(id) ON DELETE CASCADE,
    FOREIGN KEY (lender_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Simulated repayment installments & history
CREATE TABLE IF NOT EXISTS repayments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    installment_number INTEGER NOT NULL,
    due_date TEXT NOT NULL,
    amount_due REAL NOT NULL CHECK (amount_due > 0),
    amount_paid REAL NOT NULL DEFAULT 0 CHECK (amount_paid >= 0),
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'paid', 'failed')),
    failure_reason TEXT DEFAULT '',
    tx_hash TEXT DEFAULT '',
    paid_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES loan_applications(id) ON DELETE CASCADE
);

-- Supporting documents & loan agreements stored in IPFS or local content-addressed fallback
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    uploaded_by INTEGER NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size INTEGER NOT NULL CHECK (file_size >= 0),
    doc_type TEXT NOT NULL DEFAULT 'loan_agreement',
    cid TEXT NOT NULL,
    sha256_hash TEXT NOT NULL,
    storage_mode TEXT NOT NULL CHECK (storage_mode IN ('ipfs', 'local_fallback')),
    storage_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES loan_applications(id) ON DELETE CASCADE,
    FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE CASCADE
);

-- Append-only hash-linked ledger blocks (local prototype simulation)
CREATE TABLE IF NOT EXISTS blocks (
    block_index INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    current_hash TEXT NOT NULL,
    nonce INTEGER NOT NULL DEFAULT 0,
    block_data_json TEXT NOT NULL
);

-- Ledger transactions linked to blocks and applications
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_index INTEGER NOT NULL,
    tx_hash TEXT NOT NULL UNIQUE,
    application_id INTEGER,
    actor_id INTEGER,
    event_type TEXT NOT NULL,
    contract_action TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'rejected')),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (block_index) REFERENCES blocks(block_index) ON DELETE CASCADE,
    FOREIGN KEY (application_id) REFERENCES loan_applications(id) ON DELETE SET NULL,
    FOREIGN KEY (actor_id) REFERENCES users(id) ON DELETE SET NULL
);

-- Platform audit logs for compliance & admin monitoring
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    user_role TEXT NOT NULL DEFAULT 'system',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'success' CHECK (status IN ('success', 'denied', 'error')),
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_loan_apps_borrower ON loan_applications(borrower_id);
CREATE INDEX IF NOT EXISTS idx_loan_apps_status ON loan_applications(status);
CREATE INDEX IF NOT EXISTS idx_ml_predictions_app ON ml_predictions(application_id);
CREATE INDEX IF NOT EXISTS idx_repayments_app ON repayments(application_id);
CREATE INDEX IF NOT EXISTS idx_documents_app ON documents(application_id);
CREATE INDEX IF NOT EXISTS idx_transactions_app ON transactions(application_id);
CREATE INDEX IF NOT EXISTS idx_transactions_block ON transactions(block_index);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at);
