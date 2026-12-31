# Customer Retention & Churn Analysis — UCI Online Retail II

This project was completed as part of an internship application assignment for AntBox. It analyses the public UCI Online Retail II dataset and does not represent AntBox's internal customers, transactions, operations, or business performance. AntBox provided the assignment; it is not the retailer represented by the dataset.

UCI describes the source as transactions from a UK-based, registered, non-store online retailer that mainly sells unique all-occasion giftware; many of its customers are wholesalers. The dataset covers **2009-12-01 through 2011-12-09**. The dataset documentation does not name the retailer. [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii%EF%BB%BF)

Phase 1 prepares the UCI transactions for customer-level analysis. It reads every workbook sheet, validates expected columns, excludes records that cannot support customer modelling, nets matched cancellations against earlier same-customer/same-item purchases, and writes reproducible transaction, customer, and quality-report outputs.

Phase 2 adds a chronological 90-day churn backtest with two fixed cutoff dates. It builds customer features from transactions no later than each cutoff and labels active customers from the following 90 calendar days. No model is trained in this phase.

Phase 3 fits on the 2010 cohort, evaluates on the held-out 2011 cohort, and estimates budget-constrained targeting results. Phase 4 is a Streamlit dashboard over saved Phase 3 outputs; it does not fit a model or load raw transactions.

## Live Dashboard

**[Open Customer Retention & Churn Analysis Dashboard](https://customer-retention-lab-311226.streamlit.app/)**

The interactive dashboard supports customer-level churn lookup,
retention policy comparison, and configurable campaign assumptions.

## Public app quick start

```bash
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

The included app lookup and aggregate reports are sufficient. A public-repository clone can install and run the app without downloading the workbook or running the analysis pipeline.

## Full local reproduction and tests

To recreate the Phase 1–3 outputs, independently obtain the public UCI Online Retail II workbook and place it in `data/raw/` (the expected file is `online_retail_II.xlsx`). Then run:

```bash
pip install -r requirements.txt
python run_pipeline.py
python prepare_app_data.py
python -m pytest -q
streamlit run app/streamlit_app.py
```

`run_pipeline.py` requires the downloaded workbook. `prepare_app_data.py` is a local development/reproduction utility: it requires the full processed Phase 3 targeting output and regenerates the small app lookup. It is not required for public deployment because `app/data/phase3_lookup.csv` is already included. Raw and processed files are ignored by Git. See `PROGRESS_LOG.md` for observed statistics and assumptions.

## Cleaning and aggregation policy

- Customer ID missing rows are excluded from customer modelling and reported separately.
- C-prefixed invoices and negative-quantity rows are cancellation records and are excluded as transaction rows. Negative quantities with a usable customer and item are matched FIFO to earlier purchases. A late cancellation reduces the original purchase's retained quantity and revenue; it is never matched to a future purchase. Unmatched cancellation units are reported.
- Invalid dates, quantities and prices are excluded as invalid sales. Zero/negative prices and non-positive purchase quantities are not modelled as purchases.
- Revenue before cleaning sums positive-quantity line revenue, including lines later excluded for missing customer IDs. Revenue after cleaning sums retained customer-identified purchase revenue after matched cancellations. The difference therefore includes missing-ID revenue, invalid rows and matched cancellations; unmatched cancellation rows do not reduce revenue.
- Countries remain available at transaction level. Customer country is the most frequently recorded country, with alphabetical tie-breaking.
- Wholesale buyers are flagged above the 99.5th percentile of customer total retained quantity, not removed. The threshold and count appear in the report.
- Dates are retained. RFM reference date is the latest retained purchase date; Recency is whole days from that date, Frequency is distinct invoice count, and MonetaryValue equals retained spend.

## Phase 2 backtest policy

- Cutoffs are 2010-06-30 and 2011-06-30. The feature history ends on each cutoff date. The outcome windows are 2010-07-01 through 2010-09-28 and 2011-07-01 through 2011-09-28, respectively.
- A customer is active at a cutoff after at least one retained positive-quantity purchase in the 90 calendar days ending on that cutoff. This keeps the cohort to customers with recent purchasing activity who are at risk of a future lapse, rather than labeling already inactive customers as new churn. Churn is label 1 when that active customer has no retained positive-quantity purchase in the next 90 calendar days.
- Features for each cutoff are independently built from raw rows timestamped on or before that cutoff. Cancellation records dated after the cutoff are unavailable to that feature build.
- The first cutoff is the training cohort; its labels are fully observed by 2010-09-28. The second cutoff is the evaluation cohort; its features are measured at 2011-06-30 and outcomes start 2011-07-01. Outcome windows do not overlap.
- The automated leakage check compares feature columns built from the full input with the same features built from an input truncated at the cutoff and checks that each last purchase date is on or before the cutoff. Labels are excluded from that equality check because they intentionally use future outcomes.

## Phase 3 modelling and targeting

- The fixed RFM baseline ranks higher recency, lower frequency, and lower last-90-day spend as higher risk (weights 0.50, 0.25, 0.25 after clipping/scaling with 2010 training 10th/90th percentiles). A one-variable logistic map from this score to probability is fitted on 2010 training labels only.
- Primary model: L2 logistic regression (`C=1`, `lbfgs`, no class weighting). Numeric features use median imputation and standard scaling; country uses most-frequent imputation and one-hot encoding. All transformations are fit on 2010 training rows only. No threshold tuning, post-hoc held-out calibration, or class rebalancing is used.
- The 2011 cohort is predicted using features only. Its labels are used for held-out metrics and reliability analysis after model predictions and targeting decisions are created. The targeting function rejects frames that contain the outcome column.
- Policy A ranks by recency; Policy B by logistic churn probability; Policy C by positive expected net value. Every policy uses the same capacity of floor(10% of the held-out cohort), with a fixed quarterly budget equal to capacity times GBP 15.
- Policy assumptions: GBP 15 offer cost, 30% gross margin, assumed 25% save rate, expected spend equal to customer net spend in the 90 days ending at cutoff. Expected revenue saved is `P(churn) * save_rate * expected_spend`; expected net profit is that amount times margin less offer cost. These are estimates, not observed treatment effects.
- UCI documents UnitPrice as product price per unit in sterling (£), so all campaign financial calculations use GBP. [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii%EF%BB%BF)

## Phase 4 Streamlit app

The dashboard loads `app/data/phase3_lookup.csv` plus aggregate Phase 3 metrics/business reports. Its lookup file contains only four derived fields for the 1,966 held-out customers: Customer ID, Recency, Last90DaySpend, and PredictedChurnProbability. It contains no outcome labels, transaction rows, customer names, country, or product data. Do not add `data/raw/` or `data/processed/` to a public repository.

Local app run (no raw workbook required when the included lookup file is present):

```bash
streamlit run app/streamlit_app.py
```

`prepare_app_data.py` is only for local regeneration of the minimized app input from `data/processed/phase3_targeting_decisions.csv`; it requires the full processed Phase 3 outputs and is not needed by a public deployment. The app itself reads only the included minimized lookup and aggregate reports, never the raw workbook. Slider changes recalculate the policies from saved customer features and probabilities. Default assumptions reproduce the audited Phase 3 results.

### Streamlit Community Cloud deployment

The public GitHub repository is [AlenBarman9880/customer-retention-churn-analysis](https://github.com/AlenBarman9880/customer-retention-churn-analysis), and it already contains the required app runtime files:

- `app/streamlit_app.py`
- `app/data/phase3_lookup.csv` (minimized, derived, label-free lookup input)
- `src/__init__.py`, `src/live_targeting.py`, and `src/targeting.py`
- `outputs/phase3_metrics.json` and `outputs/phase3_business_report.json` (aggregate model/calibration and policy context)
- `requirements.txt`, `README.md`, and `.gitignore`

The listed runtime files are sufficient for the app entry point and imports. Keep `data/raw/`, `data/processed/`, full Phase 3 decision/prediction files, `.env` files, and secrets out of the public deployment repository.

To deploy the existing repository:

1. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) and authorize access to the GitHub account/repository if prompted.
2. Choose **Create app** (or **Deploy an app**), select `AlenBarman9880/customer-retention-churn-analysis`, choose its `main` branch, and set the app file path to `app/streamlit_app.py`.
3. Deploy the app, wait for startup, then open the URL Streamlit provides and verify the policy comparison, assumption controls, and customer lookup.

Deployment is still pending; no public Streamlit URL has been verified. The detailed development log is maintained locally in `PROGRESS_LOG.md` and is not part of the public deployment repository.
