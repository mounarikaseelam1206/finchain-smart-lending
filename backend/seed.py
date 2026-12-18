"""Idempotent synthetic seed data for FinChain Smart Lending hackathon demo."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend.auth import build_signed_credential_proof, hash_password
from blockchain.ledger import append_event, ensure_genesis_block
from blockchain.smart_contract import decide_application, disburse_loan, process_repayment
from database.db import log_audit


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed_demo_data(conn: sqlite3.Connection, predictor: Any, doc_store: Any) -> bool:
    ensure_genesis_block(conn)
    existing = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
    if int(existing["cnt"]) > 0:
        return False

    now = _utc_now()
    demo_users = [
        (
            "Aarav Sharma (Demo Borrower)",
            "borrower@demo.finchain",
            hash_password("BorrowerDemo!2026"),
            "borrower",
            "GreenLeaf Micro-Craft (Synthetic)",
        ),
        (
            "Priya Nair (Demo Lender)",
            "lender@demo.finchain",
            hash_password("LenderDemo!2026"),
            "lender",
            "FinChain Community Credit Pool (Synthetic)",
        ),
        (
            "Rohan Verma (Demo Admin)",
            "admin@demo.finchain",
            hash_password("AdminDemo!2026"),
            "admin",
            "FinChain Platform Governance (Synthetic)",
        ),
    ]

    user_ids = {}
    for full_name, email, pw_hash, role, org in demo_users:
        cur = conn.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, organization, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (full_name, email, pw_hash, role, org, now),
        )
        user_ids[role] = cur.lastrowid
    conn.commit()

    # Create synthetic demo identities for seeded users
    identities = [
        (user_ids["borrower"], "did:finchain:demo-borrower-001", "Aarav Sharma (Demo Borrower)", "borrower", "DEMO-MICRO-1001", "micro_enterprise"),
        (user_ids["lender"], "did:finchain:demo-lender-001", "Priya Nair (Demo Lender)", "lender", "DEMO-LEND-2001", "community_lender"),
        (user_ids["admin"], "did:finchain:demo-admin-001", "Rohan Verma (Demo Admin)", "admin", "DEMO-ADMIN-3001", "platform_admin"),
    ]
    for uid, did, name, role, ref, persona in identities:
        payload_json, sig = build_signed_credential_proof(uid, did, name, role, ref, persona, now)
        conn.execute(
            """
            INSERT INTO identity_credentials (
                user_id, did, verification_status, credential_type, synthetic_id_ref,
                persona_category, proof_signature, proof_payload_json, verified_at, created_at
            )
            VALUES (?, ?, 'verified', 'SyntheticDemoCredential', ?, ?, ?, ?, ?, ?)
            """,
            (uid, did, ref, persona, sig, payload_json, now, now),
        )
    conn.commit()

    # Sample Application 1: Disbursed & partially repaid loan (demonstrates full lifecycle)
    app1_data = {
        "monthly_income": 4600.0,
        "monthly_expenses": 1750.0,
        "requested_amount": 6000.0,
        "tenure_months": 12,
        "employment_type": "micro_enterprise",
        "employment_years": 4.5,
        "existing_debt": 900.0,
        "past_loans_count": 2,
        "on_time_repayments_pct": 95.0,
    }
    cur1 = conn.execute(
        """
        INSERT INTO loan_applications (
            borrower_id, amount, tenure_months, purpose, monthly_income, monthly_expenses,
            employment_type, employment_years, existing_debt, past_loans_count,
            on_time_repayments_pct, status, contract_state, interest_rate_pct, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', 'SUBMITTED', 11.5, ?, ?)
        """,
        (
            user_ids["borrower"],
            app1_data["requested_amount"],
            app1_data["tenure_months"],
            "Solar sewing equipment expansion (Synthetic Demo)",
            app1_data["monthly_income"],
            app1_data["monthly_expenses"],
            app1_data["employment_type"],
            app1_data["employment_years"],
            app1_data["existing_debt"],
            app1_data["past_loans_count"],
            app1_data["on_time_repayments_pct"],
            now,
            now,
        ),
    )
    app1_id = cur1.lastrowid
    conn.commit()

    append_event(
        conn,
        event_type="APPLICATION_SUBMITTED",
        contract_action="SUBMIT_APPLICATION",
        status="confirmed",
        application_id=app1_id,
        actor_id=user_ids["borrower"],
        payload={"amount": app1_data["requested_amount"], "tenure_months": app1_data["tenure_months"]},
    )

    pred1 = predictor.predict(app1_data)
    conn.execute(
        """
        INSERT INTO ml_predictions (
            application_id, risk_category, risk_score, approval_probability, model_version,
            explanations_json, feature_snapshot_json, disclaimer, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            app1_id,
            pred1["risk_category"],
            pred1["risk_score"],
            pred1["approval_probability"],
            pred1["model_version"],
            json.dumps(pred1["explanations"]),
            json.dumps(pred1["engineered_features"]),
            pred1["disclaimer"],
            now,
        ),
    )
    conn.commit()

    append_event(
        conn,
        event_type="ML_RISK_ASSESSED",
        contract_action="RECORD_RISK_SCORE",
        status="confirmed",
        application_id=app1_id,
        actor_id=user_ids["borrower"],
        payload={"risk_category": pred1["risk_category"], "risk_score": pred1["risk_score"]},
    )

    # Store sample agreement document
    agreement_bytes = (
        "FINCHAIN SMART LENDING - SYNTHETIC DEMO LOAN AGREEMENT\n"
        "Borrower DID: did:finchain:demo-borrower-001\n"
        "Principal (Simulated): 6000.00 DEMO-TOKENS\n"
        "Tenure: 12 Months | Interest Rate: 11.5% p.a. (Simulated)\n"
        "Notice: Prototype demonstration record only. No real funds or obligations.\n"
    ).encode("utf-8")
    stored_doc = doc_store.store_bytes("demo_loan_agreement_app1.txt", agreement_bytes)
    conn.execute(
        """
        INSERT INTO documents (
            application_id, uploaded_by, filename, mime_type, file_size, doc_type,
            cid, sha256_hash, storage_mode, storage_path, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            app1_id,
            user_ids["borrower"],
            "demo_loan_agreement_app1.txt",
            "text/plain",
            stored_doc["file_size"],
            "loan_agreement",
            stored_doc["cid"],
            stored_doc["sha256_hash"],
            stored_doc["storage_mode"],
            stored_doc["storage_path"],
            now,
        ),
    )
    conn.commit()

    append_event(
        conn,
        event_type="DOCUMENT_STORED",
        contract_action="STORE_DOCUMENT_HASH",
        status="confirmed",
        application_id=app1_id,
        actor_id=user_ids["borrower"],
        payload={
            "filename": "demo_loan_agreement_app1.txt",
            "cid": stored_doc["cid"],
            "sha256_hash": stored_doc["sha256_hash"],
            "storage_mode": stored_doc["storage_mode"],
        },
    )

    decide_application(
        conn,
        application_id=app1_id,
        lender_id=user_ids["lender"],
        decision="approved",
        reason="Strong on-time demo repayment rate and verified synthetic DID.",
        interest_rate_pct=11.5,
    )
    disburse_loan(conn, application_id=app1_id, actor_id=user_ids["lender"], simulated_escrow_balance=50000.0)
    process_repayment(conn, application_id=app1_id, actor_id=user_ids["borrower"])

    # Sample Application 2: Pending lender review
    app2_data = {
        "monthly_income": 2500.0,
        "monthly_expenses": 1600.0,
        "requested_amount": 8500.0,
        "tenure_months": 24,
        "employment_type": "self_employed",
        "employment_years": 2.0,
        "existing_debt": 3200.0,
        "past_loans_count": 1,
        "on_time_repayments_pct": 80.0,
    }
    cur2 = conn.execute(
        """
        INSERT INTO loan_applications (
            borrower_id, amount, tenure_months, purpose, monthly_income, monthly_expenses,
            employment_type, employment_years, existing_debt, past_loans_count,
            on_time_repayments_pct, status, contract_state, interest_rate_pct, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', 'SUBMITTED', 13.5, ?, ?)
        """,
        (
            user_ids["borrower"],
            app2_data["requested_amount"],
            app2_data["tenure_months"],
            "Working capital for community repair shop (Synthetic Demo)",
            app2_data["monthly_income"],
            app2_data["monthly_expenses"],
            app2_data["employment_type"],
            app2_data["employment_years"],
            app2_data["existing_debt"],
            app2_data["past_loans_count"],
            app2_data["on_time_repayments_pct"],
            now,
            now,
        ),
    )
    app2_id = cur2.lastrowid
    conn.commit()

    append_event(
        conn,
        event_type="APPLICATION_SUBMITTED",
        contract_action="SUBMIT_APPLICATION",
        status="confirmed",
        application_id=app2_id,
        actor_id=user_ids["borrower"],
        payload={"amount": app2_data["requested_amount"], "tenure_months": app2_data["tenure_months"]},
    )

    pred2 = predictor.predict(app2_data)
    conn.execute(
        """
        INSERT INTO ml_predictions (
            application_id, risk_category, risk_score, approval_probability, model_version,
            explanations_json, feature_snapshot_json, disclaimer, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            app2_id,
            pred2["risk_category"],
            pred2["risk_score"],
            pred2["approval_probability"],
            pred2["model_version"],
            json.dumps(pred2["explanations"]),
            json.dumps(pred2["engineered_features"]),
            pred2["disclaimer"],
            now,
        ),
    )
    conn.commit()

    append_event(
        conn,
        event_type="ML_RISK_ASSESSED",
        contract_action="RECORD_RISK_SCORE",
        status="confirmed",
        application_id=app2_id,
        actor_id=user_ids["borrower"],
        payload={"risk_category": pred2["risk_category"], "risk_score": pred2["risk_score"]},
    )

    log_audit(
        conn,
        user_id=user_ids["admin"],
        user_role="system",
        action="SEED_DEMO_DATA",
        resource_type="platform",
        resource_id="init",
        details={"seeded_users": 3, "seeded_applications": 2},
    )
    return True
