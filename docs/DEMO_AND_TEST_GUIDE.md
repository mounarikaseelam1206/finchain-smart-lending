# Hackathon Demo Script & Automated Test Guide

## Automated Test Suite

Run the full `pytest` suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests\test_platform.py
```

The test suite verifies:
- Registration, login, logout, and blocking real Aadhaar/PAN ID patterns
- Role-based access control (borrower isolation, lender/admin restrictions)
- Trained ML risk predictions (`Low`/`Medium`/`High`) and per-feature explanations
- Valid & invalid smart-contract disbursement and repayment transitions
- Hash-linked ledger integrity verification and real SQLite block tampering detection
- Document upload, CID storage, retrieval, and SHA-256 mismatch detection

---

## 9-Step Live Hackathon Walkthrough

1. **Register Synthetic Borrower & Lender:**
   - Open the web app (`http://127.0.0.1:5173`). Register a new borrower (e.g., `maya@demo.finchain`, role `borrower`) or sign in with quick-fill `borrower@demo.finchain`.
2. **Verify Demo Digital Identity:**
   - In **Borrower Dashboard -> Step 1**, enter `DEMO-MICRO-2026`, select `micro_enterprise`, and click **Verify Synthetic Demo Identity** (optionally show that entering `1234-5678-9012` is rejected).
3. **Submit Loan Application & Generate ML Assessment:**
   - Fill synthetic financial details (e.g., amount `3000`, tenure `3` months, income `4500`, expenses `1500`, on-time repayments `96%`).
   - Click **Preview AI/ML Risk Score** to show live risk + explanations, then click **Submit Application to Ledger**.
4. **Log In as Lender & Approve/Reject:**
   - Log out and sign in as Lender (`lender@demo.finchain` / `LenderDemo!2026`).
   - Locate the new application in **Lender Review Queue**, inspect borrower DID status & ML factors, enter a decision reason, and click **Approve Loan**.
5. **Simulate Disbursement & Successful Repayment:**
   - Click **Execute Contract Disbursement** (with escrow `25000`) to generate the 3-month EMI schedule.
   - Click **Pay Next Installment (Valid)** to record `REPAYMENT_PAID` on the ledger.
6. **Simulate Failed Repayment & Invalid Contract Action:**
   - Click **Simulate Failed Payment** to record a `failed` installment and `REPAYMENT_FAILED` transaction.
   - Click **Test Invalid Low-Escrow Disbursement** (or try disbursing again) to show the smart contract blocking invalid state transitions and logging `INVALID_CONTRACT_ACTION`.
7. **Inspect Ledger & Tamper Validation:**
   - Log in as Admin (`admin@demo.finchain` / `AdminDemo!2026`) and open **Ledger & Tamper Check**.
   - Click **Verify Chain Integrity** (green pass), then **Simulate Block Tampering** (immediately catches SHA-256 hash mismatch), then **Restore Original Block** (green pass restored).
8. **Upload, Retrieve & Verify Loan Document:**
   - Open an application in **Loan Applications**, click **Store Sample Agreement & Compute CID** (or upload a file), inspect its CID and storage mode (`Local Fallback` or `IPFS Node`), click **Retrieve**, and click **Verify Hash**.
9. **Inspect Final Admin Dashboard & Audit History:**
   - Open **Admin Governance** to review platform KPIs, storage status, user management, and chronological audit logs.
