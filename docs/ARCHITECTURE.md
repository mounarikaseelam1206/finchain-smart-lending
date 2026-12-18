# System Architecture & Workflow

## High-Level Component Architecture

```mermaid
flowchart LR
    UI["React Dashboard (Vite)"] -->|/api/* JSON & Multipart| API["Flask REST API (backend/app.py)"]
    API --> Auth["Auth, RBAC & Demo DID (backend/auth.py)"]
    API --> ML["Explainable ML Predictor (ai-model/predictor.py)"]
    API --> SC["Smart Contract Engine (blockchain/smart_contract.py)"]
    SC --> Ledger["SHA-256 Hash-Linked Ledger (blockchain/ledger.py)"]
    API --> Store["Document Store (storage/document_store.py)"]
    Store -->|IPFS_ENABLED=true| IPFS["Local IPFS Node (:5001)"]
    Store -->|Fallback| LocalFS["Local Content-Addressed Store (storage/objects)"]
    API --> DB["SQLite Database (database/finchain.db)"]
    Ledger --> DB
```

## End-to-End Lending Workflow

1. **Registration & Synthetic Demo Identity**: User registers as `borrower`, `lender`, or `admin`. Borrowers verify a synthetic demo identifier (e.g., `DEMO-MICRO-2026`), generating a `did:finchain:demo-...` identifier and HMAC-signed verifiable credential proof stored in `identity_credentials` and anchored as `IDENTITY_VERIFIED` on the ledger.
2. **Application Submission & AI/ML Assessment**: Borrower submits synthetic income, expenses, loan amount, tenure, employment type/years, existing debt, and repayment history. The Flask API invokes `CreditRiskPredictor.predict()`, persists the `ml_predictions` record, and appends `APPLICATION_SUBMITTED` + `ML_RISK_ASSESSED` blocks to the ledger.
3. **Lender Review & Decision**: Lender searches the queue, inspects borrower DID verification status, financial ratios, and per-feature ML risk explanations, then approves or rejects with a mandatory reason. `smart_contract.decide_application()` checks preconditions and appends `LENDER_APPROVED` or `LENDER_REJECTED`.
4. **Simulated Disbursement**: Lender invokes disbursement with a simulated escrow pool balance. The contract verifies `contract_state == 'APPROVED'`, verified DID, and sufficient escrow, generates a monthly reducing-balance EMI schedule in `repayments`, and records `LOAN_DISBURSED`.
5. **Simulated Repayments (Valid & Failed)**: Borrower or Lender executes installment payments. Valid payments update `repayments` and `total_repaid` (transitioning to `COMPLETED` on the final installment). Failed or underpaid attempts record `REPAYMENT_FAILED` on the ledger without corrupting state.
6. **Decentralized Document Storage**: Agreements or supporting files are uploaded, hashed with SHA-256, stored via IPFS HTTP API (if connected) or `local_fallback`, and anchored via `DOCUMENT_STORED`. Any retrieval can be verified against the stored SHA-256 digest.
7. **Tamper-Evident Audit**: Anyone can inspect blocks and run `/api/ledger/verify`. Admins can trigger a reversible tamper simulation (`/api/ledger/simulate-tamper`) to prove hash mismatches are immediately caught.
