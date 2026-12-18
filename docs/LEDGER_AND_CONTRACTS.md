# Ledger & Smart-Contract Loan Lifecycle Simulation

> **Simulation Notice:** Both the ledger and the smart-contract engine are **local Python + SQLite prototype simulations**. They are not deployed on Ethereum, Polygon, or any live public blockchain.

## 1. Hash-Linked Append-Only Ledger (`blockchain/ledger.py`)

- **Genesis Block (`block_index = 0`):** Automatically initialized with `previous_hash = "0" * 64`.
- **Block Hashing:** Each block computes:
  `SHA256(f"{block_index}|{timestamp}|{previous_hash}|{nonce}|{block_data_json}")`
  where `block_data_json` is canonical sorted JSON containing `tx_hash`, `event_type`, `contract_action`, `status`, `application_id`, `actor_id`, and `payload`.
- **Recorded Events:**
  - `IDENTITY_VERIFIED`
  - `APPLICATION_SUBMITTED`
  - `ML_RISK_ASSESSED`
  - `DOCUMENT_STORED`
  - `LENDER_APPROVED` / `LENDER_REJECTED`
  - `LOAN_DISBURSED`
  - `REPAYMENT_PAID` / `REPAYMENT_FAILED`
  - `INVALID_CONTRACT_ACTION`
  - `LOAN_COMPLETED`
- **Tampering Detection:** `verify_chain()` walks from Block #0 to the tip, verifying sequential `block_index`, `previous_hash == prev.current_hash`, recomputed SHA-256 hash equality, and `transactions.tx_hash` consistency. Admins can demonstrate this live using **Simulate Block Tampering** and **Restore Original Block**.

## 2. Smart-Contract State Machine (`blockchain/smart_contract.py`)

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: Borrower submits (Verified DID required)
    SUBMITTED --> APPROVED: Lender approves (with reason)
    SUBMITTED --> REJECTED: Lender rejects (with reason)
    APPROVED --> DISBURSED: Disbursement (Escrow >= Principal)
    DISBURSED --> REPAYING: Partial installment paid
    REPAYING --> REPAYING: Installment paid or failed
    DISBURSED --> COMPLETED: Final installment paid
    REPAYING --> COMPLETED: Final installment paid
```

### Enforced Invalid Conditions (Logged to Ledger as `rejected`)
- Approving a loan when the borrower's demo DID is not verified (`IDENTITY_NOT_VERIFIED`).
- Disbursing a loan that is still `SUBMITTED`, `REJECTED`, or already `DISBURSED` (`DISBURSEMENT_NOT_ALLOWED`).
- Disbursing when simulated escrow balance is below requested principal (`INSUFFICIENT_ESCROW_FUNDS`).
- Repaying before disbursement or after `COMPLETED` (`REPAYMENT_NOT_ALLOWED` / `ALREADY_FULLY_REPAID`).
- Underpayment or simulated wallet failure (`REPAYMENT_FAILED`).
