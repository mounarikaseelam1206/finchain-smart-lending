import React, { useState } from "react";
import { api } from "../api";

export function riskBadgeClass(category) {
  if (category === "Low") return "badge badge-low";
  if (category === "Medium") return "badge badge-medium";
  if (category === "High") return "badge badge-high";
  return "badge badge-neutral";
}

export function stateBadgeClass(state) {
  if (state === "COMPLETED" || state === "APPROVED") return "badge badge-low";
  if (state === "DISBURSED" || state === "REPAYING") return "badge badge-info";
  if (state === "REJECTED") return "badge badge-high";
  return "badge badge-medium";
}

export default function ApplicationDetailPanel({ app, userRole, onRefresh }) {
  const [decisionReason, setDecisionReason] = useState("");
  const [decisionRate, setDecisionRate] = useState(String(app.interest_rate_pct || 12.0));
  const [escrowBalance, setEscrowBalance] = useState("25000");
  const [repayAmount, setRepayAmount] = useState("");
  const [failureReason, setFailureReason] = useState("Simulated insufficient demo wallet balance");

  const [docFile, setDocFile] = useState(null);
  const [docType, setDocType] = useState("loan_agreement");
  const [agreementText, setAgreementText] = useState(
    `FINCHAIN DEMO LOAN AGREEMENT\nApplication ID: #${app.id}\nRequested Principal: ${app.amount} DEMO-TOKENS\nTenure: ${app.tenure_months} months\nNotice: Synthetic hackathon prototype record only.`
  );

  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [docVerification, setDocVerification] = useState({});

  const isLenderOrAdmin = userRole === "lender" || userRole === "admin";
  const pred = app.ml_prediction;
  const totalRepayable = Number(app.total_repayable || 0);
  const totalRepaid = Number(app.total_repaid || 0);
  const repayPct = totalRepayable > 0 ? Math.min(100, Math.round((totalRepaid / totalRepayable) * 100)) : 0;

  async function runAction(fn, successMsg) {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await fn();
      setFeedback({ type: "success", text: successMsg || "Action completed and recorded on ledger." });
      if (onRefresh) await onRefresh(app.id);
      return res;
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
      if (onRefresh) await onRefresh(app.id);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(decision) {
    await runAction(
      () =>
        api.decideApplication(app.id, {
          decision,
          reason: decisionReason,
          interest_rate_pct: decisionRate ? Number(decisionRate) : undefined,
        }),
      `Application #${app.id} ${decision} and recorded on the hash-linked ledger.`
    );
  }

  async function handleDisburse(customEscrow) {
    await runAction(
      () =>
        api.disburseApplication(app.id, {
          simulated_escrow_balance: customEscrow !== undefined ? customEscrow : Number(escrowBalance),
        }),
      `Loan #${app.id} disbursed (simulated) and EMI schedule generated.`
    );
  }

  async function handleRepay(simulateFailure) {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.repayApplication(app.id, {
        amount: repayAmount ? Number(repayAmount) : undefined,
        simulate_failure: simulateFailure,
        failure_reason: simulateFailure ? failureReason : "",
      });
      if (res.result && res.result.success === false) {
        setFeedback({
          type: "warning",
          text: `Simulated repayment failed as expected: ${res.result.failure_reason} (Recorded on ledger)`,
        });
      } else {
        setFeedback({
          type: "success",
          text: `Installment #${res.result.installment_number} repaid (${res.result.amount_paid} demo tokens). Contract state: ${res.result.contract_state}`,
        });
      }
      if (onRefresh) await onRefresh(app.id);
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
      if (onRefresh) await onRefresh(app.id);
    } finally {
      setBusy(false);
    }
  }

  async function handleUploadFile(e) {
    e.preventDefault();
    if (!docFile) return;
    await runAction(
      () => api.uploadDocumentFile(app.id, docFile, docType),
      `Uploaded ${docFile.name} and anchored CID + SHA-256 hash on ledger.`
    );
    setDocFile(null);
  }

  async function handleUploadSampleAgreement() {
    await runAction(
      () => api.uploadDocumentText(app.id, `loan_agreement_app_${app.id}.txt`, agreementText, docType),
      `Generated & stored synthetic loan agreement for Application #${app.id}.`
    );
  }

  async function handleVerifyDoc(docId) {
    try {
      const res = await api.verifyDocument(docId);
      setDocVerification((prev) => ({ ...prev, [docId]: res }));
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  }

  return (
    <div>
      {feedback && (
        <div className={`alert alert-${feedback.type}`}>
          {feedback.text}
        </div>
      )}

      {/* Header Summary */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">
              Loan Application #{app.id} — {app.purpose}
            </h3>
            <p className="card-subtitle">
              Borrower: <strong>{app.borrower?.full_name}</strong> ({app.borrower?.email})
              {app.borrower_identity && (
                <>
                  {" · "}DID: <span className="mono">{app.borrower_identity.did}</span>{" "}
                  <span
                    className={`badge ${
                      app.borrower_identity.verification_status === "verified"
                        ? "badge-low"
                        : "badge-warning"
                    }`}
                  >
                    Identity: {app.borrower_identity.verification_status}
                  </span>
                </>
              )}
            </p>
          </div>
          <div className="flex-row">
            <span className={stateBadgeClass(app.contract_state)}>
              Contract State: {app.contract_state}
            </span>
            {pred && (
              <span className={riskBadgeClass(pred.risk_category)}>
                AI Risk: {pred.risk_category} ({pred.risk_score}/100)
              </span>
            )}
          </div>
        </div>

        <div className="grid-4" style={{ marginBottom: "0.75rem" }}>
          <div className="kpi-card">
            <div className="kpi-label">Requested Principal</div>
            <div className="kpi-value">{Number(app.amount).toLocaleString()}</div>
            <div className="kpi-note">Simulated Demo Tokens · {app.tenure_months} mo</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Monthly Income / Exp</div>
            <div className="kpi-value">
              {Number(app.monthly_income).toLocaleString()} / {Number(app.monthly_expenses).toLocaleString()}
            </div>
            <div className="kpi-note">
              {app.employment_type} ({app.employment_years} yrs)
            </div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Repayment History</div>
            <div className="kpi-value">{app.on_time_repayments_pct}%</div>
            <div className="kpi-note">
              Past Loans: {app.past_loans_count} · Existing Debt: {Number(app.existing_debt).toLocaleString()}
            </div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Simulated Repayment Progress</div>
            <div className="kpi-value">
              {totalRepaid.toLocaleString()} / {totalRepayable ? totalRepayable.toLocaleString() : "—"}
            </div>
            <div className="bar-track">
              <div className="bar-fill" style={{ width: `${repayPct}%` }} />
            </div>
          </div>
        </div>
      </div>

      {/* Explainable AI/ML Card */}
      {pred && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Explainable AI/ML Credit-Risk Assessment</h3>
              <p className="card-subtitle">
                Model: <span className="mono">{pred.model_version}</span> · Approval Readiness:{" "}
                <strong>{Math.round(Number(pred.approval_probability) * 100)}%</strong>
              </p>
            </div>
            <span className={riskBadgeClass(pred.risk_category)}>
              {pred.risk_category} Risk · Score {pred.risk_score}/100
            </span>
          </div>

          <div className="grid-2" style={{ marginBottom: "0.75rem" }}>
            <div>
              <strong style={{ fontSize: "0.86rem" }}>Top Influential Risk Factors</strong>
              <div style={{ marginTop: "0.5rem", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                {(pred.explanations || []).map((exp) => {
                  const pct = Math.min(100, Math.max(10, Math.round(Math.abs(exp.contribution) * 45)));
                  const color =
                    exp.impact === "increases_risk"
                      ? "#b91c1c"
                      : exp.impact === "reduces_risk"
                      ? "#15803d"
                      : "#475569";
                  return (
                    <div key={exp.feature}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.84rem" }}>
                        <span>{exp.summary}</span>
                        <span className="mono" style={{ color }}>
                          {exp.contribution >= 0 ? "+" : ""}
                          {exp.contribution}
                        </span>
                      </div>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${pct}%`, background: color }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div>
              <strong style={{ fontSize: "0.86rem" }}>Engineered Financial Ratios</strong>
              <div className="table-wrap" style={{ marginTop: "0.5rem" }}>
                <table>
                  <tbody>
                    {Object.entries(pred.engineered_features || {}).map(([k, v]) => (
                      <tr key={k}>
                        <td className="mono">{k}</td>
                        <td>
                          <strong>{Number(v).toFixed(3)}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="alert alert-info" style={{ marginTop: "0.75rem", marginBottom: 0 }}>
                {pred.disclaimer}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Lender Decision + Smart Contract Lifecycle Controls */}
      <div className="grid-2">
        {isLenderOrAdmin && (
          <div className="card" style={{ marginBottom: 0 }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Lender Decision &amp; Smart-Contract Controls</h3>
                <p className="card-subtitle">
                  Local smart-contract simulation validates preconditions before state changes.
                </p>
              </div>
            </div>

            {app.contract_state === "SUBMITTED" ? (
              <div>
                <div className="form-grid" style={{ marginBottom: "0.75rem" }}>
                  <div className="form-field">
                    <label htmlFor={`rate-${app.id}`}>Simulated Annual Rate (%)</label>
                    <input
                      id={`rate-${app.id}`}
                      type="number"
                      step="0.5"
                      min="1"
                      max="36"
                      value={decisionRate}
                      onChange={(e) => setDecisionRate(e.target.value)}
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor={`reason-${app.id}`}>Mandatory Decision Reason</label>
                    <input
                      id={`reason-${app.id}`}
                      type="text"
                      value={decisionReason}
                      onChange={(e) => setDecisionReason(e.target.value)}
                      placeholder="e.g., Verified DID and affordable EMI ratio"
                    />
                  </div>
                </div>
                <div className="flex-row">
                  <button
                    type="button"
                    className="btn btn-success"
                    disabled={busy}
                    onClick={() => handleDecision("approved")}
                  >
                    Approve Loan
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger"
                    disabled={busy}
                    onClick={() => handleDecision("rejected")}
                  >
                    Reject Loan
                  </button>
                </div>
              </div>
            ) : (
              <div className="alert alert-info">
                Decision recorded. Current contract state: <strong>{app.contract_state}</strong>.
                {app.decisions && app.decisions[0] && (
                  <div style={{ marginTop: "0.3rem" }}>
                    Reason: &ldquo;{app.decisions[0].reason}&rdquo; (by {app.decisions[0].lender_name})
                  </div>
                )}
              </div>
            )}

            <div className="spacer" />
            <strong style={{ fontSize: "0.86rem" }}>Smart-Contract Disbursement Simulation</strong>
            <div className="form-grid" style={{ marginTop: "0.45rem", marginBottom: "0.65rem" }}>
              <div className="form-field">
                <label htmlFor={`escrow-${app.id}`}>Simulated Escrow Pool Balance</label>
                <input
                  id={`escrow-${app.id}`}
                  type="number"
                  value={escrowBalance}
                  onChange={(e) => setEscrowBalance(e.target.value)}
                />
              </div>
            </div>
            <div className="flex-row">
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={() => handleDisburse()}
                title="Tests smart-contract disbursement; rejects automatically if loan is not APPROVED or escrow is insufficient."
              >
                Execute Contract Disbursement
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={busy}
                onClick={() => handleDisburse(50)}
                title="Deliberately passes insufficient escrow (50) to demonstrate smart-contract rejection."
              >
                Test Invalid Low-Escrow Disbursement
              </button>
            </div>
          </div>
        )}

        {/* Repayment Simulation Controls */}
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">Smart-Contract Repayment Simulation</h3>
              <p className="card-subtitle">
                Demonstrate both valid installment settlement and failed/invalid contract conditions.
              </p>
            </div>
          </div>

          <div className="form-grid" style={{ marginBottom: "0.75rem" }}>
            <div className="form-field">
              <label htmlFor={`repay-amt-${app.id}`}>
                Installment Amount (leave blank for exact EMI: {app.emi_amount || "—"})
              </label>
              <input
                id={`repay-amt-${app.id}`}
                type="number"
                step="0.01"
                value={repayAmount}
                onChange={(e) => setRepayAmount(e.target.value)}
                placeholder={app.emi_amount ? String(app.emi_amount) : "Auto EMI"}
              />
            </div>
            <div className="form-field">
              <label htmlFor={`fail-reason-${app.id}`}>Failure Reason (for failed payment test)</label>
              <input
                id={`fail-reason-${app.id}`}
                type="text"
                value={failureReason}
                onChange={(e) => setFailureReason(e.target.value)}
              />
            </div>
          </div>

          <div className="flex-row">
            <button
              type="button"
              className="btn btn-success"
              disabled={busy}
              onClick={() => handleRepay(false)}
            >
              Pay Next Installment (Valid)
            </button>
            <button
              type="button"
              className="btn btn-warning"
              disabled={busy}
              onClick={() => handleRepay(true)}
            >
              Simulate Failed Payment
            </button>
          </div>
          <p className="card-subtitle" style={{ marginTop: "0.6rem" }}>
            Note: Clicking &ldquo;Pay Next Installment&rdquo; before disbursement or after completion also
            demonstrates a smart-contract rejected transaction logged on the ledger.
          </p>
        </div>
      </div>

      <div className="spacer" />

      {/* Repayment Schedule */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Simulated Repayment Schedule</h3>
            <p className="card-subtitle">
              EMI: {app.emi_amount ? `${app.emi_amount} demo tokens` : "Generated upon disbursement"}
            </p>
          </div>
        </div>
        {app.repayments && app.repayments.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Due Date</th>
                  <th>Amount Due</th>
                  <th>Amount Paid</th>
                  <th>Status</th>
                  <th>Failure / Tx Hash</th>
                </tr>
              </thead>
              <tbody>
                {app.repayments.map((r) => (
                  <tr key={r.id}>
                    <td>{r.installment_number}</td>
                    <td>{r.due_date}</td>
                    <td>{Number(r.amount_due).toFixed(2)}</td>
                    <td>{Number(r.amount_paid).toFixed(2)}</td>
                    <td>
                      <span
                        className={`badge ${
                          r.status === "paid"
                            ? "badge-low"
                            : r.status === "failed"
                            ? "badge-high"
                            : "badge-neutral"
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td>
                      {r.failure_reason && (
                        <div style={{ color: "#b91c1c", fontSize: "0.8rem" }}>{r.failure_reason}</div>
                      )}
                      {r.tx_hash && <div className="mono">{r.tx_hash.slice(0, 22)}...</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="card-subtitle">No repayment schedule yet. Disburse an approved loan to generate installments.</p>
        )}
      </div>

      {/* Documents & IPFS / Local Content-Addressed Storage */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Loan Agreements &amp; Decentralized Document Storage</h3>
            <p className="card-subtitle">
              Stores documents via IPFS HTTP API when connected, or clearly labelled local content-addressed fallback.
            </p>
          </div>
        </div>

        <div className="grid-2" style={{ marginBottom: "1rem" }}>
          <form onSubmit={handleUploadFile}>
            <div className="form-grid" style={{ marginBottom: "0.6rem" }}>
              <div className="form-field">
                <label htmlFor={`doc-type-${app.id}`}>Document Type</label>
                <select
                  id={`doc-type-${app.id}`}
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                >
                  <option value="loan_agreement">Loan Agreement</option>
                  <option value="income_proof_synthetic">Synthetic Income Proof</option>
                  <option value="supporting_document">Supporting Document</option>
                </select>
              </div>
              <div className="form-field">
                <label htmlFor={`doc-file-${app.id}`}>Select File (Synthetic Demo Only)</label>
                <input
                  id={`doc-file-${app.id}`}
                  type="file"
                  onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                />
              </div>
            </div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !docFile}>
              Upload File &amp; Anchor CID
            </button>
          </form>

          <div>
            <div className="form-field" style={{ marginBottom: "0.5rem" }}>
              <label htmlFor={`agr-txt-${app.id}`}>Quick Generate &amp; Store Synthetic Agreement</label>
              <textarea
                id={`agr-txt-${app.id}`}
                rows={3}
                value={agreementText}
                onChange={(e) => setAgreementText(e.target.value)}
              />
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={busy}
              onClick={handleUploadSampleAgreement}
            >
              Store Sample Agreement &amp; Compute CID
            </button>
          </div>
        </div>

        {app.documents && app.documents.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>File</th>
                  <th>Storage Mode</th>
                  <th>Content Identifier (CID)</th>
                  <th>SHA-256 Hash</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {app.documents.map((doc) => {
                  const ver = docVerification[doc.id];
                  return (
                    <tr key={doc.id}>
                      <td>
                        <strong>{doc.filename}</strong>
                        <div className="card-subtitle">{doc.doc_type} · {doc.file_size} bytes</div>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            doc.storage_mode === "ipfs" ? "badge-low" : "badge-info"
                          }`}
                        >
                          {doc.storage_mode === "ipfs" ? "IPFS Node" : "Local Fallback"}
                        </span>
                      </td>
                      <td className="mono">{doc.cid}</td>
                      <td className="mono">{doc.sha256_hash.slice(0, 24)}...</td>
                      <td>
                        <div className="flex-row">
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => api.downloadDocument(doc.id, doc.filename)}
                          >
                            Retrieve
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleVerifyDoc(doc.id)}
                          >
                            Verify Hash
                          </button>
                        </div>
                        {ver && (
                          <div style={{ marginTop: "0.35rem" }}>
                            <span className={`badge ${ver.is_verified ? "badge-low" : "badge-high"}`}>
                              {ver.is_verified ? "SHA-256 Match Verified" : "HASH MISMATCH DETECTED"}
                            </span>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="card-subtitle">No documents uploaded for this application yet.</p>
        )}
      </div>

      {/* Per-Application Ledger Timeline */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Tamper-Evident Ledger Event Timeline</h3>
            <p className="card-subtitle">
              Chronological hash-linked blocks for Application #{app.id} (Local Prototype Simulation).
            </p>
          </div>
        </div>
        {app.ledger_events && app.ledger_events.length > 0 ? (
          <div className="timeline">
            {app.ledger_events.map((ev) => (
              <div
                key={ev.block_index}
                className={`timeline-item ${ev.status === "rejected" ? "rejected" : ""}`}
              >
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.4rem" }}>
                  <div>
                    <strong>Block #{ev.block_index}</strong> ·{" "}
                    <span className="badge badge-info">{ev.event_type}</span>{" "}
                    <span className={`badge ${ev.status === "confirmed" ? "badge-low" : "badge-high"}`}>
                      {ev.status}
                    </span>
                  </div>
                  <span className="card-subtitle">{new Date(ev.timestamp).toLocaleString()}</span>
                </div>
                <div className="mono" style={{ marginTop: "0.35rem" }}>
                  Block Hash: {ev.current_hash} | Prev: {ev.previous_hash.slice(0, 20)}...
                </div>
                <div className="mono" style={{ color: "#475569", marginTop: "0.2rem" }}>
                  Payload: {JSON.stringify(ev.block_data?.payload || {})}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="card-subtitle">No ledger events recorded yet.</p>
        )}
      </div>
    </div>
  );
}
