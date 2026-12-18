import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function AdminView({ currentUserId }) {
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  async function loadAll() {
    setLoading(true);
    setError("");
    try {
      const [ov, usr, logs] = await Promise.all([
        api.adminOverview(),
        api.adminUsers(),
        api.adminAuditLogs(),
      ]);
      setOverview(ov);
      setUsers(usr.users || []);
      setAuditLogs(logs.audit_logs || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function toggleUser(user) {
    setError("");
    setMsg("");
    try {
      await api.adminToggleUser(user.id, !user.is_active);
      setMsg(`Updated account status for ${user.email}.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading && !overview) {
    return <div className="card">Loading administrator dashboard...</div>;
  }

  const totals = overview?.totals || {};
  const ledger = overview?.ledger_validation || {};
  const storage = overview?.storage_status || {};

  return (
    <div>
      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-success">{msg}</div>}

      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-label">Registered Users</div>
          <div className="kpi-value">{totals.users ?? 0}</div>
          <div className="kpi-note">Borrowers, Lenders &amp; Admins</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Applications / Pending</div>
          <div className="kpi-value">
            {totals.applications ?? 0} / {totals.pending_decisions ?? 0}
          </div>
          <div className="kpi-note">Active Loans: {totals.active_loans ?? 0} · Completed: {totals.completed_loans ?? 0}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Ledger Transactions</div>
          <div className="kpi-value">{totals.transactions ?? 0}</div>
          <div className="kpi-note">
            Integrity:{" "}
            <span className={`badge ${ledger.is_valid ? "badge-low" : "badge-high"}`}>
              {ledger.is_valid ? `VALID (${ledger.total_blocks} blocks)` : "TAMPER DETECTED"}
            </span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Document Storage Mode</div>
          <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
            {storage.active_mode === "ipfs" ? "IPFS Connected" : "Local Fallback"}
          </div>
          <div className="kpi-note">
            {totals.documents ?? 0} stored docs · {storage.label}
          </div>
        </div>
      </div>

      {/* User Management */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">User &amp; Demo Identity Management</h3>
            <p className="card-subtitle">Manage platform accounts and inspect synthetic DID verification status.</p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadAll}>
            Refresh Data
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Name &amp; Email</th>
                <th>Role</th>
                <th>Synthetic DID</th>
                <th>Account Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>#{u.id}</td>
                  <td>
                    <strong>{u.full_name}</strong>
                    <div className="card-subtitle">{u.email}</div>
                  </td>
                  <td>
                    <span className="badge badge-info">{u.role}</span>
                  </td>
                  <td>
                    <div className="mono">{u.did || "—"}</div>
                    <span
                      className={`badge ${
                        u.verification_status === "verified" ? "badge-low" : "badge-warning"
                      }`}
                    >
                      {u.verification_status || "unverified"}
                    </span>
                  </td>
                  <td>
                    <span className={`badge ${u.is_active ? "badge-low" : "badge-high"}`}>
                      {u.is_active ? "Active" : "Deactivated"}
                    </span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={u.id === currentUserId}
                      title={
                        u.id === currentUserId
                          ? "Cannot deactivate your own active admin session"
                          : "Toggle account active status"
                      }
                      onClick={() => toggleUser(u)}
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Logs */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Platform Security &amp; Governance Audit History</h3>
            <p className="card-subtitle">Tracks authentication, identity proofs, contract decisions, and tamper checks.</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Status</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log) => (
                <tr key={log.id}>
                  <td>{new Date(log.created_at).toLocaleString()}</td>
                  <td>
                    {log.actor_name || "System"}{" "}
                    <span className="badge badge-neutral">{log.user_role}</span>
                  </td>
                  <td className="mono">{log.action}</td>
                  <td className="mono">
                    {log.resource_type} {log.resource_id ? `#${log.resource_id}` : ""}
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        log.status === "success"
                          ? "badge-low"
                          : log.status === "denied"
                          ? "badge-warning"
                          : "badge-high"
                      }`}
                    >
                      {log.status}
                    </span>
                  </td>
                  <td className="mono">{JSON.stringify(log.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
