"""Flask REST API for AI-Powered Blockchain-Based Smart Lending & Financial Trust Platform."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, Response, g, jsonify, request
from flask_cors import CORS
from werkzeug.utils import secure_filename

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
AI_MODEL_DIR = PROJECT_ROOT / "ai-model"
if str(AI_MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(AI_MODEL_DIR))

from backend.auth import (  # noqa: E402
    build_signed_credential_proof,
    create_access_token,
    hash_password,
    require_auth,
    require_role,
    validate_synthetic_identifier,
    verify_credential_signature,
    verify_password,
)
from backend.seed import seed_demo_data  # noqa: E402
from blockchain.ledger import (  # noqa: E402
    SIMULATION_NOTICE,
    append_event,
    list_blocks_with_transactions,
    verify_chain,
)
from blockchain.smart_contract import (  # noqa: E402
    CONTRACT_NOTICE,
    ContractValidationError,
    decide_application,
    disburse_loan,
    process_repayment,
)
from database.db import DEFAULT_DB_PATH, get_connection, init_db, log_audit  # noqa: E402
from predictor import CreditRiskPredictor  # noqa: E402
from storage.document_store import DocumentStore  # noqa: E402

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_EMPLOYMENT_TYPES = {"salaried", "self_employed", "micro_enterprise", "student_part_time"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_application_payload(data: Dict[str, Any]) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        amount = float(data.get("amount") or data.get("requested_amount") or 0)
        tenure_months = int(data.get("tenure_months") or 0)
        purpose = str(data.get("purpose") or "").strip()
        monthly_income = float(data.get("monthly_income") or 0)
        monthly_expenses = float(data.get("monthly_expenses") or 0)
        employment_type = str(data.get("employment_type") or "").strip()
        employment_years = float(data.get("employment_years") or 0)
        existing_debt = float(data.get("existing_debt") or 0)
        past_loans_count = int(data.get("past_loans_count") or 0)
        on_time_repayments_pct = float(
            data.get("on_time_repayments_pct") if data.get("on_time_repayments_pct") is not None else 100.0
        )
    except (TypeError, ValueError):
        return None, "Numeric application fields must contain valid numbers."

    if amount < 100 or amount > 100000:
        return None, "Requested loan amount must be between 100 and 100,000 demo units."
    if tenure_months < 3 or tenure_months > 60:
        return None, "Loan tenure must be between 3 and 60 months."
    if len(purpose) < 4:
        return None, "Please describe the loan purpose (at least 4 characters)."
    if monthly_income <= 0:
        return None, "Monthly income must be greater than 0."
    if monthly_expenses < 0:
        return None, "Monthly expenses cannot be negative."
    if employment_type not in VALID_EMPLOYMENT_TYPES:
        return None, f"Employment type must be one of: {', '.join(sorted(VALID_EMPLOYMENT_TYPES))}."
    if employment_years < 0 or employment_years > 60:
        return None, "Employment years must be between 0 and 60."
    if existing_debt < 0:
        return None, "Existing debt cannot be negative."
    if past_loans_count < 0 or past_loans_count > 100:
        return None, "Past loans count must be between 0 and 100."
    if on_time_repayments_pct < 0 or on_time_repayments_pct > 100:
        return None, "On-time repayment percentage must be between 0 and 100."

    return {
        "amount": round(amount, 2),
        "requested_amount": round(amount, 2),
        "tenure_months": tenure_months,
        "purpose": purpose,
        "monthly_income": round(monthly_income, 2),
        "monthly_expenses": round(monthly_expenses, 2),
        "employment_type": employment_type,
        "employment_years": round(employment_years, 1),
        "existing_debt": round(existing_debt, 2),
        "past_loans_count": past_loans_count,
        "on_time_repayments_pct": round(on_time_repayments_pct, 1),
    }, None


def _build_application_detail(conn: Any, app_row: Any) -> Dict[str, Any]:
    app_dict = dict(app_row)

    borrower = conn.execute(
        "SELECT id, full_name, email, organization FROM users WHERE id = ?",
        (app_dict["borrower_id"],),
    ).fetchone()
    cred = conn.execute(
        """
        SELECT did, verification_status, credential_type, synthetic_id_ref,
               persona_category, proof_signature, proof_payload_json, verified_at
        FROM identity_credentials WHERE user_id = ?
        """,
        (app_dict["borrower_id"],),
    ).fetchone()

    pred_row = conn.execute(
        "SELECT * FROM ml_predictions WHERE application_id = ? ORDER BY id DESC LIMIT 1",
        (app_dict["id"],),
    ).fetchone()
    prediction = None
    if pred_row is not None:
        prediction = dict(pred_row)
        prediction["explanations"] = json.loads(prediction.pop("explanations_json"))
        prediction["engineered_features"] = json.loads(prediction.pop("feature_snapshot_json"))

    decisions = [
        dict(r)
        for r in conn.execute(
            """
            SELECT ld.*, u.full_name AS lender_name, u.email AS lender_email
            FROM lender_decisions ld
            JOIN users u ON u.id = ld.lender_id
            WHERE ld.application_id = ?
            ORDER BY ld.id DESC
            """,
            (app_dict["id"],),
        ).fetchall()
    ]

    repayments = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM repayments WHERE application_id = ? ORDER BY installment_number ASC",
            (app_dict["id"],),
        ).fetchall()
    ]

    documents = [
        dict(r)
        for r in conn.execute(
            """
            SELECT d.*, u.full_name AS uploader_name
            FROM documents d
            JOIN users u ON u.id = d.uploaded_by
            WHERE d.application_id = ?
            ORDER BY d.id DESC
            """,
            (app_dict["id"],),
        ).fetchall()
    ]

    ledger_events = list_blocks_with_transactions(conn, application_id=app_dict["id"])

    cred_dict = None
    if cred is not None:
        cred_dict = dict(cred)
        cred_dict["signature_valid"] = verify_credential_signature(
            cred_dict["proof_payload_json"], cred_dict["proof_signature"]
        )

    return {
        **app_dict,
        "borrower": dict(borrower) if borrower else None,
        "borrower_identity": cred_dict,
        "ml_prediction": prediction,
        "decisions": decisions,
        "repayments": repayments,
        "documents": documents,
        "ledger_events": ledger_events,
    }


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(__name__)
    CORS(app)

    app.config.update(
        {
            "DB_PATH": str(DEFAULT_DB_PATH),
            "STORAGE_DIR": str(PROJECT_ROOT / "storage" / "objects"),
            "SECRET_KEY": os.environ.get("FINCHAIN_SECRET_KEY", "finchain-local-prototype-dev-secret-change-in-env"),
            "SEED_DEMO": True,
            "IPFS_ENABLED": None,
            "IPFS_API_URL": None,
        }
    )
    if test_config:
        app.config.update(test_config)

    db_path = Path(app.config["DB_PATH"])
    init_db(db_path)

    predictor = CreditRiskPredictor()
    predictor.ensure_loaded()

    doc_store = DocumentStore(
        local_dir=app.config["STORAGE_DIR"],
        ipfs_enabled=app.config.get("IPFS_ENABLED"),
        ipfs_api_url=app.config.get("IPFS_API_URL"),
    )
    app.extensions["predictor"] = predictor
    app.extensions["doc_store"] = doc_store

    if app.config.get("SEED_DEMO", True):
        seed_conn = get_connection(db_path)
        try:
            with app.app_context():
                seed_demo_data(seed_conn, predictor, doc_store)
        finally:
            seed_conn.close()
    @app.before_request
    def open_db_connection() -> None:
        g.db = get_connection(app.config["DB_PATH"])

    @app.teardown_request
    def close_db_connection(_exc: Any) -> None:
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    # ---------------------- Health & Metadata ----------------------
    @app.get("/api/health")
    def health() -> Any:
        storage_status = doc_store.get_status()
        chain_status = verify_chain(g.db)
        return jsonify(
            {
                "status": "ok",
                "mode": "hackathon_demo_synthetic_only",
                "ledger_valid": chain_status["is_valid"],
                "total_blocks": chain_status["total_blocks"],
                "storage_status": storage_status,
                "simulation_notices": {
                    "ledger": SIMULATION_NOTICE,
                    "smart_contract": CONTRACT_NOTICE,
                },
            }
        )

    # ---------------------- Auth & Demo Identity ----------------------
    @app.post("/api/auth/register")
    def register() -> Any:
        data = request.get_json(silent=True) or {}
        full_name = str(data.get("full_name") or "").strip()
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        role = str(data.get("role") or "borrower").strip().lower()
        organization = str(data.get("organization") or "").strip()

        if len(full_name) < 2:
            return jsonify({"error": "Full name must be at least 2 characters."}), 400
        if not EMAIL_REGEX.match(email):
            return jsonify({"error": "Please enter a valid synthetic demo email address."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters."}), 400
        if role not in ("borrower", "lender", "admin"):
            return jsonify({"error": "Role must be borrower, lender, or admin."}), 400

        existing = g.db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing is not None:
            return jsonify({"error": "An account with this email already exists."}), 409

        now = utc_now()
        pw_hash = hash_password(password)
        cur = g.db.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, organization, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (full_name, email, pw_hash, role, organization, now),
        )
        user_id = cur.lastrowid

        did = f"did:finchain:demo-{role}-{user_id:04d}"
        pending_ref = f"PENDING-{user_id:04d}"
        payload_json, sig = build_signed_credential_proof(
            user_id, did, full_name, role, pending_ref, "unverified_demo", now
        )
        g.db.execute(
            """
            INSERT INTO identity_credentials (
                user_id, did, verification_status, credential_type, synthetic_id_ref,
                persona_category, proof_signature, proof_payload_json, verified_at, created_at
            )
            VALUES (?, ?, 'pending', 'SyntheticDemoCredential', ?, 'unverified_demo', ?, ?, NULL, ?)
            """,
            (user_id, did, pending_ref, sig, payload_json, now),
        )
        g.db.commit()

        log_audit(
            g.db,
            user_id=user_id,
            user_role=role,
            action="USER_REGISTERED",
            resource_type="user",
            resource_id=user_id,
            details={"email": email, "role": role},
        )

        token = create_access_token(user_id, role, email)
        user_row = g.db.execute(
            "SELECT id, full_name, email, role, organization, is_active, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        identity_row = g.db.execute(
            "SELECT * FROM identity_credentials WHERE user_id = ?",
            (user_id,),
        ).fetchone()

        return (
            jsonify(
                {
                    "token": token,
                    "user": dict(user_row),
                    "identity": dict(identity_row),
                }
            ),
            201,
        )

    @app.post("/api/auth/login")
    def login() -> Any:
        data = request.get_json(silent=True) or {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")

        user = g.db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not verify_password(password, user["password_hash"]):
            log_audit(
                g.db,
                user_id=user["id"] if user else None,
                user_role=user["role"] if user else "anonymous",
                action="LOGIN_FAILED",
                resource_type="auth",
                details={"email": email},
                status="denied",
            )
            return jsonify({"error": "Invalid email or password."}), 401

        if int(user["is_active"]) != 1:
            return jsonify({"error": "This account is deactivated. Contact an administrator."}), 403

        token = create_access_token(user["id"], user["role"], user["email"])
        identity_row = g.db.execute(
            "SELECT * FROM identity_credentials WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        log_audit(
            g.db,
            user_id=user["id"],
            user_role=user["role"],
            action="USER_LOGGED_IN",
            resource_type="auth",
            resource_id=user["id"],
        )

        user_safe = {
            "id": user["id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
            "organization": user["organization"],
            "is_active": user["is_active"],
            "created_at": user["created_at"],
        }
        return jsonify(
            {
                "token": token,
                "user": user_safe,
                "identity": dict(identity_row) if identity_row else None,
            }
        )

    @app.post("/api/auth/logout")
    @require_auth
    def logout() -> Any:
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="USER_LOGGED_OUT",
            resource_type="auth",
            resource_id=g.current_user["id"],
        )
        return jsonify({"message": "Logged out cleanly. Discard local session token."})

    @app.get("/api/auth/me")
    @require_auth
    def me() -> Any:
        cred = g.db.execute(
            "SELECT * FROM identity_credentials WHERE user_id = ?",
            (g.current_user["id"],),
        ).fetchone()
        cred_dict = dict(cred) if cred else None
        if cred_dict:
            cred_dict["signature_valid"] = verify_credential_signature(
                cred_dict["proof_payload_json"], cred_dict["proof_signature"]
            )
        return jsonify({"user": g.current_user, "identity": cred_dict})

    @app.post("/api/identity/verify")
    @require_auth
    def verify_demo_identity() -> Any:
        data = request.get_json(silent=True) or {}
        synthetic_id_ref = str(data.get("synthetic_id_ref") or "").strip()
        persona_category = str(data.get("persona_category") or "micro_enterprise").strip()
        attestation_accepted = bool(data.get("attestation_accepted", True))

        if not attestation_accepted:
            return jsonify({"error": "Confirm that this uses synthetic demo data only."}), 400

        ok, msg = validate_synthetic_identifier(synthetic_id_ref)
        if not ok:
            return jsonify({"error": msg}), 400

        user = g.current_user
        did = f"did:finchain:demo-{user['role']}-{user['id']:04d}"
        now = utc_now()
        payload_json, sig = build_signed_credential_proof(
            user["id"], did, user["full_name"], user["role"], msg, persona_category, now
        )

        existing = g.db.execute(
            "SELECT id FROM identity_credentials WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        if existing:
            g.db.execute(
                """
                UPDATE identity_credentials
                SET did = ?, verification_status = 'verified', synthetic_id_ref = ?,
                    persona_category = ?, proof_signature = ?, proof_payload_json = ?, verified_at = ?
                WHERE user_id = ?
                """,
                (did, msg, persona_category, sig, payload_json, now, user["id"]),
            )
        else:
            g.db.execute(
                """
                INSERT INTO identity_credentials (
                    user_id, did, verification_status, credential_type, synthetic_id_ref,
                    persona_category, proof_signature, proof_payload_json, verified_at, created_at
                )
                VALUES (?, ?, 'verified', 'SyntheticDemoCredential', ?, ?, ?, ?, ?, ?)
                """,
                (user["id"], did, msg, persona_category, sig, payload_json, now, now),
            )
        g.db.commit()

        append_event(
            g.db,
            event_type="IDENTITY_VERIFIED",
            contract_action="ISSUE_DEMO_CREDENTIAL",
            status="confirmed",
            actor_id=user["id"],
            payload={"did": did, "synthetic_id_ref": msg, "persona_category": persona_category},
        )
        log_audit(
            g.db,
            user_id=user["id"],
            user_role=user["role"],
            action="DEMO_IDENTITY_VERIFIED",
            resource_type="identity",
            resource_id=did,
            details={"synthetic_id_ref": msg, "persona_category": persona_category},
        )

        cred = g.db.execute(
            "SELECT * FROM identity_credentials WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        cred_dict = dict(cred)
        cred_dict["signature_valid"] = verify_credential_signature(
            cred_dict["proof_payload_json"], cred_dict["proof_signature"]
        )
        return jsonify({"identity": cred_dict, "message": "Synthetic Demo Digital Identity verified."})

    # ---------------------- AI/ML Endpoints ----------------------
    @app.get("/api/ml/info")
    @require_auth
    def ml_info() -> Any:
        return jsonify(predictor.get_metrics())

    @app.post("/api/ml/preview")
    @require_auth
    def ml_preview() -> Any:
        data = request.get_json(silent=True) or {}
        if "purpose" not in data:
            data["purpose"] = "Preview simulation"
        parsed, err = _parse_application_payload(data)
        if err:
            return jsonify({"error": err}), 400
        result = predictor.predict(parsed)
        return jsonify(result)

    # ---------------------- Loan Applications ----------------------
    @app.post("/api/applications")
    @require_role("borrower")
    def submit_application() -> Any:
        data = request.get_json(silent=True) or {}
        parsed, err = _parse_application_payload(data)
        if err or parsed is None:
            return jsonify({"error": err or "Invalid application input."}), 400

        user = g.current_user
        cred = g.db.execute(
            "SELECT verification_status, did FROM identity_credentials WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        if cred is None or cred["verification_status"] != "verified":
            return (
                jsonify(
                    {
                        "error": "Please complete the Synthetic Demo Identity verification before submitting a loan application."
                    }
                ),
                400,
            )

        now = utc_now()
        # Run ML prediction first so risk informs demo interest tier
        prediction = predictor.predict(parsed)
        rate_by_risk = {"Low": 10.5, "Medium": 13.5, "High": 17.0}
        suggested_rate = rate_by_risk.get(prediction["risk_category"], 13.5)

        cur = g.db.execute(
            """
            INSERT INTO loan_applications (
                borrower_id, amount, tenure_months, purpose, monthly_income, monthly_expenses,
                employment_type, employment_years, existing_debt, past_loans_count,
                on_time_repayments_pct, status, contract_state, interest_rate_pct, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', 'SUBMITTED', ?, ?, ?)
            """,
            (
                user["id"],
                parsed["amount"],
                parsed["tenure_months"],
                parsed["purpose"],
                parsed["monthly_income"],
                parsed["monthly_expenses"],
                parsed["employment_type"],
                parsed["employment_years"],
                parsed["existing_debt"],
                parsed["past_loans_count"],
                parsed["on_time_repayments_pct"],
                suggested_rate,
                now,
                now,
            ),
        )
        app_id = cur.lastrowid

        g.db.execute(
            """
            INSERT INTO ml_predictions (
                application_id, risk_category, risk_score, approval_probability, model_version,
                explanations_json, feature_snapshot_json, disclaimer, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                app_id,
                prediction["risk_category"],
                prediction["risk_score"],
                prediction["approval_probability"],
                prediction["model_version"],
                json.dumps(prediction["explanations"]),
                json.dumps(prediction["engineered_features"]),
                prediction["disclaimer"],
                now,
            ),
        )
        g.db.commit()

        append_event(
            g.db,
            event_type="APPLICATION_SUBMITTED",
            contract_action="SUBMIT_APPLICATION",
            status="confirmed",
            application_id=app_id,
            actor_id=user["id"],
            payload={
                "borrower_did": cred["did"],
                "amount": parsed["amount"],
                "tenure_months": parsed["tenure_months"],
                "purpose": parsed["purpose"],
            },
        )
        append_event(
            g.db,
            event_type="ML_RISK_ASSESSED",
            contract_action="RECORD_RISK_SCORE",
            status="confirmed",
            application_id=app_id,
            actor_id=user["id"],
            payload={
                "risk_category": prediction["risk_category"],
                "risk_score": prediction["risk_score"],
                "model_version": prediction["model_version"],
            },
        )
        log_audit(
            g.db,
            user_id=user["id"],
            user_role=user["role"],
            action="APPLICATION_SUBMITTED",
            resource_type="loan_application",
            resource_id=app_id,
            details={"amount": parsed["amount"], "risk_category": prediction["risk_category"]},
        )

        row = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        return jsonify(_build_application_detail(g.db, row)), 201

    @app.get("/api/applications")
    @require_auth
    def list_applications() -> Any:
        user = g.current_user
        search = str(request.args.get("search") or "").strip().lower()
        status_filter = str(request.args.get("status") or "").strip().lower()
        risk_filter = str(request.args.get("risk") or "").strip()

        base_sql = """
            SELECT la.*,
                   u.full_name AS borrower_name,
                   u.email AS borrower_email,
                   ic.did AS borrower_did,
                   ic.verification_status AS borrower_identity_status,
                   mp.risk_category,
                   mp.risk_score,
                   mp.approval_probability
            FROM loan_applications la
            JOIN users u ON u.id = la.borrower_id
            LEFT JOIN identity_credentials ic ON ic.user_id = la.borrower_id
            LEFT JOIN ml_predictions mp ON mp.id = (
                SELECT id FROM ml_predictions WHERE application_id = la.id ORDER BY id DESC LIMIT 1
            )
            WHERE 1=1
        """
        params: list[Any] = []

        if user["role"] == "borrower":
            base_sql += " AND la.borrower_id = ?"
            params.append(user["id"])

        if status_filter:
            base_sql += " AND LOWER(la.status) = ?"
            params.append(status_filter)

        if risk_filter:
            base_sql += " AND mp.risk_category = ?"
            params.append(risk_filter)

        if search:
            like = f"%{search}%"
            base_sql += (
                " AND (LOWER(u.full_name) LIKE ? OR LOWER(u.email) LIKE ? "
                "OR LOWER(la.purpose) LIKE ? OR CAST(la.id AS TEXT) LIKE ?)"
            )
            params.extend([like, like, like, like])

        base_sql += " ORDER BY la.id DESC"
        rows = [dict(r) for r in g.db.execute(base_sql, tuple(params)).fetchall()]
        return jsonify({"applications": rows})

    @app.get("/api/applications/<int:app_id>")
    @require_auth
    def get_application(app_id: int) -> Any:
        row = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Loan application not found."}), 404
        if g.current_user["role"] == "borrower" and int(row["borrower_id"]) != int(g.current_user["id"]):
            return jsonify({"error": "Access denied: borrowers can only view their own applications."}), 403
        return jsonify(_build_application_detail(g.db, row))

    # ---------------------- Lender Decision & Smart Contract Lifecycle ----------------------
    @app.post("/api/applications/<int:app_id>/decision")
    @require_role("lender", "admin")
    def lender_decision(app_id: int) -> Any:
        data = request.get_json(silent=True) or {}
        decision = str(data.get("decision") or "")
        reason = str(data.get("reason") or "")
        rate = data.get("interest_rate_pct")
        try:
            rate_val = float(rate) if rate is not None and str(rate) != "" else None
        except ValueError:
            return jsonify({"error": "Interest rate must be numeric."}), 400

        try:
            result = decide_application(
                g.db,
                application_id=app_id,
                lender_id=g.current_user["id"],
                decision=decision,
                reason=reason,
                interest_rate_pct=rate_val,
            )
        except ContractValidationError as exc:
            status_code = 404 if exc.code == "APPLICATION_NOT_FOUND" else 409
            log_audit(
                g.db,
                user_id=g.current_user["id"],
                user_role=g.current_user["role"],
                action="LENDER_DECISION_REJECTED",
                resource_type="loan_application",
                resource_id=app_id,
                details={"code": exc.code, "message": exc.message},
                status="denied",
            )
            return jsonify({"error": exc.message, "code": exc.code, "transaction": exc.tx_record}), status_code

        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action=f"LENDER_{result['decision'].upper()}",
            resource_type="loan_application",
            resource_id=app_id,
            details={"reason": reason, "contract_state": result["contract_state"]},
        )
        updated = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        return jsonify({"result": result, "application": _build_application_detail(g.db, updated)})

    @app.post("/api/applications/<int:app_id>/disburse")
    @require_role("lender", "admin")
    def contract_disburse(app_id: int) -> Any:
        data = request.get_json(silent=True) or {}
        escrow_raw = data.get("simulated_escrow_balance")
        try:
            escrow = float(escrow_raw) if escrow_raw is not None and str(escrow_raw) != "" else None
        except ValueError:
            return jsonify({"error": "Simulated escrow balance must be numeric."}), 400

        try:
            result = disburse_loan(
                g.db,
                application_id=app_id,
                actor_id=g.current_user["id"],
                simulated_escrow_balance=escrow,
            )
        except ContractValidationError as exc:
            status_code = 404 if exc.code == "APPLICATION_NOT_FOUND" else 409
            log_audit(
                g.db,
                user_id=g.current_user["id"],
                user_role=g.current_user["role"],
                action="DISBURSEMENT_BLOCKED",
                resource_type="loan_application",
                resource_id=app_id,
                details={"code": exc.code, "message": exc.message},
                status="denied",
            )
            return jsonify({"error": exc.message, "code": exc.code, "transaction": exc.tx_record}), status_code

        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="LOAN_DISBURSED",
            resource_type="loan_application",
            resource_id=app_id,
            details={"disbursed_amount": result["disbursed_amount"], "emi_amount": result["emi_amount"]},
        )
        updated = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        return jsonify({"result": result, "application": _build_application_detail(g.db, updated)})

    @app.post("/api/applications/<int:app_id>/repay")
    @require_auth
    def contract_repay(app_id: int) -> Any:
        app_row = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        if app_row is None:
            return jsonify({"error": "Loan application not found."}), 404

        if g.current_user["role"] == "borrower" and int(app_row["borrower_id"]) != int(g.current_user["id"]):
            return jsonify({"error": "Access denied: cannot repay another borrower's loan."}), 403

        data = request.get_json(silent=True) or {}
        amount_raw = data.get("amount")
        try:
            amount = float(amount_raw) if amount_raw is not None and str(amount_raw) != "" else None
        except ValueError:
            return jsonify({"error": "Repayment amount must be numeric."}), 400

        simulate_failure = bool(data.get("simulate_failure", False))
        failure_reason = str(data.get("failure_reason") or "")

        try:
            result = process_repayment(
                g.db,
                application_id=app_id,
                actor_id=g.current_user["id"],
                amount=amount,
                simulate_failure=simulate_failure,
                failure_reason=failure_reason,
            )
        except ContractValidationError as exc:
            status_code = 404 if exc.code == "APPLICATION_NOT_FOUND" else 409
            log_audit(
                g.db,
                user_id=g.current_user["id"],
                user_role=g.current_user["role"],
                action="REPAYMENT_CONTRACT_REJECTED",
                resource_type="loan_application",
                resource_id=app_id,
                details={"code": exc.code, "message": exc.message},
                status="denied",
            )
            return jsonify({"error": exc.message, "code": exc.code, "transaction": exc.tx_record}), status_code

        action_name = "REPAYMENT_PAID" if result["success"] else "REPAYMENT_FAILED"
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action=action_name,
            resource_type="loan_application",
            resource_id=app_id,
            details=result,
            status="success" if result["success"] else "error",
        )
        updated = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        return jsonify({"result": result, "application": _build_application_detail(g.db, updated)})

    # ---------------------- Decentralized Storage / Documents ----------------------
    @app.get("/api/storage/status")
    @require_auth
    def storage_status() -> Any:
        return jsonify(doc_store.get_status())

    @app.post("/api/applications/<int:app_id>/documents")
    @require_auth
    def upload_document(app_id: int) -> Any:
        app_row = g.db.execute("SELECT * FROM loan_applications WHERE id = ?", (app_id,)).fetchone()
        if app_row is None:
            return jsonify({"error": "Loan application not found."}), 404
        if g.current_user["role"] == "borrower" and int(app_row["borrower_id"]) != int(g.current_user["id"]):
            return jsonify({"error": "Access denied: cannot upload documents to another borrower's application."}), 403

        if "file" in request.files:
            uploaded = request.files["file"]
            raw_name = uploaded.filename or "document.txt"
            filename = secure_filename(raw_name) or "document.txt"
            content = uploaded.read()
            mime_type = uploaded.mimetype or "application/octet-stream"
            doc_type = str(request.form.get("doc_type") or "supporting_document")
        else:
            data = request.get_json(silent=True) or {}
            raw_name = str(data.get("filename") or "loan_agreement.txt")
            filename = secure_filename(raw_name) or "loan_agreement.txt"
            text_body = data.get("content")
            if text_body is None:
                return jsonify({"error": "Provide either a multipart 'file' or JSON 'content'."}), 400
            content = str(text_body).encode("utf-8")
            mime_type = str(data.get("mime_type") or "text/plain")
            doc_type = str(data.get("doc_type") or "loan_agreement")

        if len(content) == 0:
            return jsonify({"error": "Uploaded document cannot be empty."}), 400
        if len(content) > 5 * 1024 * 1024:
            return jsonify({"error": "Demo document size limit is 5 MB."}), 400

        stored = doc_store.store_bytes(filename, content)
        now = utc_now()
        cur = g.db.execute(
            """
            INSERT INTO documents (
                application_id, uploaded_by, filename, mime_type, file_size, doc_type,
                cid, sha256_hash, storage_mode, storage_path, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                app_id,
                g.current_user["id"],
                filename,
                mime_type,
                stored["file_size"],
                doc_type,
                stored["cid"],
                stored["sha256_hash"],
                stored["storage_mode"],
                stored["storage_path"],
                now,
            ),
        )
        doc_id = cur.lastrowid
        g.db.commit()

        tx = append_event(
            g.db,
            event_type="DOCUMENT_STORED",
            contract_action="STORE_DOCUMENT_HASH",
            status="confirmed",
            application_id=app_id,
            actor_id=g.current_user["id"],
            payload={
                "document_id": doc_id,
                "filename": filename,
                "cid": stored["cid"],
                "sha256_hash": stored["sha256_hash"],
                "storage_mode": stored["storage_mode"],
            },
        )
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="DOCUMENT_UPLOADED",
            resource_type="document",
            resource_id=doc_id,
            details={"cid": stored["cid"], "storage_mode": stored["storage_mode"]},
        )

        doc_row = dict(g.db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())
        return jsonify({"document": doc_row, "transaction": tx}), 201

    @app.get("/api/documents/<int:doc_id>/download")
    @require_auth
    def download_document(doc_id: int) -> Any:
        doc = g.db.execute(
            """
            SELECT d.*, la.borrower_id
            FROM documents d
            JOIN loan_applications la ON la.id = d.application_id
            WHERE d.id = ?
            """,
            (doc_id,),
        ).fetchone()
        if doc is None:
            return jsonify({"error": "Document not found."}), 404
        if g.current_user["role"] == "borrower" and int(doc["borrower_id"]) != int(g.current_user["id"]):
            return jsonify({"error": "Access denied."}), 403

        try:
            content, mode_used = doc_store.retrieve_bytes(doc["cid"], doc["storage_mode"], doc["storage_path"])
        except Exception as exc:
            return jsonify({"error": f"Failed to retrieve document: {exc}"}), 500

        return Response(
            content,
            mimetype=doc["mime_type"],
            headers={
                "Content-Disposition": f'attachment; filename="{doc["filename"]}"',
                "X-FinChain-CID": doc["cid"],
                "X-FinChain-Storage-Mode": mode_used,
            },
        )

    @app.get("/api/documents/<int:doc_id>/verify")
    @require_auth
    def verify_document(doc_id: int) -> Any:
        doc = g.db.execute(
            """
            SELECT d.*, la.borrower_id
            FROM documents d
            JOIN loan_applications la ON la.id = d.application_id
            WHERE d.id = ?
            """,
            (doc_id,),
        ).fetchone()
        if doc is None:
            return jsonify({"error": "Document not found."}), 404
        if g.current_user["role"] == "borrower" and int(doc["borrower_id"]) != int(g.current_user["id"]):
            return jsonify({"error": "Access denied."}), 403

        try:
            content, mode_used = doc_store.retrieve_bytes(doc["cid"], doc["storage_mode"], doc["storage_path"])
        except Exception as exc:
            return jsonify({"error": f"Failed to retrieve stored document for verification: {exc}"}), 500

        verification = doc_store.verify_bytes(content, doc["sha256_hash"])
        return jsonify(
            {
                "document_id": doc_id,
                "filename": doc["filename"],
                "cid": doc["cid"],
                "storage_mode": mode_used,
                **verification,
            }
        )

    # ---------------------- Ledger & Tamper Detection ----------------------
    @app.get("/api/ledger/blocks")
    @require_auth
    def ledger_blocks() -> Any:
        app_id_arg = request.args.get("application_id")
        app_id = int(app_id_arg) if app_id_arg and app_id_arg.isdigit() else None

        if g.current_user["role"] == "borrower":
            if app_id is None:
                # Return only blocks tied to this borrower's applications
                own_apps = {
                    int(r["id"])
                    for r in g.db.execute(
                        "SELECT id FROM loan_applications WHERE borrower_id = ?",
                        (g.current_user["id"],),
                    ).fetchall()
                }
                all_blocks = list_blocks_with_transactions(g.db)
                filtered = [b for b in all_blocks if b["application_id"] in own_apps or b["block_index"] == 0]
                return jsonify({"blocks": filtered, "simulation_notice": SIMULATION_NOTICE})
            else:
                owner = g.db.execute(
                    "SELECT borrower_id FROM loan_applications WHERE id = ?",
                    (app_id,),
                ).fetchone()
                if owner is None or int(owner["borrower_id"]) != int(g.current_user["id"]):
                    return jsonify({"error": "Access denied."}), 403

        blocks = list_blocks_with_transactions(g.db, application_id=app_id)
        return jsonify({"blocks": blocks, "simulation_notice": SIMULATION_NOTICE})

    @app.get("/api/ledger/verify")
    @require_auth
    def ledger_verify() -> Any:
        result = verify_chain(g.db)
        return jsonify(result)

    @app.post("/api/ledger/simulate-tamper")
    @require_role("admin")
    def simulate_tamper() -> Any:
        data = request.get_json(silent=True) or {}
        target_index = data.get("block_index")

        if target_index is not None:
            row = g.db.execute(
                "SELECT block_index, block_data_json FROM blocks WHERE block_index = ?",
                (int(target_index),),
            ).fetchone()
        else:
            row = g.db.execute(
                "SELECT block_index, block_data_json FROM blocks WHERE block_index > 0 ORDER BY block_index DESC LIMIT 1"
            ).fetchone()

        if row is None:
            return jsonify({"error": "No non-genesis block available to simulate tampering."}), 400

        idx = int(row["block_index"])
        backup_path = Path(app.config["DB_PATH"]).with_suffix(".tamper_backup.json")
        if not backup_path.exists():
            backup_path.write_text(
                json.dumps({"block_index": idx, "original_block_data_json": row["block_data_json"]}),
                encoding="utf-8",
            )

        try:
            parsed = json.loads(row["block_data_json"])
        except json.JSONDecodeError:
            parsed = {"raw": row["block_data_json"]}
        parsed["tampered_simulation_flag"] = "UNAUTHORIZED_AMOUNT_EDIT_DEMO"
        mutated_json = json.dumps(parsed, sort_keys=True, separators=(",", ":"))

        g.db.execute(
            "UPDATE blocks SET block_data_json = ? WHERE block_index = ?",
            (mutated_json, idx),
        )
        g.db.commit()

        verification = verify_chain(g.db)
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="TAMPER_DEMO_SIMULATED",
            resource_type="ledger_block",
            resource_id=idx,
            details={"is_valid": verification["is_valid"]},
        )
        return jsonify(
            {
                "message": f"Simulated unauthorized edit on block #{idx}. Run verification to inspect hash mismatch.",
                "tampered_block_index": idx,
                "verification": verification,
            }
        )

    @app.post("/api/ledger/restore-tamper")
    @require_role("admin")
    def restore_tamper() -> Any:
        backup_path = Path(app.config["DB_PATH"]).with_suffix(".tamper_backup.json")
        if not backup_path.exists():
            return jsonify({"error": "No active tamper simulation backup found."}), 400

        snapshot = json.loads(backup_path.read_text(encoding="utf-8"))
        g.db.execute(
            "UPDATE blocks SET block_data_json = ? WHERE block_index = ?",
            (snapshot["original_block_data_json"], int(snapshot["block_index"])),
        )
        g.db.commit()
        backup_path.unlink(missing_ok=True)

        verification = verify_chain(g.db)
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="TAMPER_DEMO_RESTORED",
            resource_type="ledger_block",
            resource_id=snapshot["block_index"],
            details={"is_valid": verification["is_valid"]},
        )
        return jsonify({"message": "Restored original block data for clean demo continuation.", "verification": verification})

    # ---------------------- Admin Overview, Users & Audit Logs ----------------------
    @app.get("/api/admin/overview")
    @require_role("admin")
    def admin_overview() -> Any:
        users_count = g.db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        apps_count = g.db.execute("SELECT COUNT(*) AS c FROM loan_applications").fetchone()["c"]
        pending_count = g.db.execute(
            "SELECT COUNT(*) AS c FROM loan_applications WHERE contract_state = 'SUBMITTED'"
        ).fetchone()["c"]
        active_loans_count = g.db.execute(
            "SELECT COUNT(*) AS c FROM loan_applications WHERE contract_state IN ('APPROVED', 'DISBURSED', 'REPAYING')"
        ).fetchone()["c"]
        completed_loans_count = g.db.execute(
            "SELECT COUNT(*) AS c FROM loan_applications WHERE contract_state = 'COMPLETED'"
        ).fetchone()["c"]
        tx_count = g.db.execute("SELECT COUNT(*) AS c FROM transactions").fetchone()["c"]
        docs_count = g.db.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]

        totals_row = g.db.execute(
            """
            SELECT COALESCE(SUM(CASE WHEN contract_state IN ('DISBURSED', 'REPAYING', 'COMPLETED') THEN amount ELSE 0 END), 0) AS total_disbursed,
                   COALESCE(SUM(total_repaid), 0) AS total_repaid
            FROM loan_applications
            """
        ).fetchone()

        return jsonify(
            {
                "totals": {
                    "users": users_count,
                    "applications": apps_count,
                    "pending_decisions": pending_count,
                    "active_loans": active_loans_count,
                    "completed_loans": completed_loans_count,
                    "transactions": tx_count,
                    "documents": docs_count,
                    "total_disbursed_simulated": round(float(totals_row["total_disbursed"]), 2),
                    "total_repaid_simulated": round(float(totals_row["total_repaid"]), 2),
                },
                "ledger_validation": verify_chain(g.db),
                "storage_status": doc_store.get_status(),
            }
        )

    @app.get("/api/admin/users")
    @require_role("admin")
    def admin_list_users() -> Any:
        rows = [
            dict(r)
            for r in g.db.execute(
                """
                SELECT u.id, u.full_name, u.email, u.role, u.organization, u.is_active, u.created_at,
                       ic.did, ic.verification_status, ic.synthetic_id_ref
                FROM users u
                LEFT JOIN identity_credentials ic ON ic.user_id = u.id
                ORDER BY u.id ASC
                """
            ).fetchall()
        ]
        return jsonify({"users": rows})

    @app.patch("/api/admin/users/<int:user_id>/status")
    @require_role("admin")
    def admin_toggle_user_status(user_id: int) -> Any:
        if user_id == int(g.current_user["id"]):
            return jsonify({"error": "Administrators cannot deactivate their own active session account."}), 400
        data = request.get_json(silent=True) or {}
        if "is_active" not in data:
            return jsonify({"error": "Provide boolean 'is_active'."}), 400
        is_active = 1 if bool(data["is_active"]) else 0

        existing = g.db.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            return jsonify({"error": "User not found."}), 404

        g.db.execute("UPDATE users SET is_active = ? WHERE id = ?", (is_active, user_id))
        g.db.commit()
        log_audit(
            g.db,
            user_id=g.current_user["id"],
            user_role=g.current_user["role"],
            action="USER_STATUS_UPDATED",
            resource_type="user",
            resource_id=user_id,
            details={"is_active": bool(is_active)},
        )
        return jsonify({"user_id": user_id, "is_active": bool(is_active)})

    @app.get("/api/admin/audit-logs")
    @require_role("admin")
    def admin_audit_logs() -> Any:
        limit = min(int(request.args.get("limit", 100)), 250)
        rows = [
            dict(r)
            for r in g.db.execute(
                """
                SELECT a.*, u.full_name AS actor_name, u.email AS actor_email
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.user_id
                ORDER BY a.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        ]
        for r in rows:
            try:
                r["details"] = json.loads(r.pop("details_json"))
            except Exception:
                r["details"] = {}
        return jsonify({"audit_logs": rows})

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.environ.get("PORT", "5000"))
    application.run(host="127.0.0.1", port=port, debug=False)
