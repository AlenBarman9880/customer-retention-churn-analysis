"""Interactive assumption recalculation for the Streamlit Phase 4 dashboard."""
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .targeting import expected_value


APP_COLUMNS = ["Customer ID", "Recency", "Last90DaySpend", "PredictedChurnProbability"]
POLICY_LABELS = {
    "A_Recency": "Policy A — Recency",
    "B_ChurnProbability": "Policy B — Churn Probability",
    "C_ExpectedNetValue": "Policy C — Expected Net Value",
}


def load_app_customers(path):
    """Load and validate only the minimal derived fields required by the app."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"App input file not found: {path}")
    frame = pd.read_csv(path)
    missing = set(APP_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"App input is missing required fields: {', '.join(sorted(missing))}")
    frame = frame[APP_COLUMNS].copy()
    for column in APP_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=APP_COLUMNS)
    frame = frame.loc[
        np.isfinite(frame[APP_COLUMNS].to_numpy(dtype=float)).all(axis=1)
        & (frame["Customer ID"] >= 0)
        & (frame["Customer ID"] % 1 == 0)
        & (frame["Recency"] >= 0)
        & (frame["Last90DaySpend"] >= 0)
        & frame["PredictedChurnProbability"].between(0, 1)
    ].copy()
    frame["Customer ID"] = frame["Customer ID"].astype("int64")
    if frame["Customer ID"].duplicated().any():
        # Phase 3 decisions repeat each customer for each policy; the inputs must agree.
        conflicts = frame.groupby("Customer ID")[APP_COLUMNS[1:]].nunique().gt(1).any(axis=1)
        if conflicts.any():
            raise ValueError("Duplicate Customer IDs have inconsistent app inputs")
        frame = frame.drop_duplicates("Customer ID", keep="first")
    if frame.empty:
        raise ValueError("No valid customer rows are available for the app")
    return frame.sort_values("Customer ID").reset_index(drop=True)


def parse_customer_id(value):
    """Return an integer ID or raise ValueError for blank/malformed input."""
    text = str(value).strip()
    if not text:
        raise ValueError("Enter a Customer ID")
    try:
        number = float(text)
    except (TypeError, ValueError) as exc:
        raise ValueError("Customer ID must be a whole number") from exc
    if not math.isfinite(number) or number < 0 or not number.is_integer():
        raise ValueError("Customer ID must be a non-negative whole number")
    return int(number)


def calculate_live_policies(customers, budget_gbp=2940.0, offer_cost_gbp=15.0,
                            gross_margin=0.30, save_rate=0.25):
    """Recalculate A/B/C policy decisions under current assumptions."""
    values = [budget_gbp, offer_cost_gbp, gross_margin, save_rate]
    if not np.isfinite(values).all():
        raise ValueError("Assumptions must be finite numbers")
    if budget_gbp < 0 or offer_cost_gbp < 0:
        raise ValueError("Budget and offer cost cannot be negative")
    if not 0 <= gross_margin <= 1 or not 0 <= save_rate <= 1:
        raise ValueError("Gross margin and save rate must be between 0 and 1")
    missing = set(APP_COLUMNS) - set(customers.columns)
    if missing:
        raise ValueError(f"Customer data is missing: {', '.join(sorted(missing))}")
    if customers["Customer ID"].duplicated().any():
        raise ValueError("Customer data must contain one row per Customer ID")

    frame = customers[APP_COLUMNS].copy().reset_index(drop=True)
    frame["ExpectedSpendGBP"] = pd.to_numeric(frame["Last90DaySpend"], errors="coerce").clip(lower=0)
    frame["PredictedChurnProbability"] = pd.to_numeric(frame["PredictedChurnProbability"], errors="coerce")
    if frame[["ExpectedSpendGBP", "PredictedChurnProbability"]].isna().any().any():
        raise ValueError("Customer spend and churn probability must be valid numbers")
    if not frame["PredictedChurnProbability"].between(0, 1).all():
        raise ValueError("Predicted churn probabilities must be between 0 and 1")
    frame["ExpectedRevenueIfSavedGBP"] = frame["PredictedChurnProbability"] * save_rate * frame["ExpectedSpendGBP"]
    frame["ExpectedNetValueGBP"] = expected_value(
        frame["PredictedChurnProbability"], frame["ExpectedSpendGBP"],
        save_rate=save_rate, margin=gross_margin, offer_cost=offer_cost_gbp)

    n = len(frame)
    if n == 0 or budget_gbp == 0:
        capacity = 0
    elif offer_cost_gbp == 0:
        capacity = n
    else:
        capacity = min(n, math.floor(budget_gbp / offer_cost_gbp))

    policy_rankings = {
        "A_Recency": (frame["Recency"], False),
        "B_ChurnProbability": (frame["PredictedChurnProbability"], False),
        "C_ExpectedNetValue": (frame["ExpectedNetValueGBP"], True),
    }
    decisions, summaries = [], []
    for policy, (score, positive_only) in policy_rankings.items():
        candidates = frame.assign(_score=score.to_numpy())
        if positive_only:
            candidates = candidates.loc[candidates["ExpectedNetValueGBP"] > 0]
        selected = candidates.sort_values(["_score", "Customer ID"], ascending=[False, True], kind="mergesort").head(capacity)
        targeted_ids = set(selected["Customer ID"])
        rows = frame.copy()
        rows["Policy"] = policy
        rows["Targeted"] = rows["Customer ID"].isin(targeted_ids)
        rows["ExpectedRevenueSavedGBP"] = np.where(rows["Targeted"], rows["ExpectedRevenueIfSavedGBP"], 0.0)
        rows["OfferCostGBP"] = np.where(rows["Targeted"], offer_cost_gbp, 0.0)
        rows["ExpectedNetProfitGBP"] = rows["ExpectedRevenueSavedGBP"] * gross_margin - rows["OfferCostGBP"]
        targeted_rows = rows.loc[rows["Targeted"]]
        cost = float(targeted_rows["OfferCostGBP"].sum())
        revenue_saved = float(targeted_rows["ExpectedRevenueSavedGBP"].sum())
        net_profit = float(targeted_rows["ExpectedNetProfitGBP"].sum())
        decisions.append(rows)
        summaries.append({
            "Policy": policy,
            "Targeted customers": int(len(targeted_rows)),
            "Campaign cost (GBP)": cost,
            "Expected revenue saved (GBP)": revenue_saved,
            "Expected net profit (GBP)": net_profit,
            "ROI": net_profit / cost if cost > 0 else None,
            "Budget (GBP)": float(budget_gbp),
            "Budget utilisation": cost / budget_gbp if budget_gbp > 0 else 0.0,
            "Capacity": int(capacity),
        })
    return pd.concat(decisions, ignore_index=True), pd.DataFrame(summaries)


def lookup_customer(decisions, customer_id, policy="C_ExpectedNetValue"):
    """Lookup one customer under the current recalculated policy decisions."""
    parsed_id = parse_customer_id(customer_id)
    matches = decisions.loc[(decisions["Customer ID"] == parsed_id) & (decisions["Policy"] == policy)]
    if matches.empty:
        return None
    return matches.iloc[0].to_dict()
