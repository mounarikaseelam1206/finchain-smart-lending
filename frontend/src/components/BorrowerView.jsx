import React, { useEffect, useState } from "react";
import { api } from "../api";
import ApplicationDetailPanel, { riskBadgeClass, stateBadgeClass } from "./ApplicationDetailPanel";

export default function BorrowerView({ user, identity, onIdentityUpdated }) {
  const [apps, setApps] = useState([]);
  const [selectedApp, setSelectedApp] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  // Demo Identity Form
  const [syntheticIdRef, setSyntheticIdRef] = useState("DEMO-MICRO-2026");
  const [personaCategory, setPersonaCategory] = useState("micro_enterprise");
  const [verifyingId, setVerifyingId] = useState(false);

  // Loan Application Form
  const [form, setForm] = useState({
    amount: "5000",
    tenure_months: "12",
    purpose: "Workshop equipment upgrade (Synthetic Demo)",
    monthly_income: "4200",
    monthly_expenses: "1600",
    employment_type: "micro_enterprise",
    employment_years: "3.5",
    existing_debt: "800",
    past_loans_count: "2",
    on_time_repayments_pct: "94",
  });
  const [preview, setPreview] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  async function loadApps(selectId = null) {
    setLoading(true);
    setError("");
    try {
      const res = await api.listApplications();
      const list = res.applications || [];
      setApps(list);
      const targetId = selectId || (selectedApp && selectedApp.id) || (list[0] && list[0].id);
      if (targetId) {
        const detail = await api.getApplication(targetId);
        setSelectedApp(detail);
      } else {
        setSelectedApp(null);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadApps();
  }, []);

  async function handleVerifyIdentity(e) {
    e.preventDefault();
    setError("");
    setSuccessMsg("");
    setVerifyingId(true);
    try {
      const res = await api.verifyIdentity({
        synthetic_id_ref: syntheticIdRef,
        persona_category: personaCategory,
        attestation_accepted: true,
      });
      onIdentityUpdated(res.identity);
      setSuccessMsg("Synthetic Demo Digital Identity verified with signed verifiable credential proof.");
    } catch (err) {
      setError(err.message);
    } finally {
      setVerifyingId(false);
    }
  }

  async function handlePreviewMl() {
    setError("");
    setSuccessMsg("");
    try {
      const res = await api.mlPreview(form);
      setPreview(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmitApplication(e) {
    e.preventDefault();
    setError("");
    setSuccessMsg("");
    setSubmitting(true);
    try {
      const created = await api.submitApplication(form);
      setSuccessMsg(`Loan Application #${created.id} submitted, scored by AI/ML, and anchored on the ledger.`);
      setPreview(null);
      await loadApps(created.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  const totalBorrowed = apps
    .filter((a) => ["DISBURSED", "REPAYING", "COMPLETED"].includes(a.contract_state))
    .reduce((acc, a) => acc + Number(a.amount || 0), 0);
  const totalRepaid = apps.reduce((acc, a) => acc + Number(a.total_repaid || 0), 0);

  return (
    <div>
      {error && <div className="alert alert-error">{error}</div>}
      {successMsg && <div className="alert alert-success">{successMsg}</div>}

      {/* Summary KPIs */}
      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-label">Demo Identity Status</div>
          <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
            {identity?.verification_status === "verified" ? "Verified DID" : "Pending Verification"}
          </div>
          <div className="kpi-note mono">{identity?.did || "Not issued"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">My Applications</div>
          <div className="kpi-value">{apps.length}</div>
          <div className="kpi-note">Borrower: {user.full_name}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Disbursed (Simulated)</div>
          <div className="kpi-value">{totalBorrowed.toLocaleString()}</div>
          <div className="kpi-note">Demo credit tokens</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Total Repaid (Simulated)</div>
          <div className="kpi-value">{totalRepaid.toLocaleString()}</div>
          <div className="kpi-note">Across all active loans</div>
        </div>
      </div>

      {/* Synthetic Digital Identity Card */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">1. Synthetic Demo Digital Identity (DID) &amp; Signed Credential</h3>
            <p className="card-subtitle">
              Demo-only credential proof. Real Aadhaar, PAN, or government ID numbers are actively rejected.
            </p>
          </div>
          <span
            className={`badge ${
              identity?.verification_status === "verified" ? "badge-low" : "badge-warning"
            }`}
          >
            {identity?.verification_status === "verified" ? "Verified Demo DID" : "Pending"}
          </span>
        </div>

        <div className="grid-2" style={{ marginBottom: 0 }}>
          <form onSubmit={handleVerifyIdentity}>
            <div className="form-grid" style={{ marginBottom: "0.75rem" }}>
              <div className="form-field">
                <label htmlFor="syn-id">Synthetic Demo Identifier</label>
                <input
                  id="syn-id"
                  type="text"
                  required
                  value={syntheticIdRef}
                  onChange={(e) => setSyntheticIdRef(e.target.value)}
                  placeholder="e.g., DEMO-MICRO-2026"
                />
              </div>
              <div className="form-field">
                <label htmlFor="persona-cat">Synthetic Persona Category</label>
                <select
                  id="persona-cat"
                  value={personaCategory}
                  onChange={(e) => setPersonaCategory(e.target.value)}
                >
                  <option value="micro_enterprise">Micro-Enterprise</option>
                  <option value="student_part_time">Student / Part-Time</option>
                  <option value="self_employed">Self-Employed Artisan</option>
                  <option value="salaried">Salaried Worker</option>
                </select>
              </div>
            </div>
            <button type="submit" className="btn btn-primary" disabled={verifyingId}>
              {verifyingId
                ? "Issuing Signed Proof..."
                : identity?.verification_status === "verified"
                ? "Re-Issue / Update Demo Identity"
                : "Verify Synthetic Demo Identity"}
            </button>
          </form>

          {identity && (
            <div className="alert alert-info" style={{ marginBottom: 0 }}>
              <div>
                <strong>DID:</strong> <span className="mono">{identity.did}</span>
              </div>
              <div>
                <strong>Synthetic Ref:</strong> <span className="mono">{identity.synthetic_id_ref}</span>
              </div>
              <div>
                <strong>HMAC Proof Signature:</strong>{" "}
                <span className="mono">{identity.proof_signature?.slice(0, 32)}...</span>
              </div>
              <div>
                <strong>Signature Check:</strong>{" "}
                <span className={`badge ${identity.signature_valid !== false ? "badge-low" : "badge-high"}`}>
                  {identity.signature_valid !== false ? "Valid Signed Demo Proof" : "Invalid Signature"}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Loan Application Form */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">2. Submit Synthetic Loan Application &amp; Run AI/ML Assessment</h3>
            <p className="card-subtitle">
              All financial inputs are synthetic demonstration values. No protected attributes are collected.
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmitApplication}>
          <div className="form-grid">
            <div className="form-field">
              <label htmlFor="loan-amt">Requested Amount (Demo Tokens)</label>
              <input
                id="loan-amt"
                type="number"
                min="100"
                max="100000"
                required
                value={form.amount}
                onChange={(e) => setForm({ ...form, amount: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-tenure">Tenure (Months)</label>
              <select
                id="loan-tenure"
                value={form.tenure_months}
                onChange={(e) => setForm({ ...form, tenure_months: e.target.value })}
              >
                <option value="3">3 Months</option>
                <option value="6">6 Months</option>
                <option value="12">12 Months</option>
                <option value="18">18 Months</option>
                <option value="24">24 Months</option>
                <option value="36">36 Months</option>
                <option value="48">48 Months</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="loan-income">Monthly Income (Demo Units)</label>
              <input
                id="loan-income"
                type="number"
                min="1"
                required
                value={form.monthly_income}
                onChange={(e) => setForm({ ...form, monthly_income: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-expenses">Monthly Expenses</label>
              <input
                id="loan-expenses"
                type="number"
                min="0"
                required
                value={form.monthly_expenses}
                onChange={(e) => setForm({ ...form, monthly_expenses: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-emp">Employment Type</label>
              <select
                id="loan-emp"
                value={form.employment_type}
                onChange={(e) => setForm({ ...form, employment_type: e.target.value })}
              >
                <option value="salaried">Salaried</option>
                <option value="micro_enterprise">Micro-Enterprise</option>
                <option value="self_employed">Self-Employed</option>
                <option value="student_part_time">Student / Part-Time</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="loan-years">Employment Years</label>
              <input
                id="loan-years"
                type="number"
                step="0.5"
                min="0"
                required
                value={form.employment_years}
                onChange={(e) => setForm({ ...form, employment_years: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-debt">Existing Debt</label>
              <input
                id="loan-debt"
                type="number"
                min="0"
                required
                value={form.existing_debt}
                onChange={(e) => setForm({ ...form, existing_debt: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-past">Past Loans Count</label>
              <input
                id="loan-past"
                type="number"
                min="0"
                required
                value={form.past_loans_count}
                onChange={(e) => setForm({ ...form, past_loans_count: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-ontime">On-Time Repayment History (%)</label>
              <input
                id="loan-ontime"
                type="number"
                min="0"
                max="100"
                step="0.5"
                required
                value={form.on_time_repayments_pct}
                onChange={(e) => setForm({ ...form, on_time_repayments_pct: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label htmlFor="loan-purpose">Purpose</label>
              <input
                id="loan-purpose"
                type="text"
                required
                value={form.purpose}
                onChange={(e) => setForm({ ...form, purpose: e.target.value })}
              />
            </div>
          </div>

          <div className="flex-row" style={{ marginTop: "1rem" }}>
            <button type="button" className="btn btn-secondary" onClick={handlePreviewMl}>
              Preview AI/ML Risk Score
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting || identity?.verification_status !== "verified"}
              title={
                identity?.verification_status !== "verified"
                  ? "Verify Synthetic Demo Identity first"
                  : "Submit application"
              }
            >
              {submitting ? "Submitting & Scoring..." : "Submit Application to Ledger"}
            </button>
            {identity?.verification_status !== "verified" && (
              <span className="card-subtitle" style={{ color: "#b45309" }}>
                Complete Step 1 (Demo Identity Verification) to enable submission.
              </span>
            )}
          </div>
        </form>

        {preview && (
          <div className="alert alert-info" style={{ marginTop: "1rem", marginBottom: 0 }}>
            <div className="flex-row" style={{ justifyContent: "space-between" }}>
              <strong>Live AI/ML Risk Preview ({preview.model_version})</strong>
              <span className={riskBadgeClass(preview.risk_category)}>
                {preview.risk_category} Risk · Score {preview.risk_score}/100
              </span>
            </div>
            <ul style={{ margin: "0.5rem 0", paddingLeft: "1.2rem" }}>
              {(preview.explanations || []).map((ex) => (
                <li key={ex.feature}>{ex.summary}</li>
              ))}
            </ul>
            <small>{preview.disclaimer}</small>
          </div>
        )}
      </div>

      {/* Applications List */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">3. My Loan Applications</h3>
            <p className="card-subtitle">Select any application to inspect AI assessment, repayments, documents, and ledger timeline.</p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => loadApps()}>
            Refresh
          </button>
        </div>

        {loading ? (
          <p className="card-subtitle">Loading applications...</p>
        ) : apps.length === 0 ? (
          <p className="card-subtitle">No applications submitted yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Purpose</th>
                  <th>Amount / Tenure</th>
                  <th>AI Risk</th>
                  <th>Contract State</th>
                  <th>Repaid</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {apps.map((a) => (
                  <tr key={a.id}>
                    <td>#{a.id}</td>
                    <td>{a.purpose}</td>
                    <td>
                      {Number(a.amount).toLocaleString()} / {a.tenure_months}m
                    </td>
                    <td>
                      {a.risk_category ? (
                        <span className={riskBadgeClass(a.risk_category)}>
                          {a.risk_category} ({a.risk_score})
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      <span className={stateBadgeClass(a.contract_state)}>{a.contract_state}</span>
                    </td>
                    <td>
                      {Number(a.total_repaid || 0).toLocaleString()} /{" "}
                      {a.total_repayable ? Number(a.total_repayable).toLocaleString() : "—"}
                    </td>
                    <td>
                      <button
                        type="button"
                        className={`btn btn-sm ${
                          selectedApp?.id === a.id ? "btn-primary" : "btn-secondary"
                        }`}
                        onClick={() => loadApps(a.id)}
                      >
                        {selectedApp?.id === a.id ? "Viewing" : "Inspect"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selectedApp && (
        <ApplicationDetailPanel
          app={selectedApp}
          userRole={user.role}
          onRefresh={(id) => loadApps(id)}
        />
      )}
    </div>
  );
}
