"""Single-screen AntBox Phase 4 policy dashboard."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_TEXT = str(ROOT)
if ROOT_TEXT not in sys.path:
    sys.path.insert(0, ROOT_TEXT)

import pandas as pd
import streamlit as st

from src.live_targeting import calculate_live_policies, load_app_customers, lookup_customer


DEFAULT_LOOKUP = ROOT / "app" / "data" / "phase3_lookup.csv"
METRICS_PATH = ROOT / "outputs" / "phase3_metrics.json"
BUSINESS_PATH = ROOT / "outputs" / "phase3_business_report.json"


@st.cache_data(show_spinner="Loading precomputed 2011 evaluation inputs…")
def _load_customers(path_text):
    return load_app_customers(path_text)


@st.cache_data(show_spinner=False)
def _load_json(path_text):
    with open(path_text, encoding="utf-8") as handle:
        return json.load(handle)


def _money(value):
    return "—" if value is None else f"GBP {value:,.2f}"


def main():
    st.set_page_config(
    page_title="Customer Retention & Churn Analysis",
    page_icon="📊",
    layout="wide"
    )
    st.markdown("""
    <style>
    .block-container {max-width: 1180px; padding-top: 1.5rem; padding-bottom: 2rem;}
    /* These are the five lookup cards. Explicit foreground colors avoid
       inheriting light-theme text over a light card in Streamlit dark mode. */
    div[data-testid="stMetric"] {
        background: #17232d !important;
        color: #f8fafc !important;
        border: 1px solid #3b4d5b;
        padding: .85rem;
        border-radius: .65rem;
        min-height: 6.5rem;
    }
    div[data-testid="stMetric"] [data-testid="stMetricLabel"],
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] * {
        color: #cbd5e1 !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"],
    div[data-testid="stMetric"] [data-testid="stMetricValue"] * {
        color: #ffffff !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricDelta"],
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] * {
        color: #cbd5e1 !important;
    }
    @media (max-width: 700px) {
        div[data-testid="stMetric"] { min-height: 5.5rem; padding: .7rem; }
        div[data-testid="stMetric"] [data-testid="stMetricValue"] { overflow-wrap: anywhere; }
    }
    .eyebrow {color:#16817a;font-size:.78rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;}
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<div class="eyebrow">AntBox · Retention planning</div>', unsafe_allow_html=True)
    st.title("Campaign policy comparison")
    st.caption("Historical 2011 held-out cohort · Interactive financial estimates · No model is refit in this app")

    lookup_path = Path(os.environ.get("ANTBOX_APP_DATA", str(DEFAULT_LOOKUP)))
    try:
        customers = _load_customers(str(lookup_path))
        metrics = _load_json(str(METRICS_PATH))
        audited = _load_json(str(BUSINESS_PATH))
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as exc:
        st.error(f"The precomputed application inputs could not be loaded: {exc}")
        st.info("Locally, run `python prepare_app_data.py` after the Phase 3 outputs are present. The public app bundle must include `app/data/phase3_lookup.csv`, `outputs/phase3_metrics.json`, and `outputs/phase3_business_report.json`.")
        return

    st.subheader("Assumptions")
    control_cols = st.columns(4)
    with control_cols[0]:
        budget = st.number_input("Campaign budget (GBP)", min_value=0.0, max_value=100000.0,
                                 value=2940.0, step=15.0, help="Maximum total campaign spend for this quarter.")
    with control_cols[1]:
        offer_cost = st.number_input("Offer cost per customer (GBP)", min_value=0.0,
                                     max_value=1000.0, value=15.0, step=1.0)
    with control_cols[2]:
        margin_pct = st.slider("Gross margin", min_value=0, max_value=100, value=30, format="%d%%")
    with control_cols[3]:
        save_pct = st.slider("Save rate assumption", min_value=0, max_value=100, value=25, format="%d%%")

    decisions, comparison = calculate_live_policies(
        customers, budget_gbp=budget, offer_cost_gbp=offer_cost,
        gross_margin=margin_pct / 100, save_rate=save_pct / 100)
    st.subheader("Policy comparison")
    st.caption("All campaign amounts below are estimates under the selected assumptions, not observed campaign outcomes.")
    display = comparison.copy()
    display["Policy"] = display["Policy"].map({
        "A_Recency": "A — Recency", "B_ChurnProbability": "B — Churn Probability",
        "C_ExpectedNetValue": "C — Expected Net Value"})
    display["ROI"] = display["ROI"].map(lambda x: "—" if x is None else f"{x:.1%}")
    display["Budget utilisation"] = display["Budget utilisation"].map(lambda x: f"{x:.1%}")
    for column in ("Campaign cost (GBP)", "Expected revenue saved (GBP)", "Expected net profit (GBP)", "Budget (GBP)"):
        display[column] = display[column].map(_money)
    display = display[["Policy", "Targeted customers", "Campaign cost (GBP)",
                       "Expected revenue saved (GBP)", "Expected net profit (GBP)", "ROI", "Budget utilisation"]]
    st.dataframe(display, hide_index=True, use_container_width=True)
    st.caption(f"Eligible customers: {len(customers):,} · Offer capacity under current controls: {int(comparison['Capacity'].iloc[0]):,} · Policy C includes only positive expected-net-value customers.")

    st.subheader("Customer lookup")
    lookup_input = st.text_input("Customer ID", placeholder="Enter an integer Customer ID", help="Lookup uses the saved 2011 held-out predictions and cutoff features only.")
    if lookup_input:
        try:
            customer = lookup_customer(decisions, lookup_input)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            if customer is None:
                st.info("That Customer ID is not in the held-out 2011 evaluation cohort.")
            else:
                lookup_cols = st.columns(5)
                lookup_cols[0].metric("Customer ID", f"{customer['Customer ID']:.0f}")
                lookup_cols[1].metric("Predicted churn probability", f"{customer['PredictedChurnProbability']:.1%}")
                lookup_cols[2].metric("Last 90-day spend", _money(customer["Last90DaySpend"]))
                lookup_cols[3].metric("Expected net value", _money(customer["ExpectedNetValueGBP"]))
                lookup_cols[4].metric("Policy C decision", "TARGET" if customer["Targeted"] else "SKIP")

    st.subheader("How to read this dashboard")
    explanation_cols = st.columns(2)
    with explanation_cols[0]:
        st.markdown("""
        - **Policy A** ranks by days since last purchase.
        - **Policy B** ranks by saved logistic churn probability.
        - **Policy C** ranks positive expected net value and skips non-positive values.
        - Expected net value = `P(churn) × save rate × gross margin × last-90-day spend − offer cost`.
        """)
    with explanation_cols[1]:
        calibration = metrics["calibration"]["logistic_regression"]
        prevalence = metrics["evaluation_cohort"]["prevalence"]
        st.warning(
            f"These are historical backtest estimates, not observed campaign outcomes. Save rate ({save_pct}%) and margin ({margin_pct}%) are assumptions. "
            f"The logistic model underpredicts held-out churn (mean probability {calibration['mean_predicted_probability']:.1%} vs prevalence {prevalence:.1%}) and has calibration limitations. "
            "A controlled offer experiment is required before treating estimated profit as realised profit."
        )
        with st.expander("Calibration detail"):
            st.write(f"Logistic Brier score: {metrics['models']['logistic_regression']['brier_score']:.4f}; RFM baseline Brier score: {metrics['models']['rfm_baseline']['brier_score']:.4f}. Lower is better.")
            st.write(f"The audited default Policy C estimate was {_money(next(row['expected_net_profit_gbp'] for row in audited['policy_comparison'] if row['policy'] == 'C_ExpectedNetValue'))} expected net profit. Current slider values recalculate all policy estimates.")


if __name__ == "__main__":
    main()
