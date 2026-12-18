import React, { useEffect, useState } from "react";
import { api } from "../api";
import { riskBadgeClass } from "./ApplicationDetailPanel";

export default function MlInsightsView() {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .mlInfo()
      .then(setInfo)
      .catch((err) => setError(err.message));
  }, []);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!info) return <div className="card">Loading AI/ML model report...</div>;

  return (
    <div>
      <div className="alert alert-warning">{info.disclaimer}</div>

      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-label">Test Accuracy</div>
          <div className="kpi-value">{(info.accuracy * 100).toFixed(1)}%</div>
          <div className="kpi-note">{info.test_samples} held-out test records</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Macro F1 Score</div>
          <div className="kpi-value">{info.macro_f1}</div>
          <div className="kpi-note">Balanced across Low / Medium / High</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">ROC-AUC (OvR)</div>
          <div className="kpi-value">{info.roc_auc_ovr}</div>
          <div className="kpi-note">Calibrated class probabilities</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Synthetic Dataset Size</div>
          <div className="kpi-value">{info.total_samples}</div>
          <div className="kpi-note">Reproducible seed=42</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card" style={{ marginBottom: 0 }}>
          <h3 className="card-title">Model Architecture &amp; Fairness Guardrails</h3>
          <p className="card-subtitle">{info.algorithm}</p>
          <p style={{ fontSize: "0.86rem" }}>
            <strong>Model Version:</strong> <span className="mono">{info.model_version}</span>
          </p>
          <strong style={{ fontSize: "0.86rem" }}>Included Financial Features</strong>
          <div className="flex-row" style={{ marginTop: "0.4rem", marginBottom: "0.8rem" }}>
            {(info.features || []).map((f) => (
              <span key={f} className="badge badge-info mono">
                {f}
              </span>
            ))}
          </div>
          <strong style={{ fontSize: "0.86rem" }}>Explicitly Excluded Sensitive Attributes</strong>
          <div className="flex-row" style={{ marginTop: "0.4rem" }}>
            {(info.excluded_attributes || []).map((f) => (
              <span key={f} className="badge badge-high mono">
                {f}
              </span>
            ))}
          </div>
        </div>

        <div className="card" style={{ marginBottom: 0 }}>
          <h3 className="card-title">Test Confusion Matrix</h3>
          <p className="card-subtitle">Rows = Actual Synthetic Risk | Columns = Predicted Risk</p>
          <div className="table-wrap" style={{ marginTop: "0.75rem" }}>
            <table>
              <thead>
                <tr>
                  <th>Actual \ Predicted</th>
                  {(info.confusion_matrix_labels || []).map((lbl) => (
                    <th key={lbl}>{lbl}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(info.confusion_matrix || []).map((row, idx) => (
                  <tr key={idx}>
                    <td>
                      <strong>{info.confusion_matrix_labels[idx]}</strong>
                    </td>
                    {row.map((val, cIdx) => (
                      <td key={cIdx}>
                        <strong>{val}</strong>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <strong style={{ fontSize: "0.86rem", display: "block", marginTop: "0.8rem" }}>
            Known Model Limitations
          </strong>
          <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.2rem", fontSize: "0.84rem" }}>
            {(info.limitations || []).map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        </div>
      </div>

      <div className="spacer" />

      <div className="card">
        <h3 className="card-title">Sample Synthetic Prediction Cases</h3>
        <p className="card-subtitle">Generated directly by the trained scikit-learn pipeline.</p>
        <div className="table-wrap" style={{ marginTop: "0.75rem" }}>
          <table>
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Synthetic Financial Snapshot</th>
                <th>Predicted Risk</th>
                <th>Class Probabilities</th>
              </tr>
            </thead>
            <tbody>
              {(info.sample_cases || []).map((sc, i) => (
                <tr key={i}>
                  <td>
                    <strong>{sc.label}</strong>
                  </td>
                  <td className="mono">
                    Income: {sc.input.monthly_income}, Exp: {sc.input.monthly_expenses}, Req:{" "}
                    {sc.input.requested_amount}/{sc.input.tenure_months}m, OnTime:{" "}
                    {sc.input.on_time_repayments_pct}%
                  </td>
                  <td>
                    <span className={riskBadgeClass(sc.output?.risk_category)}>
                      {sc.output?.risk_category} ({sc.output?.risk_score}/100)
                    </span>
                  </td>
                  <td className="mono">{JSON.stringify(sc.output?.class_probabilities)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
