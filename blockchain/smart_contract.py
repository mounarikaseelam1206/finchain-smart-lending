"""Executable Smart-Contract Loan Lifecycle Simulation.

NOTE: This module simulates smart-contract preconditions, state transitions,
disbursement rules, and repayment verification in Python + SQLite.
It is NOT a deployed EVM/Solidity contract on a live blockchain network.
"""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from blockchain.ledger import append_event, utc_now_iso

CONTRACT_NOTICE = (
    "Local Smart-Contract Simulation: Deterministic Python state machine enforcing "
    "loan lifecycle rules and recording outcomes on the local hash-linked ledger."
)


class ContractValidationError(Exception):
    """Raised when a smart-contract precondition fails."""

    def __init__(self, code: str, message: str, tx_record: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.tx_record = tx_record


def calculate_emi(principal: float, annual_rate_pct: float, tenure_months: int) -> float:
    if tenure_months <= 0:
        return round(principal, 2)
    monthly_rate = (annual_rate_pct / 100.0) / 12.0
    if monthly_rate <= 0:
        return round(principal / tenure_months, 2)
    factor = math.pow(1 + monthly_rate, tenure_months)
    emi = principal * monthly_rate * factor / (factor - 1)
    return round(emi, 2)


def _record_invalid_action(
    conn: sqlite3.Connection,
    application_id: Optional[int],
    actor_id: Optional[int],
    contract_action: str,
    code: str,
    reason: str,
) -> Dict[str, Any]:
    return append_event(
        conn=conn,
        event_type="INVALID_CONTRACT_ACTION",
        contract_action=contract_action,
        status="rejected",
        application_id=application_id,
        actor_id=actor_id,
        payload={"error_code": code, "reason": reason},
    )


def decide_application(
    conn: sqlite3.Connection,
    application_id: int,
    lender_id: int,
    decision: str,
    reason: str,
    interest_rate_pct: Optional[float] = None,
) -> Dict[str, Any]:
    decision_norm = (decision or "").strip().lower()
    reason_clean = (reason or "").strip()

    app = conn.execute(
        "SELECT * FROM loan_applications WHERE id = ?",
        (application_id,),
    ).fetchone()
    if app is None:
        raise ContractValidationError("APPLICATION_NOT_FOUND", f"Loan application {application_id} not found.")

    if decision_norm not in ("approved", "rejected"):
        tx = _record_invalid_action(
            conn, application_id, lender_id, "DECIDE_LOAN", "INVALID_DECISION", "Decision must be approved or rejected."
        )
        raise ContractValidationError("INVALID_DECISION", "Decision must be 'approved' or 'rejected'.", tx)

    if len(reason_clean) < 3:
        tx = _record_invalid_action(
            conn, application_id, lender_id, "DECIDE_LOAN", "MISSING_REASON", "A decision reason is required."
        )
        raise ContractValidationError("MISSING_REASON", "Please provide a clear reason (at least 3 characters).", tx)

    if app["contract_state"] != "SUBMITTED":
        tx = _record_invalid_action(
            conn,
            application_id,
            lender_id,
            "DECIDE_LOAN",
            "INVALID_CONTRACT_STATE",
            f"Cannot decide application in state {app['contract_state']}. Expected SUBMITTED.",
        )
        raise ContractValidationError(
            "INVALID_CONTRACT_STATE",
            f"Contract rejected decision: loan is already in state '{app['contract_state']}'.",
            tx,
        )

    if decision_norm == "approved":
        cred = conn.execute(
            "SELECT verification_status, did FROM identity_credentials WHERE user_id = ?",
            (app["borrower_id"],),
        ).fetchone()
        if cred is None or cred["verification_status"] != "verified":
            tx = _record_invalid_action(
                conn,
                application_id,
                lender_id,
                "APPROVE_LOAN",
                "IDENTITY_NOT_VERIFIED",
                "Borrower demo digital identity is not verified.",
            )
            raise ContractValidationError(
                "IDENTITY_NOT_VERIFIED",
                "Contract rejected approval: borrower demo identity must be verified first.",
                tx,
            )

    now = utc_now_iso()
    new_state = "APPROVED" if decision_norm == "approved" else "REJECTED"
    new_status = "approved" if decision_norm == "approved" else "rejected"

    rate = float(interest_rate_pct) if interest_rate_pct is not None else float(app["interest_rate_pct"])
    emi = calculate_emi(float(app["amount"]), rate, int(app["tenure_months"]))
    total_repayable = round(emi * int(app["tenure_months"]), 2)

    conn.execute(
        """
        UPDATE loan_applications
        SET status = ?, contract_state = ?, interest_rate_pct = ?, emi_amount = ?, total_repayable = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_status, new_state, rate, emi, total_repayable, now, application_id),
    )
    conn.execute(
        """
        INSERT INTO lender_decisions (application_id, lender_id, decision, reason, decided_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (application_id, lender_id, decision_norm, reason_clean, now),
    )
    conn.commit()

    event_type = "LENDER_APPROVED" if decision_norm == "approved" else "LENDER_REJECTED"
    tx = append_event(
        conn=conn,
        event_type=event_type,
        contract_action="DECIDE_LOAN",
        status="confirmed",
        application_id=application_id,
        actor_id=lender_id,
        payload={
            "decision": decision_norm,
            "reason": reason_clean,
            "new_contract_state": new_state,
            "interest_rate_pct": rate,
            "emi_amount": emi,
            "total_repayable": total_repayable,
        },
    )

    return {
        "application_id": application_id,
        "decision": decision_norm,
        "contract_state": new_state,
        "status": new_status,
        "emi_amount": emi,
        "total_repayable": total_repayable,
        "transaction": tx,
    }


def disburse_loan(
    conn: sqlite3.Connection,
    application_id: int,
    actor_id: int,
    simulated_escrow_balance: Optional[float] = None,
) -> Dict[str, Any]:
    app = conn.execute(
        "SELECT * FROM loan_applications WHERE id = ?",
        (application_id,),
    ).fetchone()
    if app is None:
        raise ContractValidationError("APPLICATION_NOT_FOUND", f"Loan application {application_id} not found.")

    if app["contract_state"] != "APPROVED":
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "DISBURSE_LOAN",
            "DISBURSEMENT_NOT_ALLOWED",
            f"Cannot disburse loan in state '{app['contract_state']}'. Loan must be APPROVED.",
        )
        raise ContractValidationError(
            "DISBURSEMENT_NOT_ALLOWED",
            f"Smart contract blocked disbursement: loan state is '{app['contract_state']}', expected 'APPROVED'.",
            tx,
        )

    cred = conn.execute(
        "SELECT verification_status FROM identity_credentials WHERE user_id = ?",
        (app["borrower_id"],),
    ).fetchone()
    if cred is None or cred["verification_status"] != "verified":
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "DISBURSE_LOAN",
            "IDENTITY_REVOKED",
            "Borrower demo identity is not verified at disbursement time.",
        )
        raise ContractValidationError(
            "IDENTITY_REVOKED",
            "Smart contract blocked disbursement: borrower demo identity is not verified.",
            tx,
        )

    principal = float(app["amount"])
    if simulated_escrow_balance is not None and float(simulated_escrow_balance) < principal:
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "DISBURSE_LOAN",
            "INSUFFICIENT_ESCROW_FUNDS",
            f"Simulated escrow balance {simulated_escrow_balance} is below requested principal {principal}.",
        )
        raise ContractValidationError(
            "INSUFFICIENT_ESCROW_FUNDS",
            f"Smart contract blocked disbursement: simulated escrow balance ({simulated_escrow_balance}) is less than loan amount ({principal}).",
            tx,
        )

    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat()
    tenure = int(app["tenure_months"])
    rate = float(app["interest_rate_pct"])
    emi = float(app["emi_amount"]) or calculate_emi(principal, rate, tenure)
    total_repayable = float(app["total_repayable"]) or round(emi * tenure, 2)

    # Clear any prior scheduled rows just in case, then build full schedule
    conn.execute("DELETE FROM repayments WHERE application_id = ?", (application_id,))
    remaining_total = total_repayable
    for i in range(1, tenure + 1):
        due_dt = now_dt + timedelta(days=30 * i)
        due_amt = emi if i < tenure else round(max(remaining_total, 0.01), 2)
        remaining_total = round(remaining_total - due_amt, 2)
        conn.execute(
            """
            INSERT INTO repayments (application_id, installment_number, due_date, amount_due, amount_paid, status, created_at)
            VALUES (?, ?, ?, ?, 0, 'scheduled', ?)
            """,
            (application_id, i, due_dt.date().isoformat(), due_amt, now),
        )

    conn.execute(
        """
        UPDATE loan_applications
        SET status = 'disbursed', contract_state = 'DISBURSED', emi_amount = ?, total_repayable = ?,
            disbursed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (emi, total_repayable, now, now, application_id),
    )
    conn.commit()

    tx = append_event(
        conn=conn,
        event_type="LOAN_DISBURSED",
        contract_action="DISBURSE_LOAN",
        status="confirmed",
        application_id=application_id,
        actor_id=actor_id,
        payload={
            "principal_simulated": principal,
            "emi_amount": emi,
            "tenure_months": tenure,
            "total_repayable": total_repayable,
            "simulation": True,
        },
    )

    return {
        "application_id": application_id,
        "contract_state": "DISBURSED",
        "status": "disbursed",
        "disbursed_amount": principal,
        "emi_amount": emi,
        "total_repayable": total_repayable,
        "installments_created": tenure,
        "transaction": tx,
    }


def process_repayment(
    conn: sqlite3.Connection,
    application_id: int,
    actor_id: int,
    amount: Optional[float] = None,
    simulate_failure: bool = False,
    failure_reason: str = "",
) -> Dict[str, Any]:
    app = conn.execute(
        "SELECT * FROM loan_applications WHERE id = ?",
        (application_id,),
    ).fetchone()
    if app is None:
        raise ContractValidationError("APPLICATION_NOT_FOUND", f"Loan application {application_id} not found.")

    if app["contract_state"] not in ("DISBURSED", "REPAYING"):
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "REPAY_INSTALLMENT",
            "REPAYMENT_NOT_ALLOWED",
            f"Cannot process repayment when contract state is '{app['contract_state']}'.",
        )
        raise ContractValidationError(
            "REPAYMENT_NOT_ALLOWED",
            f"Smart contract rejected repayment: loan state is '{app['contract_state']}'. Expected DISBURSED or REPAYING.",
            tx,
        )

    next_inst = conn.execute(
        """
        SELECT * FROM repayments
        WHERE application_id = ? AND status IN ('scheduled', 'failed')
        ORDER BY installment_number ASC
        LIMIT 1
        """,
        (application_id,),
    ).fetchone()

    if next_inst is None:
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "REPAY_INSTALLMENT",
            "ALREADY_FULLY_REPAID",
            "All scheduled installments have already been paid.",
        )
        raise ContractValidationError(
            "ALREADY_FULLY_REPAID",
            "Smart contract rejected repayment: loan is already fully repaid.",
            tx,
        )

    due_amount = float(next_inst["amount_due"])
    pay_amount = float(amount) if amount is not None else due_amount

    if pay_amount <= 0:
        tx = _record_invalid_action(
            conn,
            application_id,
            actor_id,
            "REPAY_INSTALLMENT",
            "INVALID_AMOUNT",
            f"Repayment amount ({pay_amount}) must be greater than zero.",
        )
        raise ContractValidationError("INVALID_AMOUNT", "Repayment amount must be greater than 0.", tx)

    now = utc_now_iso()

    # Check simulated payment failure or underpayment condition
    if simulate_failure or pay_amount + 0.01 < due_amount:
        reason = (
            failure_reason.strip()
            if failure_reason and failure_reason.strip()
            else (
                "Simulated insufficient demo wallet balance"
                if simulate_failure
                else f"Insufficient installment amount: paid {pay_amount:.2f}, required {due_amount:.2f}"
            )
        )
        tx = append_event(
            conn=conn,
            event_type="REPAYMENT_FAILED",
            contract_action="REPAY_INSTALLMENT",
            status="rejected",
            application_id=application_id,
            actor_id=actor_id,
            payload={
                "installment_number": next_inst["installment_number"],
                "attempted_amount": round(pay_amount, 2),
                "required_amount": due_amount,
                "reason": reason,
            },
        )
        conn.execute(
            """
            UPDATE repayments
            SET status = 'failed', failure_reason = ?, tx_hash = ?
            WHERE id = ?
            """,
            (reason, tx["tx_hash"], next_inst["id"]),
        )
        conn.execute(
            "UPDATE loan_applications SET updated_at = ? WHERE id = ?",
            (now, application_id),
        )
        conn.commit()
        return {
            "success": False,
            "application_id": application_id,
            "installment_number": next_inst["installment_number"],
            "status": "failed",
            "failure_reason": reason,
            "contract_state": app["contract_state"],
            "transaction": tx,
        }

    # Valid repayment
    tx = append_event(
        conn=conn,
        event_type="REPAYMENT_PAID",
        contract_action="REPAY_INSTALLMENT",
        status="confirmed",
        application_id=application_id,
        actor_id=actor_id,
        payload={
            "installment_number": next_inst["installment_number"],
            "amount_paid": round(pay_amount, 2),
            "amount_due": due_amount,
        },
    )

    conn.execute(
        """
        UPDATE repayments
        SET status = 'paid', amount_paid = ?, failure_reason = '', tx_hash = ?, paid_at = ?
        WHERE id = ?
        """,
        (round(pay_amount, 2), tx["tx_hash"], now, next_inst["id"]),
    )

    new_total_repaid = round(float(app["total_repaid"]) + pay_amount, 2)
    remaining_row = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM repayments
        WHERE application_id = ? AND status != 'paid'
        """,
        (application_id,),
    ).fetchone()
    remaining_cnt = int(remaining_row["cnt"])

    if remaining_cnt == 0:
        new_contract_state = "COMPLETED"
        new_app_status = "completed"
    else:
        new_contract_state = "REPAYING"
        new_app_status = "repaying"

    conn.execute(
        """
        UPDATE loan_applications
        SET total_repaid = ?, contract_state = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_total_repaid, new_contract_state, new_app_status, now, application_id),
    )
    conn.commit()

    completion_tx = None
    if new_contract_state == "COMPLETED":
        completion_tx = append_event(
            conn=conn,
            event_type="LOAN_COMPLETED",
            contract_action="COMPLETE_LOAN",
            status="confirmed",
            application_id=application_id,
            actor_id=actor_id,
            payload={
                "total_repaid": new_total_repaid,
                "total_repayable": float(app["total_repayable"]),
            },
        )

    return {
        "success": True,
        "application_id": application_id,
        "installment_number": next_inst["installment_number"],
        "amount_paid": round(pay_amount, 2),
        "total_repaid": new_total_repaid,
        "remaining_installments": remaining_cnt,
        "contract_state": new_contract_state,
        "status": new_app_status,
        "transaction": tx,
        "completion_transaction": completion_tx,
    }
