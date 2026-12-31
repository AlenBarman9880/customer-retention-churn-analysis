"""Frozen budget-constrained campaign ranking policies."""
import math
import numpy as np
import pandas as pd


OFFER_COST_GBP = 15.0
GROSS_MARGIN = 0.30
SAVE_RATE = 0.25
BUDGET_SHARE = 0.10


def expected_value(probability, expected_spend, save_rate=SAVE_RATE,
                   margin=GROSS_MARGIN, offer_cost=OFFER_COST_GBP):
    return probability * save_rate * margin * expected_spend - offer_cost


def build_targeting_decisions(evaluation_features, churn_probability):
    """Create decisions without accessing outcome labels."""
    if "Churned90d" in evaluation_features.columns:
        raise ValueError("Targeting input must not contain held-out outcomes")
    frame = evaluation_features.copy().reset_index(drop=True)
    probability = np.asarray(churn_probability, dtype=float)
    if len(probability) != len(frame) or ((probability < 0) | (probability > 1)).any():
        raise ValueError("Invalid churn probabilities")
    frame["PredictedChurnProbability"] = probability
    frame["ExpectedSpendGBP"] = frame["Last90DaySpend"].clip(lower=0)
    frame["ExpectedRevenueSavedGBP"] = probability * SAVE_RATE * frame["ExpectedSpendGBP"]
    frame["ExpectedValueGBP"] = expected_value(probability, frame["ExpectedSpendGBP"])

    capacity = math.floor(len(frame) * BUDGET_SHARE)
    budget = capacity * OFFER_COST_GBP
    specs = {
        "A_Recency": (frame["Recency"].to_numpy(dtype=float), False),
        "B_ChurnProbability": (probability, False),
        "C_ExpectedNetValue": (frame["ExpectedValueGBP"].to_numpy(dtype=float), True),
    }
    outputs, summaries = [], []
    for policy, (ranking, positive_only) in specs.items():
        candidates = frame.copy()
        candidates["PolicyScore"] = ranking
        if positive_only:
            candidates = candidates.loc[candidates["ExpectedValueGBP"] > 0]
        candidates = candidates.sort_values(["PolicyScore", "Customer ID"], ascending=[False, True], kind="mergesort")
        chosen_ids = set(candidates.head(capacity)["Customer ID"])
        decision = frame[["Customer ID", "Recency", "Last90DaySpend", "PredictedChurnProbability", "ExpectedSpendGBP", "ExpectedRevenueSavedGBP", "ExpectedValueGBP"]].copy()
        decision["Policy"] = policy
        decision["Targeted"] = decision["Customer ID"].isin(chosen_ids)
        decision["OfferCostGBP"] = np.where(decision["Targeted"], OFFER_COST_GBP, 0.0)
        decision["ExpectedRevenueSavedGBP"] = np.where(decision["Targeted"], decision["ExpectedRevenueSavedGBP"], 0.0)
        decision["ExpectedNetProfitGBP"] = decision["ExpectedRevenueSavedGBP"] * GROSS_MARGIN - decision["OfferCostGBP"]
        targeted = decision.loc[decision["Targeted"]]
        cost = float(targeted["OfferCostGBP"].sum())
        revenue = float(targeted["ExpectedRevenueSavedGBP"].sum())
        profit = float(targeted["ExpectedNetProfitGBP"].sum())
        outputs.append(decision)
        summaries.append({"policy": policy, "customers_targeted": int(len(targeted)),
                          "campaign_cost_gbp": cost, "expected_revenue_saved_gbp": revenue,
                          "expected_net_profit_gbp": profit,
                          "roi": profit / cost if cost else None,
                          "budget_gbp": budget, "budget_utilisation": cost / budget if budget else 0.0,
                          "eligible_customers": int(len(frame)), "budget_capacity_customers": capacity})
    decisions = pd.concat(outputs, ignore_index=True)
    example = frame.iloc[0]
    worked = {"customer_id": float(example["Customer ID"]),
              "probability_of_churn": float(example["PredictedChurnProbability"]),
              "last_90_day_spend_gbp": float(example["ExpectedSpendGBP"]),
              "expected_value_gbp": float(example["ExpectedValueGBP"]),
              "calculation": "P(churn) x 0.25 x 0.30 x last-90-day spend - 15 GBP"}
    assumptions = {"currency": "GBP (sterling)", "offer_cost_gbp": OFFER_COST_GBP,
                   "gross_margin": GROSS_MARGIN, "save_rate_assumption": SAVE_RATE,
                   "expected_spend_basis": "customer net spend during 90 calendar days ending at cutoff",
                   "budget_rule": "fixed quarterly campaign budget equals 10% of eligible evaluation customers times GBP 15 per offer; floor customer capacity",
                   "positive_expected_value_required": "Policy C only",
                   "outcome_labels_used_for_decisions": False,
                   "financial_values_are_estimates": True}
    return decisions, summaries, assumptions, worked
