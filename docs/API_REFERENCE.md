# REST API Reference

Base URL: `http://127.0.0.1:5000` (proxied via `/api` in Vite dev mode).  
Authenticated endpoints expect header: `Authorization: Bearer <token>`.

## Health & Storage
- `GET /api/health` — Public health check returning ledger integrity summary, block count, and storage mode (`ipfs` or `local_fallback`).
- `GET /api/storage/status` *(Auth)* — Live IPFS connectivity vs local fallback status.

## Authentication & Synthetic Demo Identity
- `POST /api/auth/register` — Body: `{ full_name, email, password, role, organization? }`. Returns `{ token, user, identity }`.
- `POST /api/auth/login` — Body: `{ email, password }`. Returns `{ token, user, identity }`.
- `POST /api/auth/logout` *(Auth)* — Logs audit event for session termination.
- `GET /api/auth/me` *(Auth)* — Returns current user and signed credential verification check.
- `POST /api/identity/verify` *(Auth)* — Body: `{ synthetic_id_ref, persona_category, attestation_accepted }`. Rejects real Aadhaar/PAN patterns; issues signed `did:finchain:demo-...` proof and records `IDENTITY_VERIFIED` on ledger.

## AI/ML Scoring & Model Card
- `GET /api/ml/info` *(Auth)* — Returns training dataset summary, evaluation metrics (`accuracy`, `macro_f1`, `roc_auc_ovr`, `confusion_matrix`), excluded attributes, sample cases, and limitations.
- `POST /api/ml/preview` *(Auth)* — Body: loan financial features. Returns risk category, risk score (`0-100`), approval probability, and top 5 per-feature explanations without persisting an application.

## Loan Applications & Smart Contract Actions
- `POST /api/applications` *(Role: `borrower`, verified demo DID required)* — Submits loan application, persists ML prediction, and records `APPLICATION_SUBMITTED` + `ML_RISK_ASSESSED` on ledger.
- `GET /api/applications` *(Auth)* — Borrowers see only their own applications; Lenders/Admins see all with optional `?search=&status=&risk=` query parameters.
- `GET /api/applications/<id>` *(Auth)* — Full detail (borrower identity, ML assessment, lender decisions, repayment schedule, documents, and ledger timeline). Borrowers cannot access other borrowers' applications.
- `POST /api/applications/<id>/decision` *(Role: `lender` | `admin`)* — Body: `{ decision: "approved" | "rejected", reason, interest_rate_pct? }`.
- `POST /api/applications/<id>/disburse` *(Role: `lender` | `admin`)* — Body: `{ simulated_escrow_balance? }`. Validates `APPROVED` state, verified DID, and escrow balance; creates EMI schedule.
- `POST /api/applications/<id>/repay` *(Auth; borrower owns loan)* — Body: `{ amount?, simulate_failure?, failure_reason? }`. Processes valid installment or logs `REPAYMENT_FAILED`.

## Documents (IPFS / Local Fallback)
- `POST /api/applications/<id>/documents` *(Auth; owner or lender/admin)* — Accepts `multipart/form-data` (`file`, `doc_type`) or JSON (`filename`, `content`, `doc_type`). Computes SHA-256, stores via IPFS or `local_fallback`, and logs `DOCUMENT_STORED`.
- `GET /api/documents/<doc_id>/download` *(Auth)* — Retrieves document bytes from IPFS or local fallback.
- `GET /api/documents/<doc_id>/verify` *(Auth)* — Recomputes SHA-256 of stored bytes and compares against database digest.

## Ledger & Integrity Verification
- `GET /api/ledger/blocks` *(Auth)* — Lists hash-linked blocks (optional `?application_id=`). Borrowers see only their own application blocks + genesis.
- `GET /api/ledger/verify` *(Auth)* — Validates block sequence, `previous_hash` links, recomputed SHA-256 block hashes, and transaction hash linkage.
- `POST /api/ledger/simulate-tamper` *(Role: `admin`)* — Alters a non-genesis block's `block_data_json` in SQLite (after saving a local backup) to demonstrate real tamper detection.
- `POST /api/ledger/restore-tamper` *(Role: `admin`)* — Restores the backed-up original block data.

## Administrator Governance
- `GET /api/admin/overview` *(Role: `admin`)* — Platform totals, ledger status, and storage status.
- `GET /api/admin/users` *(Role: `admin`)* — Lists all users with DID verification status.
- `PATCH /api/admin/users/<id>/status` *(Role: `admin`)* — Body: `{ is_active: boolean }`.
- `GET /api/admin/audit-logs` *(Role: `admin`)* — Returns chronological audit log entries.
