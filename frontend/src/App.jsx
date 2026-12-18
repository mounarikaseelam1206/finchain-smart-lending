import React, { useEffect, useState } from "react";
import { api, getStoredToken, setStoredToken } from "./api";
import AuthView from "./components/AuthView";
import BorrowerView from "./components/BorrowerView";
import LenderView from "./components/LenderView";
import AdminView from "./components/AdminView";
import LedgerView from "./components/LedgerView";
import MlInsightsView from "./components/MlInsightsView";

export default function App() {
  const [user, setUser] = useState(null);
  const [identity, setIdentity] = useState(null);
  const [health, setHealth] = useState(null);
  const [activeTab, setActiveTab] = useState("dashboard");
  const [booting, setBooting] = useState(true);

  async function loadHealth() {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  }

  useEffect(() => {
    async function init() {
      await loadHealth();
      const token = getStoredToken();
      if (token) {
        try {
          const me = await api.me();
          setUser(me.user);
          setIdentity(me.identity);
        } catch {
          setStoredToken("");
        }
      }
      setBooting(false);
    }
    init();
  }, []);

  function handleAuthenticated(authResult) {
    setStoredToken(authResult.token);
    setUser(authResult.user);
    setIdentity(authResult.identity);
    setActiveTab("dashboard");
    loadHealth();
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // Clear local session regardless
    }
    setStoredToken("");
    setUser(null);
    setIdentity(null);
    setActiveTab("dashboard");
  }

  const storageLabel =
    health?.storage_status?.active_mode === "ipfs"
      ? "IPFS HTTP API Connected"
      : "Local Content-Addressed Fallback (IPFS Not Connected)";

  return (
    <div>
      <div className="demo-banner">
        <div className="flex-row">
          <span className="demo-pill">SYNTHETIC DEMO ONLY</span>
          <span>
            Local Prototype Simulation — Not connected to real banks, real IDs, or deployed public blockchains.
          </span>
        </div>
        <div className="flex-row">
          <span>Storage: <strong>{storageLabel}</strong></span>
        </div>
      </div>

      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">FC</div>
          <div>
            <h1>FinChain Trust Platform</h1>
            <p>AI-Powered Blockchain Smart Lending Prototype</p>
          </div>
        </div>

        {user && (
          <div className="topbar-right">
            <div className="user-chip">
              <strong>{user.full_name}</strong>
              <span className="badge badge-info">{user.role}</span>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
              Log Out
            </button>
          </div>
        )}
      </header>

      <main className="container">
        {booting ? (
          <div className="card">Initializing FinChain prototype workspace...</div>
        ) : !user ? (
          <AuthView onAuthenticated={handleAuthenticated} />
        ) : (
          <div>
            <nav className="nav-tabs" aria-label="Dashboard sections">
              <button
                type="button"
                className={`tab-btn ${activeTab === "dashboard" ? "active" : ""}`}
                onClick={() => setActiveTab("dashboard")}
              >
                {user.role === "borrower"
                  ? "Borrower Dashboard"
                  : user.role === "lender"
                  ? "Lender Review Queue"
                  : "Admin Governance"}
              </button>

              {user.role === "admin" && (
                <button
                  type="button"
                  className={`tab-btn ${activeTab === "lender_view" ? "active" : ""}`}
                  onClick={() => setActiveTab("lender_view")}
                >
                  Loan Applications
                </button>
              )}

              <button
                type="button"
                className={`tab-btn ${activeTab === "ledger" ? "active" : ""}`}
                onClick={() => setActiveTab("ledger")}
              >
                Ledger &amp; Tamper Check
              </button>

              <button
                type="button"
                className={`tab-btn ${activeTab === "ml" ? "active" : ""}`}
                onClick={() => setActiveTab("ml")}
              >
                AI/ML Model &amp; Metrics
              </button>
            </nav>

            {activeTab === "dashboard" && user.role === "borrower" && (
              <BorrowerView
                user={user}
                identity={identity}
                onIdentityUpdated={(nextId) => setIdentity(nextId)}
              />
            )}

            {activeTab === "dashboard" && user.role === "lender" && <LenderView user={user} />}

            {activeTab === "dashboard" && user.role === "admin" && (
              <AdminView currentUserId={user.id} />
            )}

            {activeTab === "lender_view" && user.role === "admin" && <LenderView user={user} />}

            {activeTab === "ledger" && <LedgerView userRole={user.role} />}

            {activeTab === "ml" && <MlInsightsView />}
          </div>
        )}
      </main>
    </div>
  );
}
