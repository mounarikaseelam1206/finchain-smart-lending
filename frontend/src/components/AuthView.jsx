import React, { useState } from "react";
import { api } from "../api";

const DEMO_ACCOUNTS = [
  {
    label: "Demo Borrower",
    email: "borrower@demo.finchain",
    password: "BorrowerDemo!2026",
    role: "borrower",
  },
  {
    label: "Demo Lender",
    email: "lender@demo.finchain",
    password: "LenderDemo!2026",
    role: "lender",
  },
  {
    label: "Demo Admin",
    email: "admin@demo.finchain",
    password: "AdminDemo!2026",
    role: "admin",
  },
];

export default function AuthView({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("borrower@demo.finchain");
  const [password, setPassword] = useState("BorrowerDemo!2026");
  const [role, setRole] = useState("borrower");
  const [organization, setOrganization] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result =
        mode === "login"
          ? await api.login({ email, password })
          : await api.register({
              full_name: fullName,
              email,
              password,
              role,
              organization,
            });
      onAuthenticated(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function applyDemo(acc) {
    setMode("login");
    setEmail(acc.email);
    setPassword(acc.password);
    setError("");
  }

  return (
    <div className="auth-shell">
      <div className="auth-hero">
        <span className="demo-pill">FinChain Forge 2K26 Prototype</span>
        <h2 style={{ marginTop: "0.75rem" }}>
          AI-Powered Blockchain Smart Lending &amp; Financial Trust
        </h2>
        <p style={{ color: "#e2e8f0", fontSize: "0.92rem" }}>
          An integrated, transparent digital lending prototype combining five core technologies
          with synthetic demonstration data only.
        </p>
        <ul>
          <li>Synthetic Demo Digital Identity (DID) &amp; Signed Verifiable Proof</li>
          <li>Explainable Credit-Risk ML Model (Trained on Synthetic Data)</li>
          <li>Append-Only SHA-256 Hash-Linked Local Ledger &amp; Tamper Detection</li>
          <li>Executable Smart-Contract Loan Lifecycle Simulation</li>
          <li>Configurable IPFS Storage with Content-Addressed Local Fallback</li>
        </ul>

        <div className="demo-cred-box">
          <strong>Quick-Fill Synthetic Demo Accounts:</strong>
          <div className="flex-row" style={{ marginTop: "0.55rem" }}>
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => applyDemo(acc)}
              >
                {acc.label}
              </button>
            ))}
          </div>
          <div style={{ marginTop: "0.6rem", opacity: 0.92 }}>
            <div>Borrower: <code>borrower@demo.finchain</code> / <code>BorrowerDemo!2026</code></div>
            <div>Lender: <code>lender@demo.finchain</code> / <code>LenderDemo!2026</code></div>
            <div>Admin: <code>admin@demo.finchain</code> / <code>AdminDemo!2026</code></div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">
              {mode === "login" ? "Sign In to Demo Platform" : "Register Synthetic Demo Account"}
            </h2>
            <p className="card-subtitle">
              Do not enter real banking credentials, Aadhaar, PAN, or personal passwords.
            </p>
          </div>
        </div>

        <div className="nav-tabs" style={{ marginBottom: "1rem" }}>
          <button
            type="button"
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            Login
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => {
              setMode("register");
              setEmail("");
              setPassword("");
              setError("");
            }}
          >
            Register
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          {mode === "register" && (
            <>
              <div className="form-field" style={{ marginBottom: "0.85rem" }}>
                <label htmlFor="reg-name">Synthetic Display Name</label>
                <input
                  id="reg-name"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g., Maya Patel (Demo)"
                />
              </div>

              <div className="form-grid" style={{ marginBottom: "0.85rem" }}>
                <div className="form-field">
                  <label htmlFor="reg-role">Platform Role</label>
                  <select id="reg-role" value={role} onChange={(e) => setRole(e.target.value)}>
                    <option value="borrower">Borrower</option>
                    <option value="lender">Lender / Financial Institution</option>
                    <option value="admin">Platform Administrator</option>
                  </select>
                </div>
                <div className="form-field">
                  <label htmlFor="reg-org">Organization / Persona (Optional)</label>
                  <input
                    id="reg-org"
                    type="text"
                    value={organization}
                    onChange={(e) => setOrganization(e.target.value)}
                    placeholder="e.g., Campus Micro-Lab"
                  />
                </div>
              </div>
            </>
          )}

          <div className="form-field" style={{ marginBottom: "0.85rem" }}>
            <label htmlFor="auth-email">Demo Email</label>
            <input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@demo.finchain"
            />
          </div>

          <div className="form-field" style={{ marginBottom: "1.1rem" }}>
            <label htmlFor="auth-password">Demo Password (min 6 chars)</label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter demo password"
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading
              ? "Processing..."
              : mode === "login"
              ? "Sign In"
              : "Create Demo Account"}
          </button>
        </form>
      </div>
    </div>
  );
}
