import React, { useEffect, useState } from "react";
import { api } from "../api";
import ApplicationDetailPanel, { riskBadgeClass, stateBadgeClass } from "./ApplicationDetailPanel";

export default function LenderView({ user }) {
  const [apps, setApps] = useState([]);
  const [selectedApp, setSelectedApp] = useState(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadQueue(selectId = null) {
    setLoading(true);
    setError("");
    try {
      const res = await api.listApplications({
        search,
        status: statusFilter,
        risk: riskFilter,
      });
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
    loadQueue();
  }, [statusFilter, riskFilter]);

  function handleSearchSubmit(e) {
    e.preventDefault();
    loadQueue();
  }

  const pendingCount = apps.filter((a) => a.contract_state === "SUBMITTED").length;
  const activeCount = apps.filter((a) => ["APPROVED", "DISBURSED", "REPAYING"].includes(a.contract_state)).length;
  const completedCount = apps.filter((a) => a.contract_state === "COMPLETED").length;
  const disbursedTotal = apps
    .filter((a) => ["DISBURSED", "REPAYING", "COMPLETED"].includes(a.contract_state))
    .reduce((acc, a) => acc + Number(a.amount || 0), 0);

  return (
    <div>
      {error && <div className="alert alert-error">{error}</div>}

      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-label">Pending Decisions</div>
          <div className="kpi-value">{pendingCount}</div>
          <div className="kpi-note">Awaiting lender review</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Active Loans</div>
          <div className="kpi-value">{activeCount}</div>
          <div className="kpi-note">Approved / Disbursed / Repaying</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Completed Loans</div>
          <div className="kpi-value">{completedCount}</div>
          <div className="kpi-note">Fully repaid in simulation</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Simulated Disbursed</div>
          <div className="kpi-value">{disbursedTotal.toLocaleString()}</div>
          <div className="kpi-note">Demo credit pool</div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Lender Application Queue &amp; Risk Screening</h3>
            <p className="card-subtitle">
              Inspect synthetic borrower identity status, repayment history, AI risk explanation, and execute smart-contract actions.
            </p>
          </div>
          <form onSubmit={handleSearchSubmit} className="flex-row">
            <input
              type="text"
              placeholder="Search borrower, email, purpose..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{
                border: "1px solid #cbd5e1",
                borderRadius: "8px",
                padding: "0.4rem 0.65rem",
              }}
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              style={{ border: "1px solid #cbd5e1", borderRadius: "8px", padding: "0.4rem 0.65rem" }}
            >
              <option value="">All Statuses</option>
              <option value="submitted">Submitted</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="disbursed">Disbursed</option>
              <option value="repaying">Repaying</option>
              <option value="completed">Completed</option>
            </select>
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              style={{ border: "1px solid #cbd5e1", borderRadius: "8px", padding: "0.4rem 0.65rem" }}
            >
              <option value="">All Risk Tiers</option>
              <option value="Low">Low Risk</option>
              <option value="Medium">Medium Risk</option>
              <option value="High">High Risk</option>
            </select>
            <button type="submit" className="btn btn-primary btn-sm">
              Search
            </button>
          </form>
        </div>

        {loading ? (
          <p className="card-subtitle">Loading loan queue...</p>
        ) : apps.length === 0 ? (
          <p className="card-subtitle">No matching loan applications found.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Borrower &amp; Demo DID</th>
                  <th>Requested</th>
                  <th>Repayment History</th>
                  <th>AI Risk Result</th>
                  <th>Contract State</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {apps.map((a) => (
                  <tr key={a.id}>
                    <td>#{a.id}</td>
                    <td>
                      <strong>{a.borrower_name}</strong>
                      <div className="card-subtitle">
                        <span
                          className={`badge ${
                            a.borrower_identity_status === "verified" ? "badge-low" : "badge-warning"
                          }`}
                        >
                          ID: {a.borrower_identity_status || "pending"}
                        </span>
                      </div>
                    </td>
                    <td>
                      {Number(a.amount).toLocaleString()} ({a.tenure_months}m)
                      <div className="card-subtitle">{a.purpose}</div>
                    </td>
                    <td>
                      {a.on_time_repayments_pct}% on-time
                      <div className="card-subtitle">{a.past_loans_count} past loans</div>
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
                      <button
                        type="button"
                        className={`btn btn-sm ${
                          selectedApp?.id === a.id ? "btn-primary" : "btn-secondary"
                        }`}
                        onClick={() => loadQueue(a.id)}
                      >
                        {selectedApp?.id === a.id ? "Reviewing" : "Review"}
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
          onRefresh={(id) => loadQueue(id)}
        />
      )}
    </div>
  );
}
