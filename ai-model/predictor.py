"""Inference and explainability service for the synthetic credit-risk ML model."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd

AI_DIR = Path(__file__).resolve().parent
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from train_model import (  # noqa: E402
    CATEGORICAL_FEATURES,
    METRICS_PATH,
    MODEL_DISCLAIMER,
    MODEL_PATH,
    NUMERIC_FEATURES,
    engineer_features,
    train_and_save,
)

FEATURE_DISPLAY_NAMES = {
    "monthly_income": "Monthly Income",
    "monthly_expenses": "Monthly Expenses",
    "requested_amount": "Requested Loan Amount",
    "tenure_months": "Loan Tenure (Months)",
    "employment_years": "Employment Stability (Years)",
    "existing_debt": "Existing Debt",
    "past_loans_count": "Past Loans Count",
    "on_time_repayments_pct": "On-Time Repayment Rate",
    "expense_to_income_ratio": "Expense-to-Income Ratio",
    "debt_to_income_ratio": "Debt-to-Annual-Income Ratio",
    "emi_to_disposable_ratio": "Estimated EMI-to-Disposable-Income Ratio",
    "loan_to_annual_income_ratio": "Loan-to-Annual-Income Ratio",
    "employment_type": "Employment Category",
}


class CreditRiskPredictor:
    def __init__(self, model_path: Path = MODEL_PATH, metrics_path: Path = METRICS_PATH):
        self.model_path = model_path
        self.metrics_path = metrics_path
        self._bundle = None

    def ensure_loaded(self) -> Dict[str, Any]:
        if self._bundle is None:
            if not self.model_path.exists():
                train_and_save()
            self._bundle = joblib.load(self.model_path)
        return self._bundle

    def get_metrics(self) -> Dict[str, Any]:
        self.ensure_loaded()
        if not self.metrics_path.exists():
            return train_and_save()
        return json.loads(self.metrics_path.read_text(encoding="utf-8"))

    def predict(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        bundle = self.ensure_loaded()
        pipeline = bundle["pipeline"]
        classes = list(bundle["classes"])

        raw_input = {
            "monthly_income": float(payload["monthly_income"]),
            "monthly_expenses": float(payload["monthly_expenses"]),
            "requested_amount": float(payload["requested_amount"]),
            "tenure_months": int(payload["tenure_months"]),
            "employment_type": str(payload["employment_type"]),
            "employment_years": float(payload["employment_years"]),
            "existing_debt": float(payload["existing_debt"]),
            "past_loans_count": int(payload["past_loans_count"]),
            "on_time_repayments_pct": float(payload["on_time_repayments_pct"]),
        }

        feat_df = engineer_features(pd.DataFrame([raw_input]))
        X_df = feat_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]

        probs = pipeline.predict_proba(X_df)[0]
        prob_map = {cls: round(float(p), 4) for cls, p in zip(classes, probs)}
        predicted_category = str(pipeline.predict(X_df)[0])

        # Calibrated composite risk score (0 = lowest risk, 100 = highest risk)
        risk_score = round(
            (prob_map.get("Low", 0.0) * 18.0)
            + (prob_map.get("Medium", 0.0) * 52.0)
            + (prob_map.get("High", 0.0) * 88.0),
            2,
        )
        approval_probability = round(
            min(1.0, prob_map.get("Low", 0.0) + 0.5 * prob_map.get("Medium", 0.0)),
            4,
        )

        # Compute exact per-feature log-odds shift toward High Risk vs Low Risk
        preprocessor = pipeline.named_steps["preprocessor"]
        classifier = pipeline.named_steps["classifier"]
        transformed = preprocessor.transform(X_df)
        if hasattr(transformed, "toarray"):
            x_vec = transformed.toarray()[0]
        else:
            x_vec = np.asarray(transformed)[0]

        feature_names = list(preprocessor.get_feature_names_out())
        high_idx = classes.index("High")
        low_idx = classes.index("Low")
        coef_diff = classifier.coef_[high_idx] - classifier.coef_[low_idx]
        contributions = x_vec * coef_diff

        grouped: Dict[str, float] = {}
        for fname, contrib in zip(feature_names, contributions):
            if fname.startswith("num__"):
                base_name = fname.replace("num__", "", 1)
                grouped[base_name] = grouped.get(base_name, 0.0) + float(contrib)
            elif fname.startswith("cat__employment_type_"):
                grouped["employment_type"] = grouped.get("employment_type", 0.0) + float(contrib)

        ranked = sorted(grouped.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
        row_vals = feat_df.iloc[0].to_dict()

        explanations: List[Dict[str, Any]] = []
        for feat_key, contrib in ranked:
            label = FEATURE_DISPLAY_NAMES.get(feat_key, feat_key)
            val = row_vals.get(feat_key)
            if isinstance(val, float):
                val_str = f"{val:.2f}" if "ratio" in feat_key else f"{val:,.1f}"
            else:
                val_str = str(val)

            if contrib > 0.05:
                impact = "increases_risk"
                summary = f"{label} ({val_str}) increases predicted credit risk."
            elif contrib < -0.05:
                impact = "reduces_risk"
                summary = f"{label} ({val_str}) lowers predicted credit risk."
            else:
                impact = "neutral"
                summary = f"{label} ({val_str}) has a minimal impact on risk."

            explanations.append(
                {
                    "feature": feat_key,
                    "label": label,
                    "value": round(val, 4) if isinstance(val, float) else val,
                    "contribution": round(contrib, 4),
                    "impact": impact,
                    "summary": summary,
                }
            )

        engineered_snapshot = {
            "expense_to_income_ratio": round(float(row_vals["expense_to_income_ratio"]), 4),
            "debt_to_income_ratio": round(float(row_vals["debt_to_income_ratio"]), 4),
            "emi_to_disposable_ratio": round(float(row_vals["emi_to_disposable_ratio"]), 4),
            "loan_to_annual_income_ratio": round(float(row_vals["loan_to_annual_income_ratio"]), 4),
        }

        return {
            "risk_category": predicted_category,
            "risk_score": risk_score,
            "approval_probability": approval_probability,
            "class_probabilities": prob_map,
            "model_version": bundle["model_version"],
            "explanations": explanations,
            "engineered_features": engineered_snapshot,
            "disclaimer": bundle.get("disclaimer", MODEL_DISCLAIMER),
        }
