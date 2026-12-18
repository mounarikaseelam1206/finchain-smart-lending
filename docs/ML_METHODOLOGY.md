# AI/ML Credit-Risk Methodology, Evaluation & Limitations

## 1. Synthetic Dataset (`ai-model/train_model.py`)
- **Sample Count:** 900 synthetic records generated reproducibly with `numpy.random.default_rng(42)` and saved to `ai-model/data/synthetic_credit_data.csv`.
- **Target Classes:** `Low`, `Medium`, and `High` risk derived from a latent financial stress model plus Gaussian noise (`sigma = 0.35`).
- **Excluded Protected / Sensitive Attributes:** Gender, race, religion, caste, marital status, and real national ID numbers (Aadhaar/PAN) are strictly excluded.

## 2. Features & Financial Engineering
Raw inputs:
- `monthly_income`, `monthly_expenses`, `requested_amount`, `tenure_months`
- `employment_type` (`salaried`, `self_employed`, `micro_enterprise`, `student_part_time`)
- `employment_years`, `existing_debt`, `past_loans_count`, `on_time_repayments_pct`

Engineered ratios computed identically at training and inference time:
- `expense_to_income_ratio = monthly_expenses / max(monthly_income, 1)`
- `debt_to_income_ratio = existing_debt / (monthly_income * 12)`
- `emi_to_disposable_ratio = (requested_amount / tenure_months) / max(monthly_income - monthly_expenses, 50)`
- `loan_to_annual_income_ratio = requested_amount / (monthly_income * 12)`

## 3. Model & Explainability (`ai-model/predictor.py`)
- **Pipeline:** `ColumnTransformer` (`StandardScaler` for numeric features + `OneHotEncoder(handle_unknown="ignore")` for `employment_type`) followed by multinomial `LogisticRegression(max_iter=1500, C=1.5, random_state=42)`.
- **Outputs:**
  - `risk_category`: `Low`, `Medium`, or `High`
  - `risk_score`: Calibrated probability-weighted score on `0–100` (`18 * P(Low) + 52 * P(Medium) + 88 * P(High)`)
  - `approval_probability`: `P(Low) + 0.5 * P(Medium)`
  - `explanations`: Exact per-feature log-odds contribution `(x_scaled * (coef_High - coef_Low))`, ranked by magnitude and formatted into human-readable sentences.

## 4. Reproducible Evaluation Metrics
Running `.\.venv\Scripts\python.exe ai-model\train_model.py` trains on an 80/20 stratified split (720 train / 180 test) and writes `accuracy`, `macro_f1`, `roc_auc_ovr`, `confusion_matrix`, and 3 `sample_cases` to `ai-model/artifacts/metrics.json`. These live metrics are served by `GET /api/ml/info` and rendered in the **AI/ML Model & Metrics** dashboard tab.

## 5. Limitations
- Trained strictly on synthetic data, not historical bank defaults.
- Linear decision boundaries cannot capture complex macroeconomic shocks or non-linear interactions.
- **Not suitable for real-world credit underwriting or automated lending decisions.**
