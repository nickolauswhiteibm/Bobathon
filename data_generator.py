# data_generator.py
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


SEED = 42


@dataclass
class GenerateConfig:
    n_cases: int = 4500
    start_date: str = "2025-01-01"
    end_date: str = "2026-05-15"
    n_customers: int = 14
    n_analysts: int = 18
    n_warehouses: int = 6
    n_carriers: int = 8


def _rng(seed: int = SEED) -> np.random.Generator:
    return np.random.default_rng(seed)


def _date_range_days(start: pd.Timestamp, end: pd.Timestamp) -> int:
    return int((end - start).days)


def _sample_dates(rng: np.random.Generator, start: pd.Timestamp, end: pd.Timestamp, n: int) -> pd.Series:
    span = _date_range_days(start, end)
    offsets = rng.integers(0, max(span, 1) + 1, size=n)
    return pd.to_datetime(start) + pd.to_timedelta(offsets, unit="D")


def _business_days_add(d: pd.Timestamp, days: int) -> pd.Timestamp:
    # Simple business-day add (Mon-Fri). Deterministic and good enough for synthetic.
    step = 1 if days >= 0 else -1
    remaining = abs(days)
    cur = d
    while remaining > 0:
        cur = cur + pd.Timedelta(days=step)
        if cur.weekday() < 5:
            remaining -= 1
    return cur


def _triangular_int(rng: np.random.Generator, left: int, mode: int, right: int, size: int) -> np.ndarray:
    vals = rng.triangular(left, mode, right, size=size)
    return np.clip(np.rint(vals), left, right).astype(int)


def _choose_weighted(rng: np.random.Generator, items: List[str], weights: List[float], n: int) -> np.ndarray:
    w = np.array(weights, dtype=float)
    w = w / w.sum()
    return rng.choice(np.array(items, dtype=object), size=n, p=w)


def _month_end_flag(d: pd.Series) -> pd.Series:
    # month-end window: last 5 calendar days
    return (d.dt.days_in_month - d.dt.day) <= 4


def _create_dimensions(cfg: GenerateConfig, rng: np.random.Generator) -> Dict[str, pd.DataFrame]:
    customers = []
    tiers = ["Strategic", "Core", "Long-tail"]
    tier_w = [0.25, 0.45, 0.30]
    for i in range(cfg.n_customers):
        tier = rng.choice(tiers, p=np.array(tier_w) / sum(tier_w))
        customers.append(
            {
                "customer_id": f"CUST-{i+1:03d}",
                "customer_name": f"Retailer {chr(65 + (i % 26))}{i+1}",
                "tier": tier,
                "channel": rng.choice(["Grocery", "Mass", "Club", "Drug", "E-Comm"], p=[0.32, 0.24, 0.14, 0.12, 0.18]),
                "region": rng.choice(["Northeast", "Southeast", "Midwest", "Southwest", "West"], p=[0.19, 0.20, 0.22, 0.16, 0.23]),
            }
        )
    customers_df = pd.DataFrame(customers)

    analysts = []
    for i in range(cfg.n_analysts):
        analysts.append(
            {
                "analyst_id": f"ANL-{i+1:03d}",
                "analyst_name": f"Analyst {i+1}",
                "team": rng.choice(["AR Deductions", "Trade Ops", "Customer Finance"], p=[0.62, 0.23, 0.15]),
                "location": rng.choice(["HQ", "Shared Services", "Remote"], p=[0.45, 0.40, 0.15]),
            }
        )
    analysts_df = pd.DataFrame(analysts)

    warehouses_df = pd.DataFrame(
        [{"warehouse_id": f"WH-{i+1:02d}", "warehouse_name": f"DC {i+1}", "region": rng.choice(customers_df["region"])} for i in range(cfg.n_warehouses)]
    )
    carriers_df = pd.DataFrame([{"carrier_id": f"CAR-{i+1:02d}", "carrier_name": f"Carrier {i+1}"} for i in range(cfg.n_carriers)])

    return {
        "dim_customers": customers_df,
        "dim_analysts": analysts_df,
        "dim_warehouses": warehouses_df,
        "dim_carriers": carriers_df,
    }


def _reason_taxonomy() -> Tuple[pd.DataFrame, Dict[str, List[str]]]:
    taxonomy = {
        "Pricing": [
            "Contract/price list mismatch",
            "Deal/allowance not set up",
            "Terms/discount misapplied",
            "Wrong item/UPC/pack",
            "Duplicate invoice/billing error",
        ],
        "Shortage": [
            "Short shipment (warehouse)",
            "In-transit loss/damage (carrier)",
            "Customer receiving discrepancy",
            "Return/RTV offset",
            "Compliance-related refusal",
        ],
        "Promo Compliance": [
            "Billback/scanback not supported",
            "Promo window mismatch",
            "Ad/display compliance",
            "Accrual true-up dispute",
            "Duplicate/stacked promo claim",
        ],
        "Chargebacks/Admin": [
            "EDI/ASN/labeling compliance",
            "OTIF / late delivery penalty",
            "PO noncompliance",
            "Packaging/pallet noncompliance",
        ],
        "Cash App/Other": [
            "Unidentified short pay",
            "Payment misapplied",
            "Unauthorized deduction",
        ],
    }
    rows = []
    for reason, subs in taxonomy.items():
        for s in subs:
            rows.append({"reason_category": reason, "sub_reason": s})
    return pd.DataFrame(rows), taxonomy


def _doc_requirements() -> pd.DataFrame:
    req = []
    for doc in [
        ("Pricing", "Invoice detail"),
        ("Pricing", "PO/Contract ref"),
        ("Pricing", "Price/Deal setup proof"),
        ("Pricing", "Customer claim calc"),
        ("Shortage", "POD"),
        ("Shortage", "BOL/Packing list/ASN"),
        ("Shortage", "Carrier tracking"),
        ("Shortage", "Customer receiving report"),
        ("Promo Compliance", "Promo agreement/ID"),
        ("Promo Compliance", "Retailer portal support/scan"),
        ("Promo Compliance", "Invoice-to-promo match"),
        ("Promo Compliance", "Accrual calculation"),
        ("Chargebacks/Admin", "Program guide rule"),
        ("Chargebacks/Admin", "EDI/ASN logs"),
        ("Chargebacks/Admin", "Appointment/delivery proof"),
    ]:
        req.append({"reason_category": doc[0], "required_doc": doc[1]})
    return pd.DataFrame(req)


def _customer_behavior_profiles(dim_customers: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    # Customer-specific patterns: claim rate, invalid rate, documentation quality, and typical reasons mix.
    # These feed both as-is and to-be impacts.
    prof = dim_customers[["customer_id", "tier", "channel", "region"]].copy()

    tier_mult = prof["tier"].map({"Strategic": 1.25, "Core": 1.0, "Long-tail": 0.85}).astype(float).values
    channel_mult = prof["channel"].map({"Grocery": 1.05, "Mass": 1.10, "Club": 0.95, "Drug": 0.90, "E-Comm": 1.15}).astype(float).values

    base_claim_propensity = rng.normal(1.0, 0.15, size=len(prof)) * tier_mult * channel_mult
    base_claim_propensity = np.clip(base_claim_propensity, 0.6, 1.6)

    invalid_rate = rng.beta(2.2, 6.0, size=len(prof))  # generally < 30%
    invalid_rate = np.clip(invalid_rate + (prof["channel"].eq("Mass").values * 0.03), 0.04, 0.35)

    doc_quality = rng.beta(6.0, 2.5, size=len(prof))  # generally higher is better
    # E-Comm tends to have messier documentation in many orgs (synthetic assumption)
    doc_quality = np.clip(doc_quality - (prof["channel"].eq("E-Comm").values * 0.08), 0.2, 0.98)

    prof["claim_propensity"] = base_claim_propensity
    prof["invalid_claim_rate"] = invalid_rate
    prof["documentation_quality"] = doc_quality

    # Customer-specific reason mix tilt
    prof["pricing_share"] = np.clip(rng.normal(0.42, 0.08, size=len(prof)), 0.20, 0.65)
    prof["shortage_share"] = np.clip(rng.normal(0.30, 0.07, size=len(prof)), 0.12, 0.52)
    prof["promo_share"] = np.clip(1.0 - (prof["pricing_share"] + prof["shortage_share"]), 0.10, 0.55)
    # Renormalize
    s = prof[["pricing_share", "shortage_share", "promo_share"]].sum(axis=1)
    prof[["pricing_share", "shortage_share", "promo_share"]] = prof[["pricing_share", "shortage_share", "promo_share"]].div(s, axis=0)

    return prof


def _generate_cases(cfg: GenerateConfig, rng: np.random.Generator, dims: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    start = pd.Timestamp(cfg.start_date)
    end = pd.Timestamp(cfg.end_date)

    customers = dims["dim_customers"]
    prof = _customer_behavior_profiles(customers, rng).set_index("customer_id")

    # allocate cases across customers using claim propensity
    cust_ids = customers["customer_id"].tolist()
    prop = prof.loc[cust_ids, "claim_propensity"].values
    prop = prop / prop.sum()
    case_customers = rng.choice(cust_ids, size=cfg.n_cases, p=prop)

    created = _sample_dates(rng, start, end, cfg.n_cases)
    created = pd.Series(created).sort_values(ignore_index=True)

    # invoice basics
    invoice_date = created - pd.to_timedelta(_triangular_int(rng, 0, 7, 30, cfg.n_cases), unit="D")
    due_date = invoice_date + pd.to_timedelta(rng.integers(15, 46, size=cfg.n_cases), unit="D")
    payment_date = created + pd.to_timedelta(_triangular_int(rng, 0, 4, 18, cfg.n_cases), unit="D")

    # amounts: lognormal with customer tier effect
    tier_map = customers.set_index("customer_id")["tier"].to_dict()
    tier_mult = np.array([{"Strategic": 1.55, "Core": 1.0, "Long-tail": 0.75}[tier_map[c]] for c in case_customers])
    base_amt = rng.lognormal(mean=7.1, sigma=0.75, size=cfg.n_cases)  # ~ $1k-$20k typical; long tail smaller
    open_amount = np.clip(base_amt * tier_mult, 75, 180000).round(2)

    # category selection per customer profile
    cat = []
    for c in case_customers:
        p = prof.loc[c]
        cat.append(
            rng.choice(["Pricing", "Shortage", "Promo Compliance"], p=[p["pricing_share"], p["shortage_share"], p["promo_share"]])
        )
    cat = np.array(cat, dtype=object)

    taxonomy_df, taxonomy = _reason_taxonomy()
    sub = np.empty(cfg.n_cases, dtype=object)
    for i, rc in enumerate(cat):
        sub[i] = rng.choice(taxonomy[rc])

    # attributes
    warehouse_ids = dims["dim_warehouses"]["warehouse_id"].tolist()
    carrier_ids = dims["dim_carriers"]["carrier_id"].tolist()

    wh = np.where(cat == "Shortage", rng.choice(warehouse_ids, size=cfg.n_cases), None)
    car = np.where(cat == "Shortage", rng.choice(carrier_ids, size=cfg.n_cases), None)
    promo_id = np.where(cat == "Promo Compliance", [f"PR-{x:05d}" for x in rng.integers(1, 2200, size=cfg.n_cases)], None)

    # source channels
    source = _choose_weighted(rng, ["EDI 820", "Portal", "Email", "Manual Entry"], [0.34, 0.28, 0.22, 0.16], cfg.n_cases)

    # documentation completeness at intake depends on customer documentation quality and category
    docq = np.array([prof.loc[c, "documentation_quality"] for c in case_customers])
    cat_penalty = np.where(cat == "Promo Compliance", 0.16, np.where(cat == "Shortage", 0.10, 0.06))
    doc_complete_prob = np.clip(docq - cat_penalty, 0.05, 0.95)
    docs_complete_at_intake = rng.random(cfg.n_cases) < doc_complete_prob

    # initial routing and handoffs (manual/inconsistent as-is)
    base_handoffs = np.where(cat == "Promo Compliance", rng.integers(2, 6, size=cfg.n_cases),
                             np.where(cat == "Shortage", rng.integers(1, 5, size=cfg.n_cases), rng.integers(1, 4, size=cfg.n_cases)))
    # missing docs causes more handoffs
    base_handoffs = base_handoffs + (~docs_complete_at_intake) * rng.integers(1, 3, size=cfg.n_cases)
    handoffs = np.clip(base_handoffs, 0, 9)

    touches = np.clip(handoffs + rng.integers(1, 6, size=cfg.n_cases), 1, 14)

    # assign analysts
    analysts = dims["dim_analysts"]["analyst_id"].tolist()
    analyst_id = rng.choice(analysts, size=cfg.n_cases)

    # define SLA targets by category for as-is (looser) and to-be (tighter); keep numeric for scoring
    asis_assign_sla = rng.integers(1, 4, size=cfg.n_cases)  # days
    asis_first_touch_sla = rng.integers(3, 8, size=cfg.n_cases)
    asis_resolution_target = np.where(cat == "Pricing", rng.integers(15, 31, size=cfg.n_cases),
                                      np.where(cat == "Shortage", rng.integers(20, 41, size=cfg.n_cases), rng.integers(30, 61, size=cfg.n_cases)))

    # cycle time drivers
    month_end = _month_end_flag(created)
    month_end_delay = month_end * rng.integers(2, 10, size=cfg.n_cases)
    missing_docs_delay = (~docs_complete_at_intake) * rng.integers(8, 35, size=cfg.n_cases)
    cross_func_delay = handoffs * rng.integers(2, 7, size=cfg.n_cases)

    # base resolution time
    base = np.where(cat == "Pricing", rng.integers(10, 35, size=cfg.n_cases),
                    np.where(cat == "Shortage", rng.integers(14, 45, size=cfg.n_cases), rng.integers(18, 60, size=cfg.n_cases)))

    # backlog worsening trend: later-created cases skew slower and more likely to age >90
    t = (created - created.min()).dt.days.values
    trend = (t / max(t.max(), 1))
    trend_delay = (trend * rng.integers(0, 35, size=cfg.n_cases)).astype(int)

    cycle_days = base + month_end_delay + missing_docs_delay + cross_func_delay + trend_delay
    cycle_days = np.clip(cycle_days, 2, 240)

    # assignment and first touch timestamps
    assigned_days = np.clip(rng.integers(0, 4, size=cfg.n_cases) + (month_end * rng.integers(0, 3, size=cfg.n_cases)), 0, 12)
    assigned_at = [created.iloc[i] + pd.Timedelta(days=int(assigned_days[i])) for i in range(cfg.n_cases)]
    first_touch_days = np.clip(assigned_days + rng.integers(1, 6, size=cfg.n_cases) + (~docs_complete_at_intake) * rng.integers(1, 6, size=cfg.n_cases), 1, 25)
    first_touch_at = [created.iloc[i] + pd.Timedelta(days=int(first_touch_days[i])) for i in range(cfg.n_cases)]

    # outcomes
    # Probability of validity depends on customer invalid rate and category; promo tends to have higher invalid/duplicate rates.
    invalid = np.array([prof.loc[c, "invalid_claim_rate"] for c in case_customers])
    cat_invalid_uplift = np.where(cat == "Promo Compliance", 0.06, np.where(cat == "Pricing", 0.02, 0.03))
    invalid_prob = np.clip(invalid + cat_invalid_uplift, 0.05, 0.55)
    is_valid = rng.random(cfg.n_cases) > invalid_prob

    # recovery for valid claims: some collected back (debit), some credited (concession), some partial.
    # for invalid claims: mostly collected, some negotiated partial, some written off if aged.
    aged90_flag_expected = cycle_days > 90
    late_penalty = np.where(aged90_flag_expected, 0.10, 0.0)

    # base recovery rate by category
    base_recovery = np.where(cat == "Pricing", 0.62, np.where(cat == "Shortage", 0.55, 0.48))
    # valid: higher chance of concession/credit memo; invalid: higher chance of collection
    recovery_rate = np.where(is_valid, base_recovery - late_penalty, np.clip(0.82 - late_penalty, 0.55, 0.92))
    # convert to realized recovered amount fraction
    realized = np.clip(rng.normal(recovery_rate, 0.12, size=cfg.n_cases), 0.0, 1.0)
    recovered_amount = (open_amount * realized).round(2)
    concession_amount = (open_amount - recovered_amount).round(2)

    # close status: some remain open as of end
    close_prob = np.clip(0.86 - (trend * 0.10), 0.70, 0.90)  # later in time: more open backlog
    is_closed = rng.random(cfg.n_cases) < close_prob

    closed_at = []
    status = []
    close_type = []
    for i in range(cfg.n_cases):
        if is_closed[i]:
            dt = created.iloc[i] + pd.Timedelta(days=int(cycle_days[i]))
            if dt > end:
                # cannot close after end; keep open
                is_closed[i] = False
                status.append("Open")
                close_type.append(None)
                closed_at.append(pd.NaT)
                continue
            status.append("Closed")
            closed_at.append(dt)

            if is_valid[i]:
                # likely credit or partial
                ct = rng.choice(["Credit Memo", "Partial Settlement", "Write-off"], p=[0.66, 0.28, 0.06])
            else:
                ct = rng.choice(["Collected", "Partial Settlement", "Write-off"], p=[0.72, 0.20, 0.08])
            close_type.append(ct)
        else:
            status.append("Open")
            close_type.append(None)
            closed_at.append(pd.NaT)

    closed_at = pd.to_datetime(pd.Series(closed_at))

    # root cause tagging completeness as-is (inconsistent)
    root_cause_complete_prob = np.where(status == np.array("Closed"), 0.62, 0.35)
    root_cause_complete_prob = np.clip(root_cause_complete_prob - (~docs_complete_at_intake) * 0.10, 0.15, 0.85)
    root_cause_tagged = rng.random(cfg.n_cases) < root_cause_complete_prob

    root_cause_pool = {
        "Pricing": ["Master data - pricing", "Deal setup timing", "Terms configuration", "Billing error", "Customer pricing file mismatch"],
        "Shortage": ["Warehouse pick/pack", "Carrier performance", "POD missing/late", "Customer receiving variance", "Returns process"],
        "Promo Compliance": ["Promo setup missing", "Eligibility mismatch", "Duplicate/stacked claim", "Retailer compliance proof missing", "Accrual calculation mismatch"],
    }
    root_cause = []
    for i, rc in enumerate(cat):
        if root_cause_tagged[i]:
            root_cause.append(rng.choice(root_cause_pool[rc]))
        else:
            root_cause.append("Uncategorized")
    root_cause = np.array(root_cause, dtype=object)

    # SLA breaches (as-is) based on targets
    assign_breach = assigned_days > asis_assign_sla
    first_touch_breach = first_touch_days > asis_first_touch_sla
    resolution_breach = np.where(np.array(status) == "Closed", cycle_days > asis_resolution_target, (end - created).dt.days.values > asis_resolution_target)

    # priority score (as-is: weak usage). We'll still compute a "recommended" score later in to-be table.
    priority_inputs = pd.DataFrame(
        {
            "amount": open_amount,
            "age": (end - created).dt.days.values,
            "docs_complete": docs_complete_at_intake.astype(int),
            "handoffs": handoffs,
            "category": cat,
        }
    )

    # Normalize features
    amt_norm = (np.log1p(priority_inputs["amount"]) - np.log1p(priority_inputs["amount"]).min()) / (
        np.log1p(priority_inputs["amount"]).max() - np.log1p(priority_inputs["amount"]).min() + 1e-9
    )
    age_norm = np.clip(priority_inputs["age"] / 120.0, 0, 1)
    docs_norm = 1 - priority_inputs["docs_complete"]  # missing docs increases priority risk (deadline)
    handoffs_norm = np.clip(priority_inputs["handoffs"] / 8.0, 0, 1)
    cat_risk = priority_inputs["category"].map({"Pricing": 0.55, "Shortage": 0.62, "Promo Compliance": 0.72}).astype(float)

    priority_score_recommended = (0.40 * amt_norm + 0.25 * age_norm + 0.15 * cat_risk + 0.10 * docs_norm + 0.10 * handoffs_norm)
    priority_score_recommended = np.clip(priority_score_recommended, 0, 1)

    df = pd.DataFrame(
        {
            "case_id": [f"DED-{i+1:07d}" for i in range(cfg.n_cases)],
            "customer_id": case_customers,
            "created_at": created,
            "invoice_date": invoice_date,
            "due_date": due_date,
            "payment_date": payment_date,
            "source_channel": source,
            "reason_category": cat,
            "sub_reason": sub,
            "open_amount": open_amount,
            "currency": "USD",
            "warehouse_id": wh,
            "carrier_id": car,
            "promo_id": promo_id,
            "assigned_analyst_id": analyst_id,
            "assigned_at": pd.to_datetime(pd.Series(assigned_at)),
            "first_touch_at": pd.to_datetime(pd.Series(first_touch_at)),
            "status": status,
            "closed_at": closed_at,
            "close_type": close_type,
            "is_valid_claim": is_valid,
            "docs_complete_at_intake": docs_complete_at_intake,
            "handoff_count": handoffs,
            "touch_count": touches,
            "cycle_time_days": cycle_days,
            "root_cause": root_cause,
            "root_cause_tagged": root_cause_tagged,
            "sla_assign_breach": assign_breach,
            "sla_first_touch_breach": first_touch_breach,
            "sla_resolution_breach": resolution_breach,
            "priority_score_recommended": priority_score_recommended.round(4),
            "month_end_window": month_end,
        }
    )

    # current age as-of end
    df["age_days_as_of_end"] = np.where(df["status"].eq("Closed"), (df["closed_at"] - df["created_at"]).dt.days, (end - df["created_at"]).dt.days)
    df["age_days_as_of_end"] = df["age_days_as_of_end"].astype(int)
    df["aging_bucket"] = pd.cut(
        df["age_days_as_of_end"],
        bins=[-1, 30, 60, 90, 120, 10_000],
        labels=["0-30", "31-60", "61-90", "91-120", "120+"],
    )

    # recovered/conceded only if closed; else 0 for realized, but keep potential for forecasting
    df["recovered_amount"] = np.where(df["status"].eq("Closed"), recovered_amount, 0.0)
    df["concession_amount"] = np.where(df["status"].eq("Closed"), concession_amount, 0.0)

    return df


def _simulate_to_be_from_as_is(cases: pd.DataFrame, dims: Dict[str, pd.DataFrame], rng: np.random.Generator) -> pd.DataFrame:
    """
    Create a "to-be" scenario by applying improvements:
      - Better documentation capture (higher docs completeness)
      - Lower handoffs/touches
      - Faster cycle times (esp. pricing and promo via automation)
      - Higher recovery for aged/valid, lower write-off leakage
      - Higher root-cause tagging completeness
      - Better SLA adherence
    """
    df = cases.copy()

    end = pd.Timestamp(GenerateConfig().end_date)

    # Improve docs completeness at intake: increase probability by category
    # For already complete, stays complete; for incomplete, flip some to complete.
    flip_prob = np.where(df["reason_category"].eq("Pricing"), 0.35,
                         np.where(df["reason_category"].eq("Shortage"), 0.30, 0.40))
    flip = (~df["docs_complete_at_intake"]) & (rng.random(len(df)) < flip_prob)
    df["docs_complete_at_intake"] = df["docs_complete_at_intake"] | flip

    # Reduce handoffs and touches
    df["handoff_count"] = np.clip(df["handoff_count"] - rng.integers(1, 4, size=len(df)) - (df["docs_complete_at_intake"] * rng.integers(0, 2, size=len(df))), 0, 7)
    df["touch_count"] = np.clip(df["touch_count"] - rng.integers(1, 5, size=len(df)), 1, 12)

    # Faster assignment/first touch using auto-routing + worklists
    assigned_days_new = np.clip((df["assigned_at"] - df["created_at"]).dt.days.values - rng.integers(0, 2, size=len(df)), 0, 6)
    first_touch_days_new = np.clip((df["first_touch_at"] - df["created_at"]).dt.days.values - rng.integers(1, 4, size=len(df)) - (df["docs_complete_at_intake"] * rng.integers(0, 2, size=len(df))), 1, 18)

    df["assigned_at"] = df["created_at"] + pd.to_timedelta(assigned_days_new, unit="D")
    df["first_touch_at"] = df["created_at"] + pd.to_timedelta(first_touch_days_new, unit="D")

    # Cycle time reduction with biggest impact on promo and pricing
    cat = df["reason_category"].values
    base_reduction = np.where(cat == "Pricing", rng.integers(6, 18, size=len(df)),
                              np.where(cat == "Shortage", rng.integers(5, 14, size=len(df)), rng.integers(10, 24, size=len(df))))
    docs_bonus = df["docs_complete_at_intake"].astype(int).values * rng.integers(2, 10, size=len(df))
    handoff_bonus = (df["handoff_count"].values <= 2) * rng.integers(1, 8, size=len(df))
    reduce_days = base_reduction + docs_bonus + handoff_bonus

    df["cycle_time_days"] = np.clip(df["cycle_time_days"] - reduce_days, 2, 160)

    # Close more cases within horizon due to speed; for those already open, some close
    was_open = df["status"].eq("Open")
    close_more_prob = np.where(df["reason_category"].eq("Promo Compliance"), 0.22, np.where(df["reason_category"].eq("Shortage"), 0.18, 0.16))
    to_close = was_open & (rng.random(len(df)) < close_more_prob)
    df.loc[to_close, "status"] = "Closed"
    df.loc[to_close, "closed_at"] = df.loc[to_close, "created_at"] + pd.to_timedelta(df.loc[to_close, "cycle_time_days"], unit="D")

    # For closed cases, adjust closed_at if it now exceeds end date => keep open
    too_late = (df["status"].eq("Closed")) & (df["closed_at"] > end)
    df.loc[too_late, "status"] = "Open"
    df.loc[too_late, "closed_at"] = pd.NaT
    df.loc[too_late, "close_type"] = None

    # Recovery improvements:
    # - Faster cycle reduces leakage; - automation improves pricing & promo validation.
    is_closed = df["status"].eq("Closed").values
    age_at_close = np.where(is_closed, (df["closed_at"] - df["created_at"]).dt.days.values, (end - df["created_at"]).dt.days.values)
    age_factor = np.clip(age_at_close / 120.0, 0, 1)

    base_recovery = np.where(cat == "Pricing", 0.62, np.where(cat == "Shortage", 0.55, 0.48))
    uplift = np.where(cat == "Pricing", 0.08, np.where(cat == "Shortage", 0.05, 0.10))  # promo automation bigger uplift
    # diminishing uplift with higher age
    uplift = uplift * (1 - 0.55 * age_factor)

    # valid claims: likely concessions; invalid: more collected; both improve slightly with better evidence
    valid = df["is_valid_claim"].values
    recovery_rate = np.where(valid, base_recovery + uplift, np.clip(0.84 + 0.03 - 0.05 * age_factor, 0.60, 0.94))
    realized = np.clip(rng.normal(recovery_rate, 0.10, size=len(df)), 0.0, 1.0)
    recovered_amount = (df["open_amount"].values * realized).round(2)
    concession_amount = (df["open_amount"].values - recovered_amount).round(2)

    df["recovered_amount"] = np.where(is_closed, recovered_amount, 0.0)
    df["concession_amount"] = np.where(is_closed, concession_amount, 0.0)

    # close types shift: fewer write-offs; more collected/partial with better evidence
    for idx in df.index[df["status"].eq("Closed")]:
        if pd.isna(df.at[idx, "close_type"]):
            if df.at[idx, "is_valid_claim"]:
                df.at[idx, "close_type"] = rng.choice(["Credit Memo", "Partial Settlement", "Write-off"], p=[0.72, 0.25, 0.03])
            else:
                df.at[idx, "close_type"] = rng.choice(["Collected", "Partial Settlement", "Write-off"], p=[0.78, 0.19, 0.03])

    # Root cause tagging becomes disciplined
    df["root_cause_tagged"] = rng.random(len(df)) < np.where(df["status"].eq("Closed"), 0.92, 0.65)
    df.loc[~df["root_cause_tagged"], "root_cause"] = "Uncategorized"

    # SLA targets become tighter; breaches drop
    assign_sla = 2
    first_touch_sla = 4
    res_sla = np.where(cat == "Pricing", 20, np.where(cat == "Shortage", 30, 45))
    assign_days = (df["assigned_at"] - df["created_at"]).dt.days.values
    first_touch_days = (df["first_touch_at"] - df["created_at"]).dt.days.values
    res_days = np.where(df["status"].eq("Closed").values, (df["closed_at"] - df["created_at"]).dt.days.values, (end - df["created_at"]).dt.days.values)

    df["sla_assign_breach"] = assign_days > assign_sla
    df["sla_first_touch_breach"] = first_touch_days > first_touch_sla
    df["sla_resolution_breach"] = res_days > res_sla

    # Update aging fields
    df["age_days_as_of_end"] = np.where(df["status"].eq("Closed"), (df["closed_at"] - df["created_at"]).dt.days, (end - df["created_at"]).dt.days).astype(int)
    df["aging_bucket"] = pd.cut(df["age_days_as_of_end"], bins=[-1, 30, 60, 90, 120, 10_000], labels=["0-30", "31-60", "61-90", "91-120", "120+"])

    return df


def generate_all(cfg: GenerateConfig = GenerateConfig(), seed: int = SEED) -> Dict[str, pd.DataFrame]:
    rng = _rng(seed)
    dims = _create_dimensions(cfg, rng)
    cases_as_is = _generate_cases(cfg, rng, dims)

    cases_to_be = _simulate_to_be_from_as_is(cases_as_is, dims, rng)

    taxonomy_df, _ = _reason_taxonomy()
    docs_df = _doc_requirements()

    # event log for process map (both scenarios)
    event_as_is = build_event_log(cases_as_is, scenario="As-Is")
    event_to_be = build_event_log(cases_to_be, scenario="To-Be")

    return {
        **dims,
        "dim_reason_taxonomy": taxonomy_df,
        "dim_doc_requirements": docs_df,
        "fact_deductions_as_is": cases_as_is,
        "fact_deductions_to_be": cases_to_be,
        "event_log": pd.concat([event_as_is, event_to_be], ignore_index=True),
    }


def build_event_log(cases: pd.DataFrame, scenario: str) -> pd.DataFrame:
    """
    Minimal event log for a process mining-style view.
    Captures happy vs unhappy paths using:
      - docs completeness
      - handoffs
      - SLA breaches
      - age > 90
    """
    end = pd.Timestamp(GenerateConfig().end_date)
    df = cases.copy()

    created = df["created_at"]
    assigned = df["assigned_at"]
    first_touch = df["first_touch_at"]
    closed = df["closed_at"].fillna(pd.NaT)

    # derive intermediate timestamps
    # request docs happens if missing docs
    req_docs_at = np.where(
        ~df["docs_complete_at_intake"].values,
        (pd.to_datetime(first_touch) + pd.to_timedelta(2, unit="D")).values,
        pd.NaT,
    )
    docs_received_at = np.where(
        ~df["docs_complete_at_intake"].values,
        (pd.to_datetime(first_touch) + pd.to_timedelta(2 + np.minimum(18, df["handoff_count"].values * 2 + 4), unit="D")).values,
        pd.NaT,
    )
    routed_at = (pd.to_datetime(first_touch) + pd.to_timedelta(np.minimum(10, df["handoff_count"].values), unit="D")).values
    resolved_at = np.where(df["status"].eq("Closed").values, closed.values, pd.NaT)

    events = []
    for idx, case_id in enumerate(df["case_id"].values):
        events.append((case_id, scenario, "Deduction Created", created.iloc[idx]))
        events.append((case_id, scenario, "Assigned", assigned.iloc[idx]))
        events.append((case_id, scenario, "First Touch", first_touch.iloc[idx]))

        if pd.notna(req_docs_at[idx]):
            events.append((case_id, scenario, "Request Docs", pd.Timestamp(req_docs_at[idx])))
            events.append((case_id, scenario, "Docs Received", pd.Timestamp(docs_received_at[idx])))

        # Handoff proxy
        if df["handoff_count"].iloc[idx] >= 3:
            events.append((case_id, scenario, "Cross-Functional Handoff", pd.Timestamp(routed_at[idx])))

        if pd.notna(resolved_at[idx]):
            events.append((case_id, scenario, "Resolved/Closed", pd.Timestamp(resolved_at[idx])))
        else:
            # open cases end marker for elapsed analysis
            events.append((case_id, scenario, "Still Open (As-Of End)", end))

    ev = pd.DataFrame(events, columns=["case_id", "scenario", "event_name", "event_time"])
    ev["event_time"] = pd.to_datetime(ev["event_time"])

    # Path classification
    # happy: docs complete OR docs received quickly; low handoffs; no SLA resolution breach; not aged >90
    features = df.set_index("case_id")[
        ["docs_complete_at_intake", "handoff_count", "sla_resolution_breach", "age_days_as_of_end", "status"]
    ].copy()
    happy = (
        (features["handoff_count"] <= 2)
        & (~features["sla_resolution_breach"])
        & (features["age_days_as_of_end"] <= 60)
        & (features["status"].eq("Closed"))
    )
    features["path_type"] = np.where(happy, "Happy Path", "Unhappy Path")
    ev = ev.merge(features[["path_type"]], left_on="case_id", right_index=True, how="left")

    return ev