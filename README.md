# FinChain Trust — AI-Powered Blockchain-Based Smart Lending & Financial Trust Platform

> **SYNTHETIC PROTOTYPE DISCLAIMER:** This application is a hackathon prototype using **synthetic data only**. It does **not** connect to real banks, real payment rails, real credit bureaus, real Aadhaar/PAN/identity databases, or a deployed public blockchain. The ledger and smart contracts are local Python/SQLite simulations, and document storage defaults to a clearly labelled local content-addressed fallback unless a local IPFS node is connected.

## Overview

FinChain Trust demonstrates how five core technologies work together in a transparent digital lending workflow:

1. **Synthetic Demo Digital Identity & RBAC**: PBKDF2-SHA256 password hashing, HMAC-signed bearer tokens, role-based access (`borrower`, `lender`, `admin`), synthetic Decentralized Identifiers (`did:finchain:demo-...`), signed verifiable credential proofs, and input guards that block real Aadhaar/PAN formats.
2. **Explainable AI/ML Credit-Risk Scoring**: A `scikit-learn` Multinomial Logistic Regression pipeline trained on a reproducible 900-row synthetic credit dataset (`ai-model/train_model.py`), excluding all protected personal attributes and returning `Low` / `Medium` / `High` risk, a calibrated `0–100` risk score, and per-feature log-odds explanations.
3. **Tamper-Evident Hash-Linked Local Ledger**: Append-only SHA-256 hash-linked blocks persisted in SQLite (`blockchain/ledger.py`), starting from a Genesis block (`block_index = 0`), with full chain integrity verification and a reversible Admin tamper-detection demo.
4. **Smart-Contract Loan Lifecycle Simulation**: Deterministic state machine (`SUBMITTED -> APPROVED / REJECTED -> DISBURSED -> REPAYING -> COMPLETED`) enforcing preconditions (verified demo identity, approval required before disbursement, simulated escrow check, installment verification, and logging rejected/failed attempts to the ledger).
5. **Configurable IPFS Document Storage**: Connects to a local IPFS HTTP API (`IPFS_ENABLED=true`) when available, or automatically uses a clearly labelled local content-addressed store (`storage/objects/`) with SHA-256 integrity verification (`storage/document_store.py`).

## Project Structure

```text
finchain-smart-lending/
├── ai-model/                 # Synthetic dataset generator, trainer & explainable predictor
├── backend/                  # Flask REST API, auth/RBAC, synthetic seed data
├── blockchain/               # Hash-linked local ledger & smart-contract state machine
├── database/                 # SQLite schema (schema.sql) & DB initialization helpers
├── docs/                     # Architecture, DB schema, API, ML, Ledger, IPFS & Demo guides
├── frontend/                 # React + Vite navy-and-white fintech dashboard
├── storage/                  # IPFS HTTP client & local content-addressed fallback store
├── tests/                    # End-to-end pytest suite
└── README.md
```

## Windows Setup & Exact Run Instructions

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 20+** and `npm.cmd`

> **Windows PowerShell Note:** If PowerShell blocks `npm` with an ExecutionPolicy error on `npm.ps1`, use `npm.cmd` (or run commands in `cmd.exe`), as shown below.

### 1. Backend Setup (Terminal 1)

From the repository root (`finchain-smart-lending`):

```powershell
# Create virtual environment (if not already present)
python -m venv .venv

# Install Python dependencies
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Train the synthetic ML model and generate evaluation metrics
.\.venv\Scripts\python.exe ai-model\train_model.py

# Start the Flask REST API on http://127.0.0.1:5000
.\.venv\Scripts\python.exe -m backend.app
```

On first start, the backend automatically initializes `database/finchain.db`, creates the Genesis block, seeds synthetic demo accounts and sample loans, and verifies the ML model artifact.

### 2. Frontend Setup (Terminal 2)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the URL printed by Vite (typically `http://127.0.0.1:5173`). Vite automatically proxies `/api/*` requests to `http://127.0.0.1:5000`.

To create a production frontend bundle:

```powershell
cd frontend
npm.cmd run build
```

### 3. Run Automated Tests

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests\test_platform.py
```

## Pre-Seeded Synthetic Demo Credentials

All accounts use **synthetic demo data only**:

| Role | Email | Demo Password | Purpose |
| :--- | :--- | :--- | :--- |
| **Borrower** | `borrower@demo.finchain` | `BorrowerDemo!2026` | Verify DID, apply for loans, preview ML risk, upload docs, simulate repayments |
| **Lender** | `lender@demo.finchain` | `LenderDemo!2026` | Review queue, inspect ML explanations, approve/reject, disburse, simulate repayments |
| **Admin** | `admin@demo.finchain` | `AdminDemo!2026` | Platform KPIs, user management, audit logs, reversible ledger tamper demo |

You can also register new synthetic accounts on the login screen.

## Optional: Connecting a Local IPFS Node

By default, `IPFS_ENABLED` is `false` and documents are stored in `storage/objects/` with `local-sha256-...` identifiers and labelled `Local Fallback`. To connect an actual local Kubo/IPFS daemon running on port `5001`:

```powershell
$env:IPFS_ENABLED="true"
$env:IPFS_API_URL="http://127.0.0.1:5001/api/v0"
.\.venv\Scripts\python.exe -m backend.app
```

## Documentation Index

- [Architecture & System Workflow](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [REST API Reference](docs/API_REFERENCE.md)
- [AI/ML Methodology, Evaluation & Limitations](docs/ML_METHODOLOGY.md)
- [Ledger & Smart-Contract Simulation](docs/LEDGER_AND_CONTRACTS.md)
- [IPFS Setup & Local Fallback](docs/IPFS_AND_STORAGE.md)
- [Hackathon Demo Script & Test Guide](docs/DEMO_AND_TEST_GUIDE.md)

## Known Limitations

- **Simulation Only:** Ledger blocks and smart-contract rules run in Python + SQLite for demonstration transparency rather than on a public EVM/Solidity testnet.
- **Synthetic ML Training Data:** Credit-risk predictions come from a Logistic Regression model trained on 900 synthetic records and are **not** calibrated for real-world underwriting.
- **Local Auth Tokens:** Uses HMAC-SHA256 bearer tokens with a development fallback key unless `FINCHAIN_SECRET_KEY` is configured in the environment.
