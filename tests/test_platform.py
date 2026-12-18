"""End-to-end automated test suite for FinChain Smart Lending Platform."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import create_app  # noqa: E402
from database.db import get_connection  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_finchain.db"
    storage_dir = tmp_path / "objects"
    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_file),
            "STORAGE_DIR": str(storage_dir),
            "SEED_DEMO": False,
            "IPFS_ENABLED": False,
            "SECRET_KEY": "pytest-secret-key-for-finchain",
        }
    )
    app.config["TEST_DB_FILE"] = db_file
    app.config["TEST_STORAGE_DIR"] = storage_dir
    with app.test_client() as c:
        yield c, app


def _register_and_token(client, full_name: str, email: str, password: str, role: str):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "role": role,
            "organization": f"Demo {role.title()} Org",
        },
    )
    assert resp.status_code == 201, resp.get_json()
    data = resp.get_json()
    return data["token"], data["user"], data["identity"]


def _auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_registration_login_logout_and_demo_identity_guards(client):
    c, _ = client
    token, user, identity = _register_and_token(
        c, "Test Borrower", "b1@demo.local", "Secret123!", "borrower"
    )
    assert user["role"] == "borrower"
    assert identity["verification_status"] == "pending"

    # Reject real-looking Aadhaar or PAN patterns
    bad_id = c.post(
        "/api/identity/verify",
        headers=_auth_header(token),
        json={"synthetic_id_ref": "1234-5678-9012", "persona_category": "student_part_time"},
    )
    assert bad_id.status_code == 400
    assert "blocked" in bad_id.get_json()["error"].lower()

    bad_pan = c.post(
        "/api/identity/verify",
        headers=_auth_header(token),
        json={"synthetic_id_ref": "ABCDE1234F", "persona_category": "salaried"},
    )
    assert bad_pan.status_code == 400

    # Valid synthetic demo ID succeeds and returns signed proof
    good_id = c.post(
        "/api/identity/verify",
        headers=_auth_header(token),
        json={"synthetic_id_ref": "DEMO-STU-9001", "persona_category": "student_part_time"},
    )
    assert good_id.status_code == 200
    id_data = good_id.get_json()["identity"]
    assert id_data["verification_status"] == "verified"
    assert id_data["signature_valid"] is True

    # Login & logout
    login_resp = c.post(
        "/api/auth/login",
        json={"email": "b1@demo.local", "password": "Secret123!"},
    )
    assert login_resp.status_code == 200
    assert "token" in login_resp.get_json()

    logout_resp = c.post("/api/auth/logout", headers=_auth_header(token))
    assert logout_resp.status_code == 200


def test_role_based_access_control(client):
    c, _ = client
    b1_token, _, _ = _register_and_token(c, "Borrower One", "b1@demo.local", "Secret123!", "borrower")
    b2_token, _, _ = _register_and_token(c, "Borrower Two", "b2@demo.local", "Secret123!", "borrower")
    l_token, _, _ = _register_and_token(c, "Lender One", "l1@demo.local", "Secret123!", "lender")

    c.post(
        "/api/identity/verify",
        headers=_auth_header(b1_token),
        json={"synthetic_id_ref": "DEMO-B1-101"},
    )
    app_resp = c.post(
        "/api/applications",
        headers=_auth_header(b1_token),
        json={
            "amount": 3000,
            "tenure_months": 12,
            "purpose": "Synthetic inventory purchase",
            "monthly_income": 3500,
            "monthly_expenses": 1200,
            "employment_type": "salaried",
            "employment_years": 3,
            "existing_debt": 500,
            "past_loans_count": 1,
            "on_time_repayments_pct": 95,
        },
    )
    assert app_resp.status_code == 201
    app_id = app_resp.get_json()["id"]

    # Borrower 2 cannot view Borrower 1's application
    assert c.get(f"/api/applications/{app_id}", headers=_auth_header(b2_token)).status_code == 403
    # Borrower 1 cannot make lender decision or access admin overview
    assert (
        c.post(
            f"/api/applications/{app_id}/decision",
            headers=_auth_header(b1_token),
            json={"decision": "approved", "reason": "Self-approve attempt"},
        ).status_code
        == 403
    )
    assert c.get("/api/admin/overview", headers=_auth_header(b1_token)).status_code == 403
    # Lender cannot trigger admin tamper demo
    assert c.post("/api/ledger/simulate-tamper", headers=_auth_header(l_token), json={}).status_code == 403


def test_ml_prediction_and_explanations(client):
    c, _ = client
    b_token, _, _ = _register_and_token(c, "ML Borrower", "mlb@demo.local", "Secret123!", "borrower")
    c.post("/api/identity/verify", headers=_auth_header(b_token), json={"synthetic_id_ref": "DEMO-ML-100"})

    # Low risk case
    low_resp = c.post(
        "/api/ml/preview",
        headers=_auth_header(b_token),
        json={
            "amount": 4000,
            "tenure_months": 24,
            "purpose": "Laptop for coding",
            "monthly_income": 6500,
            "monthly_expenses": 1800,
            "employment_type": "salaried",
            "employment_years": 8,
            "existing_debt": 500,
            "past_loans_count": 3,
            "on_time_repayments_pct": 99,
        },
    )
    assert low_resp.status_code == 200
    low_data = low_resp.get_json()
    assert low_data["risk_category"] == "Low"
    assert 0 <= low_data["risk_score"] <= 100
    assert len(low_data["explanations"]) >= 3
    assert "not" in low_data["disclaimer"].lower()

    # High risk case
    high_resp = c.post(
        "/api/ml/preview",
        headers=_auth_header(b_token),
        json={
            "amount": 18000,
            "tenure_months": 12,
            "purpose": "Working capital stress test",
            "monthly_income": 1400,
            "monthly_expenses": 1250,
            "employment_type": "student_part_time",
            "employment_years": 0.5,
            "existing_debt": 9000,
            "past_loans_count": 2,
            "on_time_repayments_pct": 48,
        },
    )
    assert high_resp.status_code == 200
    high_data = high_resp.get_json()
    assert high_data["risk_category"] == "High"
    assert high_data["risk_score"] > low_data["risk_score"]


def test_full_smart_contract_valid_and_invalid_lifecycle_and_ledger_tampering(client):
    c, app = client
    b_token, _, _ = _register_and_token(c, "Lifecycle Borrower", "lb@demo.local", "Secret123!", "borrower")
    l_token, _, _ = _register_and_token(c, "Lifecycle Lender", "ll@demo.local", "Secret123!", "lender")
    a_token, _, _ = _register_and_token(c, "Lifecycle Admin", "la@demo.local", "Secret123!", "admin")

    # Unverified borrower blocked from submitting
    unverified_submit = c.post(
        "/api/applications",
        headers=_auth_header(b_token),
        json={
            "amount": 2400,
            "tenure_months": 3,
            "purpose": "Test unverified block",
            "monthly_income": 4000,
            "monthly_expenses": 1200,
            "employment_type": "salaried",
            "employment_years": 4,
            "existing_debt": 0,
            "past_loans_count": 1,
            "on_time_repayments_pct": 95,
        },
    )
    assert unverified_submit.status_code == 400

    # Verify demo identity & submit
    c.post("/api/identity/verify", headers=_auth_header(b_token), json={"synthetic_id_ref": "DEMO-LC-2026"})
    sub = c.post(
        "/api/applications",
        headers=_auth_header(b_token),
        json={
            "amount": 2400,
            "tenure_months": 3,
            "purpose": "Micro-enterprise toolkit",
            "monthly_income": 4500,
            "monthly_expenses": 1400,
            "employment_type": "micro_enterprise",
            "employment_years": 4,
            "existing_debt": 200,
            "past_loans_count": 2,
            "on_time_repayments_pct": 96,
        },
    )
    assert sub.status_code == 201
    app_id = sub.get_json()["id"]

    # Invalid contract action: disburse before approval
    bad_disburse = c.post(f"/api/applications/{app_id}/disburse", headers=_auth_header(l_token), json={})
    assert bad_disburse.status_code == 409
    assert bad_disburse.get_json()["code"] == "DISBURSEMENT_NOT_ALLOWED"

    # Invalid contract action: repay before disbursement
    bad_repay = c.post(f"/api/applications/{app_id}/repay", headers=_auth_header(b_token), json={})
    assert bad_repay.status_code == 409
    assert bad_repay.get_json()["code"] == "REPAYMENT_NOT_ALLOWED"

    # Approve application
    dec = c.post(
        f"/api/applications/{app_id}/decision",
        headers=_auth_header(l_token),
        json={"decision": "approved", "reason": "Verified synthetic DID and low ML risk."},
    )
    assert dec.status_code == 200
    assert dec.get_json()["result"]["contract_state"] == "APPROVED"

    # Invalid contract action: disburse with insufficient simulated escrow
    low_escrow = c.post(
        f"/api/applications/{app_id}/disburse",
        headers=_auth_header(l_token),
        json={"simulated_escrow_balance": 500},
    )
    assert low_escrow.status_code == 409
    assert low_escrow.get_json()["code"] == "INSUFFICIENT_ESCROW_FUNDS"

    # Valid disbursement
    ok_disburse = c.post(
        f"/api/applications/{app_id}/disburse",
        headers=_auth_header(l_token),
        json={"simulated_escrow_balance": 10000},
    )
    assert ok_disburse.status_code == 200
    assert ok_disburse.get_json()["result"]["contract_state"] == "DISBURSED"

    # Simulated failed repayment
    fail_repay = c.post(
        f"/api/applications/{app_id}/repay",
        headers=_auth_header(b_token),
        json={"simulate_failure": True, "failure_reason": "Simulated wallet insufficient funds"},
    )
    assert fail_repay.status_code == 200
    assert fail_repay.get_json()["result"]["success"] is False
    assert fail_repay.get_json()["result"]["status"] == "failed"

    # Pay all 3 installments -> loan becomes COMPLETED
    for i in range(3):
        pay_ok = c.post(f"/api/applications/{app_id}/repay", headers=_auth_header(b_token), json={})
        assert pay_ok.status_code == 200
        assert pay_ok.get_json()["result"]["success"] is True

    final_detail = c.get(f"/api/applications/{app_id}", headers=_auth_header(b_token)).get_json()
    assert final_detail["contract_state"] == "COMPLETED"

    # Paying after completion is rejected
    over_repay = c.post(f"/api/applications/{app_id}/repay", headers=_auth_header(b_token), json={})
    assert over_repay.status_code == 409

    # Ledger verification passes before tampering
    verify_ok = c.get("/api/ledger/verify", headers=_auth_header(a_token)).get_json()
    assert verify_ok["is_valid"] is True

    # Simulate tampering -> verification catches it -> restore -> passes again
    tamper = c.post("/api/ledger/simulate-tamper", headers=_auth_header(a_token), json={})
    assert tamper.status_code == 200
    assert tamper.get_json()["verification"]["is_valid"] is False
    assert tamper.get_json()["verification"]["tampered_count"] >= 1

    restore = c.post("/api/ledger/restore-tamper", headers=_auth_header(a_token), json={})
    assert restore.status_code == 200
    assert restore.get_json()["verification"]["is_valid"] is True


def test_document_upload_retrieval_and_hash_verification(client):
    c, app = client
    b_token, _, _ = _register_and_token(c, "Doc Borrower", "docb@demo.local", "Secret123!", "borrower")
    c.post("/api/identity/verify", headers=_auth_header(b_token), json={"synthetic_id_ref": "DEMO-DOC-55"})
    app_id = c.post(
        "/api/applications",
        headers=_auth_header(b_token),
        json={
            "amount": 1800,
            "tenure_months": 6,
            "purpose": "Study equipment demo",
            "monthly_income": 3000,
            "monthly_expenses": 1000,
            "employment_type": "salaried",
            "employment_years": 2,
            "existing_debt": 0,
            "past_loans_count": 0,
            "on_time_repayments_pct": 100,
        },
    ).get_json()["id"]

    # Multipart upload
    payload_bytes = b"Synthetic Loan Agreement #1 - FinChain Demo"
    upload_resp = c.post(
        f"/api/applications/{app_id}/documents",
        headers=_auth_header(b_token),
        data={"file": (io.BytesIO(payload_bytes), "agreement.txt"), "doc_type": "loan_agreement"},
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    doc = upload_resp.get_json()["document"]
    assert doc["storage_mode"] == "local_fallback"
    assert doc["cid"].startswith("local-sha256-")

    # Download retrieves exact bytes
    dl = c.get(f"/api/documents/{doc['id']}/download", headers=_auth_header(b_token))
    assert dl.status_code == 200
    assert dl.data == payload_bytes

    # Integrity check passes
    ver = c.get(f"/api/documents/{doc['id']}/verify", headers=_auth_header(b_token)).get_json()
    assert ver["is_verified"] is True

    # Tamper stored object file on disk -> integrity check catches mismatch
    stored_file = Path(doc["storage_path"])
    stored_file.write_bytes(b"TAMPERED BYTES")
    ver_fail = c.get(f"/api/documents/{doc['id']}/verify", headers=_auth_header(b_token)).get_json()
    assert ver_fail["is_verified"] is False
    assert ver_fail["actual_sha256"] != ver_fail["expected_sha256"]

    # Also verify SQLite database has blocks & audit logs
    conn = get_connection(app.config["TEST_DB_FILE"])
    try:
        blocks_cnt = conn.execute("SELECT COUNT(*) AS c FROM blocks").fetchone()["c"]
        assert blocks_cnt >= 3
    finally:
        conn.close()
