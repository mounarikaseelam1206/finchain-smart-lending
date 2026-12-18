import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function LedgerView({ userRole }) {
  const [blocks, setBlocks] = useState([]);
  const [verification, setVerification] = useState(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState(null);

  async function loadLedger() {
    setLoading(true);
    setError("");
    try {
      const [blkRes, verRes] = await Promise.all([api.ledgerBlocks(), api.verifyLedger()]);
      setBlocks(blkRes.blocks || []);
      setNotice(blkRes.simulation_notice || "");
      setVerification(verRes);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadLedger();
  }, []);

  async function handleVerify() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.verifyLedger();
      setVerification(res);
      setFeedback({
        type: res.is_valid ? "success" : "error",
        text: res.is_valid
          ? `Chain integrity verified: all ${res.checked_blocks} blocks match SHA-256 links.`
          : `TAMPERING DETECTED on ${res.tampered_count} block(s)! Inspect details below.`,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSimulateTamper() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.simulateTamper();
      setVerification(res.verification);
      await loadLedger();
      setFeedback({ type: "warning", text: res.message });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRestoreTamper() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.restoreTamper();
      setVerification(res.verification);
      await loadLedger();
      setFeedback({ type: "success", text: res.message });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {error && <div className="alert alert-error">{error}</div>}
      {feedback && <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>}

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Hash-Linked Append-Only Ledger &amp; Tamper Detection</h3>
            <p className="card-subtitle">
              {notice || "Local Prototype Simulation (SQLite SHA-256 hash chain — not a deployed public blockchain)."}
            </p>
          </div>
          <div className="flex-row">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={handleVerify}>
              Verify Chain Integrity
            </button>
            {userRole === "admin" ? (
              <>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  disabled={busy}
                  onClick={handleSimulateTamper}
                >
                  Simulate Block Tampering
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={busy}
                  onClick={handleRestoreTamper}
                >
                  Restore Original Block
                </button>
              </>
            ) : (
              <span className="card-subtitle">
                (Admin role unlocks reversible tamper-demo controls)
              </span>
            )}
          </div>
        </div>

        {verification && (
          <div className={`alert ${verification.is_valid ? "alert-success" : "alert-error"}`}>
            <div className="flex-row" style={{ justifyContent: "space-between" }}>
              <strong>
                {verification.is_valid
                  ? `LEDGER INTEGRITY VALIDATED — ${verification.checked_blocks} blocks verified`
                  : `TAMPER ALERT — ${verification.tampered_count} block(s) failed SHA-256 verification`}
              </strong>
              <span className="card-subtitle">Checked: {new Date(verification.verified_at).toLocaleString()}</span>
            </div>
            {!verification.is_valid && verification.tampered_blocks?.length > 0 && (
              <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.2rem" }}>
                {verification.tampered_blocks.map((tb) => (
                  <li key={tb.block_index} className="mono">
                    Block #{tb.block_index}: {tb.reasons.join("; ")}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {loading ? (
          <p className="card-subtitle">Loading ledger blocks...</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Block #</th>
                  <th>Event &amp; Action</th>
                  <th>App ID</th>
                  <th>Previous Hash</th>
                  <th>Current Hash</th>
                  <th>Payload</th>
                </tr>
              </thead>
              <tbody>
                {blocks.map((b) => (
                  <tr key={b.block_index}>
                    <td>
                      <strong>#{b.block_index}</strong>
                      <div className="card-subtitle">{new Date(b.timestamp).toLocaleTimeString()}</div>
                    </td>
                    <td>
                      <span className="badge badge-info">{b.event_type}</span>
                      <div className="card-subtitle mono">{b.contract_action}</div>
                      <span className={`badge ${b.status === "confirmed" ? "badge-low" : "badge-high"}`}>
                        {b.status}
                      </span>
                    </td>
                    <td>{b.application_id ? `#${b.application_id}` : "—"}</td>
                    <td className="mono">{b.previous_hash.slice(0, 18)}...</td>
                    <td className="mono">{b.current_hash.slice(0, 18)}...</td>
                    <td className="mono">{JSON.stringify(b.block_data?.payload || b.block_data)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
