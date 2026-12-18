# Database Schema (`database/schema.sql`)

The platform uses SQLite with foreign key enforcement (`PRAGMA foreign_keys = ON`), `CHECK` constraints, and parameterized queries across all modules.

## Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o| identity_credentials : "has"
    users ||--o{ loan_applications : "submits"
    loan_applications ||--o{ ml_predictions : "assessed_by"
    loan_applications ||--o{ lender_decisions : "decided_by"
    loan_applications ||--o{ repayments : "scheduled_for"
    loan_applications ||--o{ documents : "attaches"
    blocks ||--o{ transactions : "contains"
    loan_applications ||--o{ transactions : "referenced_in"
    users ||--o{ audit_logs : "logged_in"
```

## Tables Summary

| Table | Purpose | Key Constraints |
| :--- | :--- | :--- |
| `users` | Accounts for `borrower`, `lender`, `admin` | Unique `email`, `role IN (...)`, `is_active IN (0,1)` |
| `identity_credentials` | Synthetic demo DIDs & signed verifiable proofs | Unique `user_id` & `did`, `verification_status IN ('pending','verified','revoked')` |
| `loan_applications` | Synthetic financial inputs, EMI, contract state | `amount > 0`, `tenure_months BETWEEN 3 AND 60`, `contract_state` enum |
| `ml_predictions` | Risk category (`Low`/`Medium`/`High`), score, explanations | FK to `loan_applications` |
| `lender_decisions` | Recorded approval/rejection and mandatory reason | `decision IN ('approved','rejected')` |
| `repayments` | Scheduled, paid, and failed installment records | `status IN ('scheduled','paid','failed')` |
| `documents` | Uploaded agreements/proofs, CID, SHA-256, storage mode | `storage_mode IN ('ipfs','local_fallback')` |
| `blocks` | Append-only SHA-256 hash-linked ledger blocks | Primary key `block_index`, `previous_hash`, `current_hash` |
| `transactions` | Event & contract action records linked to `blocks` | Unique `tx_hash`, `status IN ('confirmed','rejected')` |
| `audit_logs` | Security and governance audit trail | `status IN ('success','denied','error')` |
