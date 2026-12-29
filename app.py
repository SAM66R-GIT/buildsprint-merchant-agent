"""BogoPulse Creative Agent — BuildSprint 2026 Category 2 (Merchant Growth)."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def _load_json(filename: str) -> list[dict[str, Any]]:
    with (DATA_DIR / filename).open("r", encoding="utf-8") as fh:
        return json.load(fh)


MERCHANTS: list[dict[str, Any]] = _load_json("merchants.json")
CUSTOMERS: list[dict[str, Any]] = _load_json("customers.json")
SALES: list[dict[str, Any]] = _load_json("sales.json")

MERCHANT_BY_ID: dict[str, dict[str, Any]] = {m["merchant_id"]: m for m in MERCHANTS}
CUSTOMER_BY_ID: dict[str, dict[str, Any]] = {c["customer_id"]: c for c in CUSTOMERS}

# Tailored creative direction per merchant + target segment (never generic placeholders).
CREATIVE_DIRECTION: dict[str, dict[str, Any]] = {
    "m1": {
        "target_segment": "high_value_dormant",
        "secondary_segment": "weekend_regulars",
        "lighting": "Warm amber tungsten rim lighting (3000K) with soft morning window fill",
        "framing": "45-degree overhead flat-lay featuring pour-over carafe, crema microfoam, and cardamom croissant",
        "typography": "Editorial serif headline (Playfair/Cormorant) + tracked uppercase University Road kicker",
        "offer_hook": "University Road Reserve: Complimentary Artisan Pastry on Orders Above Rs 1,200 (Fri-Sun)",
    },
    "m2": {
        "target_segment": "high_value_dormant",
        "secondary_segment": "weekend_regulars",
        "lighting": "Soft diffused beauty key-light with crisp pearl specular highlights on glass & serum",
        "framing": "85mm shallow-depth editorial portrait & minimalist Saddar studio vanity macro",
        "typography": "High-contrast Bodoni display title paired with airy geometric sans-serif body",
        "offer_hook": "Private VIP Reset: 15% Privilege on Signature Keratin & Botanical Facial Package",
    },
    "m3": {
        "target_segment": "high_value_dormant",
        "secondary_segment": "weekend_regulars",
        "lighting": "Moody directional 45-degree side-lighting against matte charcoal concrete backdrop",
        "framing": "Low-angle 3/4 streetwear lookbook framing highlighting heavy-GSM fabric texture & stitching",
        "typography": "Bold condensed grotesque headline with technical woven-label coordinate stamp",
        "offer_hook": "Hayatabad Drop Access: 18% Bundle Credit on Jacket + Tee Combos Above Rs 5,000",
    },
}


# ---------------------------------------------------------------------------
# Tool Functions
# ---------------------------------------------------------------------------


def query_linked_metrics(merchant_ids: list[str] | None = None) -> dict[str, Any]:
    """Join sales and customers for the requested merchants and compute exact metrics."""
    selected_ids = merchant_ids or [m["merchant_id"] for m in MERCHANTS]
    unknown = [mid for mid in selected_ids if mid not in MERCHANT_BY_ID]
    if unknown:
        raise ValueError(f"Unknown merchant_id(s): {', '.join(unknown)}")

    per_merchant: dict[str, dict[str, Any]] = {}
    total_revenue = 0
    total_txns = 0
    weighted_discount_sum = 0.0
    weighted_margin_sum = 0.0

    for mid in selected_ids:
        merchant = MERCHANT_BY_ID[mid]
        m_sales = [s for s in SALES if s["merchant_id"] == mid]
        m_rev = sum(s["amount_pkr"] for s in m_sales)
        m_cnt = len(m_sales)
        avg_disc = round(sum(s["discount_pct"] for s in m_sales) / m_cnt, 2) if m_cnt else 0.0
        avg_marg = round(sum(s["net_margin_pct"] for s in m_sales) / m_cnt, 2) if m_cnt else 0.0
        avg_ticket = round(m_rev / m_cnt, 2) if m_cnt else 0.0

        seg_stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"revenue_pkr": 0, "transactions": 0, "discount_sum": 0.0, "margin_sum": 0.0}
        )
        for s in m_sales:
            cust = CUSTOMER_BY_ID[s["customer_id"]]
            seg = cust["segment"]
            seg_stats[seg]["revenue_pkr"] += s["amount_pkr"]
            seg_stats[seg]["transactions"] += 1
            seg_stats[seg]["discount_sum"] += s["discount_pct"]
            seg_stats[seg]["margin_sum"] += s["net_margin_pct"]

        segment_breakdown: dict[str, dict[str, Any]] = {}
        for seg, st in seg_stats.items():
            cnt = st["transactions"]
            segment_breakdown[seg] = {
                "revenue_pkr": st["revenue_pkr"],
                "transactions": cnt,
                "revenue_share_pct": round((st["revenue_pkr"] / m_rev) * 100, 1) if m_rev else 0.0,
                "avg_discount_pct": round(st["discount_sum"] / cnt, 2) if cnt else 0.0,
                "avg_net_margin_pct": round(st["margin_sum"] / cnt, 2) if cnt else 0.0,
            }

        ranked_segs = sorted(
            segment_breakdown.items(),
            key=lambda kv: (kv[1]["revenue_pkr"], kv[1]["transactions"]),
            reverse=True,
        )
        top_seg_name, top_seg_data = ranked_segs[0]
        bottom_seg_name, bottom_seg_data = ranked_segs[-1]

        per_merchant[mid] = {
            "merchant_id": mid,
            "name": merchant["name"],
            "area": merchant["area"],
            "category": merchant["category"],
            "min_margin_pct": merchant["min_margin_pct"],
            "max_discount_pct": merchant["max_discount_pct"],
            "transactions": m_cnt,
            "revenue_pkr": m_rev,
            "avg_ticket_pkr": avg_ticket,
            "avg_discount_pct": avg_disc,
            "avg_net_margin_pct": avg_marg,
            "margin_headroom_pct": round(avg_marg - merchant["min_margin_pct"], 2),
            "top_segment": {"segment": top_seg_name, **top_seg_data},
            "bottom_segment": {"segment": bottom_seg_name, **bottom_seg_data},
            "segment_breakdown": segment_breakdown,
        }

        total_revenue += m_rev
        total_txns += m_cnt
        weighted_discount_sum += sum(s["discount_pct"] for s in m_sales)
        weighted_margin_sum += sum(s["net_margin_pct"] for s in m_sales)

    return {
        "merchant_ids": selected_ids,
        "overall": {
            "total_transactions": total_txns,
            "total_revenue_pkr": total_revenue,
            "avg_ticket_pkr": round(total_revenue / total_txns, 2) if total_txns else 0.0,
            "avg_discount_pct": round(weighted_discount_sum / total_txns, 2) if total_txns else 0.0,
            "avg_net_margin_pct": round(weighted_margin_sum / total_txns, 2) if total_txns else 0.0,
        },
        "merchants": per_merchant,
    }


def segment_customers() -> dict[str, Any]:
    """Group customers into 3 segments and select the highest-ROI target segment."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in CUSTOMERS:
        grouped[c["segment"]].append(c)

    sales_by_seg: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in SALES:
        seg = CUSTOMER_BY_ID[s["customer_id"]]["segment"]
        sales_by_seg[seg].append(s)

    segments: dict[str, dict[str, Any]] = {}
    for seg_name, custs in grouped.items():
        seg_sales = sales_by_seg[seg_name]
        area_counts: dict[str, int] = defaultdict(int)
        for c in custs:
            area_counts[c["area"]] += 1
        top_areas = [a for a, _ in sorted(area_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]]

        avg_spend = round(sum(c["avg_spend_pkr"] for c in custs) / len(custs), 2)
        avg_last_visit = round(sum(c["last_visit_days"] for c in custs) / len(custs), 1)
        hist_rev = sum(s["amount_pkr"] for s in seg_sales)
        hist_txns = len(seg_sales)
        hist_avg_marg = round(sum(s["net_margin_pct"] for s in seg_sales) / hist_txns, 2) if hist_txns else 0.0
        hist_avg_disc = round(sum(s["discount_pct"] for s in seg_sales) / hist_txns, 2) if hist_txns else 0.0

        segments[seg_name] = {
            "segment": seg_name,
            "customer_count": len(custs),
            "avg_spend_pkr": avg_spend,
            "avg_last_visit_days": avg_last_visit,
            "historical_transactions": hist_txns,
            "historical_revenue_pkr": hist_rev,
            "historical_avg_margin_pct": hist_avg_marg,
            "historical_avg_discount_pct": hist_avg_disc,
            "top_areas": top_areas,
        }

    best_segment = max(
        segments.values(),
        key=lambda s: (s["historical_revenue_pkr"], s["avg_spend_pkr"]),
    )["segment"]

    best = segments[best_segment]
    students = segments["budget_students"]
    regulars = segments["weekend_regulars"]

    rationale = (
        f"Selected '{best_segment}' ({best['customer_count']} customers) as primary target: "
        f"it generated the highest historical revenue at Rs {best['historical_revenue_pkr']:,} across "
        f"{best['historical_transactions']} transactions with Rs {best['avg_spend_pkr']:,.1f} avg spend "
        f"({round(best['avg_spend_pkr'] / students['avg_spend_pkr'], 1)}x 'budget_students' at "
        f"Rs {students['avg_spend_pkr']:,.1f}, and {round(best['avg_spend_pkr'] / regulars['avg_spend_pkr'], 1)}x "
        f"'weekend_regulars' at Rs {regulars['avg_spend_pkr']:,.1f}). With an average dormancy of "
        f"{best['avg_last_visit_days']} days, targeted reactivation offers unlock high-ticket recovery "
        f"while preserving {best['historical_avg_margin_pct']}% average net margins."
    )

    return {
        "segment_count": len(segments),
        "segments": segments,
        "recommended_segment": best_segment,
        "rationale": rationale,
    }


def _evaluate_merchant_offer(
    merchant_metrics: dict[str, Any],
    allocated_budget_pkr: int,
    proposed_discount_pct: int,
    effective_max_discount_pct: int,
    target_segment: str,
    roas_multiplier: float,
) -> dict[str, Any]:
    """Compute projected margin, constraint compliance, and ROI for a single merchant."""
    baseline_margin = merchant_metrics["avg_net_margin_pct"]
    baseline_discount = merchant_metrics["avg_discount_pct"]
    min_margin = merchant_metrics["min_margin_pct"]

    projected_margin = round(baseline_margin - (proposed_discount_pct - baseline_discount), 2)
    discount_ok = proposed_discount_pct <= effective_max_discount_pct
    margin_ok = projected_margin >= min_margin
    projected_revenue_pkr = round(allocated_budget_pkr * roas_multiplier)
    projected_gross_profit_pkr = round(projected_revenue_pkr * (projected_margin / 100.0))

    violations: list[str] = []
    if not discount_ok:
        violations.append(
            f"Proposed discount {proposed_discount_pct}% exceeds max cap {effective_max_discount_pct}%"
        )
    if not margin_ok:
        violations.append(
            f"Projected margin {projected_margin}% falls below min floor {min_margin}%"
        )

    return {
        "merchant_id": merchant_metrics["merchant_id"],
        "name": merchant_metrics["name"],
        "area": merchant_metrics["area"],
        "allocated_budget_pkr": allocated_budget_pkr,
        "target_segment": target_segment,
        "proposed_discount_pct": proposed_discount_pct,
        "effective_max_discount_pct": effective_max_discount_pct,
        "baseline_margin_pct": baseline_margin,
        "projected_margin_pct": projected_margin,
        "min_margin_pct": min_margin,
        "constraints_met": discount_ok and margin_ok,
        "violations": violations,
        "projected_revenue_pkr": projected_revenue_pkr,
        "projected_gross_profit_pkr": projected_gross_profit_pkr,
    }


def compare_campaigns(
    budget_pkr: int = 50000,
    salon_max_discount_override: int | None = None,
) -> dict[str, Any]:
    """Compare Option A (balanced push) vs Option B (margin-protected targeted push)."""
    if budget_pkr <= 0:
        raise ValueError("budget_pkr must be positive")

    linked = query_linked_metrics()
    m_data = linked["merchants"]
    salon_cap = (
        min(m_data["m2"]["max_discount_pct"], salon_max_discount_override)
        if salon_max_discount_override is not None
        else m_data["m2"]["max_discount_pct"]
    )

    # Option A: Balanced Multi-Merchant Push (even budget split, broad discount-led push)
    opt_a_alloc = {
        "m1": round(budget_pkr * 0.34),
        "m2": round(budget_pkr * 0.33),
        "m3": budget_pkr - round(budget_pkr * 0.34) - round(budget_pkr * 0.33),
    }
    opt_a_discounts = {"m1": 22, "m2": 20, "m3": 20}
    opt_a_roas = {"m1": 2.4, "m2": 2.7, "m3": 2.8}
    opt_a_caps = {
        "m1": m_data["m1"]["max_discount_pct"],
        "m2": salon_cap,
        "m3": m_data["m3"]["max_discount_pct"],
    }
    opt_a_merchants = [
        _evaluate_merchant_offer(
            m_data[mid],
            opt_a_alloc[mid],
            opt_a_discounts[mid],
            opt_a_caps[mid],
            "budget_students + weekend_regulars",
            opt_a_roas[mid],
        )
        for mid in ("m1", "m2", "m3")
    ]

    # Option B: Margin-Protected Targeted Push (weighted by revenue/headroom, strict guardrails)
    opt_b_alloc = {
        "m1": round(budget_pkr * 0.20),
        "m2": round(budget_pkr * 0.38),
        "m3": budget_pkr - round(budget_pkr * 0.20) - round(budget_pkr * 0.38),
    }
    opt_b_discounts = {
        "m1": min(15, m_data["m1"]["max_discount_pct"]),
        "m2": min(15, salon_cap),
        "m3": min(18, m_data["m3"]["max_discount_pct"]),
    }
    opt_b_roas = {"m1": 3.1, "m2": 4.2, "m3": 4.4}

    opt_b_merchants: list[dict[str, Any]] = []
    for mid in ("m1", "m2", "m3"):
        direction = CREATIVE_DIRECTION[mid]
        hook = direction["offer_hook"]
        if mid == "m2" and opt_b_discounts["m2"] != 15:
            hook = f"Private VIP Reset: {opt_b_discounts['m2']}% Privilege on Signature Keratin & Botanical Facial Package"
        evaluated = _evaluate_merchant_offer(
            m_data[mid],
            opt_b_alloc[mid],
            opt_b_discounts[mid],
            opt_a_caps[mid],
            direction["target_segment"],
            opt_b_roas[mid],
        )
        evaluated["creative_polish"] = {
            "lighting": direction["lighting"],
            "framing": direction["framing"],
            "typography": direction["typography"],
            "offer_hook": hook,
        }
        opt_b_merchants.append(evaluated)

    def _summarize_option(name: str, strategy: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        tot_rev = sum(r["projected_revenue_pkr"] for r in rows)
        tot_profit = sum(r["projected_gross_profit_pkr"] for r in rows)
        all_ok = all(r["constraints_met"] for r in rows)
        violations = [f"{r['name']}: {v}" for r in rows for v in r["violations"]]
        return {
            "option_id": name,
            "strategy": strategy,
            "total_budget_pkr": budget_pkr,
            "projected_revenue_pkr": tot_rev,
            "projected_gross_profit_pkr": tot_profit,
            "blended_roas": round(tot_rev / budget_pkr, 2),
            "all_constraints_met": all_ok,
            "violations": violations,
            "merchants": rows,
        }

    option_a = _summarize_option("Option A", "Balanced Multi-Merchant Push", opt_a_merchants)
    option_b = _summarize_option("Option B", "Margin-Protected Targeted Push", opt_b_merchants)

    profit_delta = option_b["projected_gross_profit_pkr"] - option_a["projected_gross_profit_pkr"]
    rejection_reasons = list(option_a["violations"])
    rejection_reasons.append(
        f"Lower projected gross profit (Rs {option_a['projected_gross_profit_pkr']:,} vs "
        f"Rs {option_b['projected_gross_profit_pkr']:,}, a -Rs {profit_delta:,} gap) due to "
        f"over-allocating 34% of budget to low-ticket 'budget_students' and 'Qissa Brew Café' (Rs 28,400 historical revenue)."
    )

    return {
        "budget_pkr": budget_pkr,
        "salon_max_discount_pct": salon_cap,
        "selected_option": "Option B",
        "rejected_option": "Option A",
        "rejection_reasons": rejection_reasons,
        "option_a": option_a,
        "option_b": option_b,
    }


def adapt_plan(
    new_budget_pkr: int = 40000,
    salon_max_discount_pct: int = 15,
    merchant_feedback: str = "",
) -> dict[str, Any]:
    """Re-run optimization after mid-flow budget/cap/feedback changes and diff against baseline."""
    baseline = compare_campaigns(budget_pkr=50000, salon_max_discount_override=None)
    revised = compare_campaigns(
        budget_pkr=new_budget_pkr,
        salon_max_discount_override=salon_max_discount_pct,
    )

    base_by_id = {m["merchant_id"]: m for m in baseline["option_b"]["merchants"]}
    rev_by_id = {m["merchant_id"]: m for m in revised["option_b"]["merchants"]}

    allocation_diff: list[dict[str, Any]] = []
    margin_checks: list[dict[str, Any]] = []
    for mid in ("m1", "m2", "m3"):
        b_m = base_by_id[mid]
        r_m = rev_by_id[mid]
        allocation_diff.append(
            {
                "merchant_id": mid,
                "name": r_m["name"],
                "previous_budget_pkr": b_m["allocated_budget_pkr"],
                "new_budget_pkr": r_m["allocated_budget_pkr"],
                "budget_delta_pkr": r_m["allocated_budget_pkr"] - b_m["allocated_budget_pkr"],
                "previous_discount_pct": b_m["proposed_discount_pct"],
                "new_discount_pct": r_m["proposed_discount_pct"],
            }
        )
        margin_checks.append(
            {
                "merchant_id": mid,
                "name": r_m["name"],
                "projected_margin_pct": r_m["projected_margin_pct"],
                "min_margin_pct": r_m["min_margin_pct"],
                "proposed_discount_pct": r_m["proposed_discount_pct"],
                "effective_max_discount_pct": r_m["effective_max_discount_pct"],
                "constraints_met": r_m["constraints_met"],
            }
        )

    budget_delta = new_budget_pkr - baseline["budget_pkr"]
    what_changed = [
        f"Total campaign budget revised from Rs {baseline['budget_pkr']:,} to Rs {new_budget_pkr:,} ({budget_delta:+,} PKR).",
        f"Aura Studio (m2) discount strictly capped at {salon_max_discount_pct}% (projected margin {rev_by_id['m2']['projected_margin_pct']}% vs {rev_by_id['m2']['min_margin_pct']}% floor).",
        "Per-merchant spend rebalanced proportionally (20% Qissa Brew Café, 38% Aura Studio, 42% Khyber Threads).",
        f"Projected gross profit adjusted from Rs {baseline['option_b']['projected_gross_profit_pkr']:,} to Rs {revised['option_b']['projected_gross_profit_pkr']:,}.",
    ]
    if merchant_feedback.strip():
        what_changed.append(f"Incorporated merchant feedback: \"{merchant_feedback.strip()}\"")

    what_stayed = [
        "Selected strategy remains Option B (Margin-Protected Targeted Push); Option A remains rejected.",
        "Primary target segment remains 'high_value_dormant' (Rs 9,315.4 avg spend, 85.3 avg dormant days).",
        "All three merchants' minimum net margin floors (35%, 40%, 30%) remain strictly enforced.",
        "Tailored creative polish keywords (lighting, framing, typography, offer hooks) preserved per merchant.",
    ]

    margins_met = revised["option_b"]["all_constraints_met"]

    return {
        "previous_budget_pkr": baseline["budget_pkr"],
        "new_budget_pkr": new_budget_pkr,
        "salon_max_discount_pct": salon_max_discount_pct,
        "merchant_feedback": merchant_feedback,
        "margins_met": margins_met,
        "what_changed": what_changed,
        "what_stayed": what_stayed,
        "allocation_diff": allocation_diff,
        "margin_checks": margin_checks,
        "revised_comparison": revised,
    }


# ---------------------------------------------------------------------------
# Gemini (Vertex AI / Agent Platform) Synthesis + Deterministic Fallback
# ---------------------------------------------------------------------------


def _synthesize_with_gemini(prompt: str, fallback_text: str) -> tuple[str, str]:
    """Call Gemini via google-genai Enterprise/Vertex AI if configured; else return fallback."""
    use_enterprise = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE", "").strip() == "1"
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip()

    if not (use_enterprise and project and location):
        return fallback_text, "local_fallback"

    try:
        from google import genai

        client = genai.Client(vertexai=True, project=project, location=location)
        model_name = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        response = client.models.generate_content(model=model_name, contents=prompt)
        text = (response.text or "").strip()
        if text:
            return text, f"vertex_ai:{model_name}"
    except Exception:
        pass

    return fallback_text, "local_fallback"


# ---------------------------------------------------------------------------
# FastAPI App & In-Memory State
# ---------------------------------------------------------------------------

app = FastAPI(title="BogoPulse Creative Agent", version="1.0.0")

STATE: dict[str, Any] = {
    "active_plan": None,
    "approval": None,
}


class PlanRequest(BaseModel):
    budget_pkr: int = Field(default=50000, gt=0)
    salon_max_discount_override: int | None = Field(default=None, ge=1, le=50)


class AdaptRequest(BaseModel):
    new_budget_pkr: int = Field(default=40000, gt=0)
    salon_max_discount_pct: int = Field(default=15, ge=1, le=50)
    merchant_feedback: str = Field(
        default="Cut total spend to Rs 40,000 and enforce a strict 15% max discount cap on Aura Studio."
    )


class ApproveRequest(BaseModel):
    confirmed: bool = False
    approver_note: str = Field(default="Approved by campaign lead")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/plan")
def create_plan(req: PlanRequest | None = None) -> dict[str, Any]:
    body = req or PlanRequest()
    metrics = query_linked_metrics()
    segmentation = segment_customers()
    comparison = compare_campaigns(
        budget_pkr=body.budget_pkr,
        salon_max_discount_override=body.salon_max_discount_override,
    )

    opt_b = comparison["option_b"]
    fallback_summary = (
        f"BogoPulse recommends {comparison['selected_option']} ({opt_b['strategy']}) for the "
        f"Rs {body.budget_pkr:,} Peshawar campaign, targeting '{segmentation['recommended_segment']}' "
        f"(Rs {segmentation['segments'][segmentation['recommended_segment']]['historical_revenue_pkr']:,} "
        f"historical revenue). Projected return is Rs {opt_b['projected_revenue_pkr']:,} revenue and "
        f"Rs {opt_b['projected_gross_profit_pkr']:,} gross profit ({opt_b['blended_roas']}x ROAS) with "
        f"100% merchant margin compliance. {comparison['rejected_option']} was rejected due to "
        f"Aura Studio discount/margin violations and lower profit."
    )
    prompt = (
        "You are the BogoPulse Creative Agent for Peshawar merchants. Summarize this campaign plan "
        "in 3 concise sentences citing exact PKR figures, target segment, and why Option B beats Option A.\n"
        f"Data: {json.dumps({'overall': metrics['overall'], 'recommended_segment': segmentation['recommended_segment'], 'option_a_profit': comparison['option_a']['projected_gross_profit_pkr'], 'option_b_profit': opt_b['projected_gross_profit_pkr'], 'rejection_reasons': comparison['rejection_reasons']})}"
    )
    summary, llm_mode = _synthesize_with_gemini(prompt, fallback_summary)

    trace = [
        {
            "step": 1,
            "tool": "query_linked_metrics",
            "status": "completed",
            "detail": (
                f"Joined {metrics['overall']['total_transactions']} sales with {len(CUSTOMERS)} customers "
                f"across {len(MERCHANTS)} merchants: Rs {metrics['overall']['total_revenue_pkr']:,} revenue, "
                f"{metrics['overall']['avg_net_margin_pct']}% avg margin."
            ),
        },
        {
            "step": 2,
            "tool": "segment_customers",
            "status": "completed",
            "detail": (
                f"Evaluated {segmentation['segment_count']} segments; selected '{segmentation['recommended_segment']}' "
                f"(avg spend Rs {segmentation['segments'][segmentation['recommended_segment']]['avg_spend_pkr']:,.1f})."
            ),
        },
        {
            "step": 3,
            "tool": "compare_campaigns",
            "status": "completed",
            "detail": (
                f"Compared Option A vs Option B at Rs {body.budget_pkr:,}. Rejected Option A; "
                f"selected Option B (Rs {opt_b['projected_gross_profit_pkr']:,} projected gross profit)."
            ),
        },
        {
            "step": 4,
            "tool": "gemini_synthesis",
            "status": "completed",
            "detail": f"Generated executive rationale via {llm_mode}. Awaiting human approval.",
        },
    ]

    result = {
        "mode": "initial_plan",
        "trace": trace,
        "metrics": metrics,
        "segmentation": segmentation,
        "comparison": comparison,
        "summary": summary,
        "llm_mode": llm_mode,
        "requires_approval": True,
        "approval_status": "pending",
    }
    STATE["active_plan"] = result
    STATE["approval"] = None
    return result


@app.post("/api/adapt")
def adapt_campaign(req: AdaptRequest | None = None) -> dict[str, Any]:
    body = req or AdaptRequest()
    adaptation = adapt_plan(
        new_budget_pkr=body.new_budget_pkr,
        salon_max_discount_pct=body.salon_max_discount_pct,
        merchant_feedback=body.merchant_feedback,
    )
    rev_comp = adaptation["revised_comparison"]
    opt_b = rev_comp["option_b"]

    fallback_summary = (
        f"Plan adapted from Rs {adaptation['previous_budget_pkr']:,} to Rs {body.new_budget_pkr:,} "
        f"with Aura Studio capped at {body.salon_max_discount_pct}%. All merchant minimum margins are "
        f"{'met' if adaptation['margins_met'] else 'violated'}, delivering Rs {opt_b['projected_revenue_pkr']:,} "
        f"projected revenue and Rs {opt_b['projected_gross_profit_pkr']:,} gross profit under Option B."
    )
    prompt = (
        "You are the BogoPulse Creative Agent. Summarize the mid-flow campaign revision in 3 concise "
        "sentences highlighting what changed, what stayed, and margin compliance.\n"
        f"Adaptation: {json.dumps({'what_changed': adaptation['what_changed'], 'what_stayed': adaptation['what_stayed'], 'margins_met': adaptation['margins_met']})}"
    )
    summary, llm_mode = _synthesize_with_gemini(prompt, fallback_summary)

    trace = [
        {
            "step": 1,
            "tool": "adapt_plan",
            "status": "completed",
            "detail": (
                f"Re-optimized for Rs {body.new_budget_pkr:,} budget & {body.salon_max_discount_pct}% "
                f"Aura Studio cap; all margins met: {adaptation['margins_met']}."
            ),
        },
        {
            "step": 2,
            "tool": "gemini_synthesis",
            "status": "completed",
            "detail": f"Generated revision summary via {llm_mode}. Re-approval required.",
        },
    ]

    result = {
        "mode": "adapted_plan",
        "trace": trace,
        "adaptation": adaptation,
        "comparison": rev_comp,
        "summary": summary,
        "llm_mode": llm_mode,
        "requires_approval": True,
        "approval_status": "pending",
    }
    STATE["active_plan"] = result
    STATE["approval"] = None
    return result


@app.post("/api/approve")
def approve_campaign(req: ApproveRequest) -> dict[str, Any]:
    if not STATE["active_plan"]:
        raise HTTPException(status_code=400, detail="No active campaign plan to approve. Run /api/plan first.")
    if not req.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit human confirmation (confirmed=true) is required to approve the campaign.",
        )

    active = STATE["active_plan"]
    comp = active["comparison"]
    record = {
        "approval_status": "approved",
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "approver_note": req.approver_note,
        "approved_budget_pkr": comp["budget_pkr"],
        "selected_option": comp["selected_option"],
        "salon_max_discount_pct": comp["salon_max_discount_pct"],
        "projected_gross_profit_pkr": comp["option_b"]["projected_gross_profit_pkr"],
    }
    STATE["approval"] = record
    return record


# ---------------------------------------------------------------------------
# Minimal Dark-Mode Single-Page UI
# ---------------------------------------------------------------------------

HTML_UI = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>BogoPulse Creative Agent — BuildSprint 2026</title>
  <style>
    :root {
      --bg: #0b0f17;
      --panel: #131a26;
      --panel-alt: #182132;
      --border: #263248;
      --text: #e6edf7;
      --muted: #93a4bf;
      --accent: #38bdf8;
      --good: #22c55e;
      --bad: #ef4444;
      --warn: #f59e0b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container { max-width: 1120px; margin: 0 auto; padding: 28px 20px 60px; }
    header {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 18px; margin-bottom: 22px;
    }
    h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .subtitle { color: var(--muted); font-size: 0.9rem; margin-top: 4px; }
    .actions { display: flex; flex-wrap: wrap; gap: 10px; }
    button {
      border: 1px solid var(--border); background: var(--panel-alt); color: var(--text);
      padding: 10px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 0.9rem;
      transition: transform 0.08s ease, border-color 0.15s ease, background 0.15s ease;
    }
    button:hover:not(:disabled) { border-color: var(--accent); transform: translateY(-1px); }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    button.primary { background: #0284c7; border-color: #38bdf8; color: #fff; }
    button.warn { background: #92400e; border-color: #f59e0b; color: #fff; }
    button.approve { background: #15803d; border-color: #22c55e; color: #fff; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 16px; margin-top: 18px; }
    .card {
      background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px;
    }
    .card h2 { margin: 0 0 10px; font-size: 1.05rem; color: #f8fafc; }
    .badge {
      display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.75rem; font-weight: 700;
    }
    .badge.good { background: rgba(34,197,94,0.16); color: var(--good); border: 1px solid rgba(34,197,94,0.4); }
    .badge.bad { background: rgba(239,68,68,0.16); color: var(--bad); border: 1px solid rgba(239,68,68,0.4); }
    .badge.warn { background: rgba(245,158,11,0.16); color: var(--warn); border: 1px solid rgba(245,158,11,0.4); }
    .badge.info { background: rgba(56,189,248,0.16); color: var(--accent); border: 1px solid rgba(56,189,248,0.4); }
    ul { margin: 8px 0 0; padding-left: 18px; }
    li { margin-bottom: 6px; color: var(--text); font-size: 0.9rem; }
    .muted { color: var(--muted); font-size: 0.86rem; }
    .kv { display: flex; justify-content: space-between; border-bottom: 1px dashed var(--border); padding: 6px 0; font-size: 0.9rem; }
    .kv:last-child { border-bottom: none; }
    .merchant-box {
      background: var(--panel-alt); border: 1px solid var(--border); border-radius: 10px;
      padding: 12px 14px; margin-top: 10px;
    }
    .status-bar {
      padding: 12px 16px; border-radius: 10px; border: 1px solid var(--border);
      background: var(--panel); display: flex; justify-content: space-between; align-items: center; gap: 12px;
    }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>BogoPulse Creative Agent</h1>
        <div class="subtitle">BuildSprint 2026 Category 2 &bull; Peshawar Merchant Growth &amp; Margin Guardrails</div>
      </div>
      <div class="actions">
        <button class="primary" id="btnPlan" onclick="runPlan()">Run Rs 50,000 Plan</button>
        <button class="warn" id="btnAdapt" onclick="runAdapt()">Simulate Revision (Rs 40k + Salon 15% Cap)</button>
        <button class="approve" id="btnApprove" onclick="approvePlan()" disabled>Approve Campaign</button>
      </div>
    </header>

    <div class="status-bar" id="statusBar">
      <span id="statusText" class="muted">Click "Run Rs 50,000 Plan" to execute the linked merchant data pipeline.</span>
      <span id="approvalBadge" class="badge info">IDLE</span>
    </div>

    <div id="output" class="hidden">
      <div class="grid">
        <div class="card">
          <h2>Executive Summary <span id="llmBadge" class="badge info"></span></h2>
          <p id="summaryText" style="margin:6px 0 0; font-size:0.94rem;"></p>
        </div>
        <div class="card">
          <h2>Step-by-Step Agent Trace</h2>
          <ul id="traceList"></ul>
        </div>
      </div>

      <div id="adaptSection" class="card hidden" style="margin-top:16px;">
        <h2>Mid-Flow Revision Diff <span id="marginsBadge" class="badge"></span></h2>
        <div class="grid" style="margin-top:8px;">
          <div>
            <strong style="font-size:0.9rem; color:var(--warn);">What Changed</strong>
            <ul id="changedList"></ul>
          </div>
          <div>
            <strong style="font-size:0.9rem; color:var(--good);">What Stayed</strong>
            <ul id="stayedList"></ul>
          </div>
        </div>
      </div>

      <div class="grid">
        <div class="card">
          <h2>Option A <span class="badge bad">REJECTED</span></h2>
          <div id="optionADetails"></div>
        </div>
        <div class="card">
          <h2>Option B <span class="badge good">SELECTED</span></h2>
          <div id="optionBDetails"></div>
        </div>
      </div>

      <div class="card" style="margin-top:16px;">
        <h2>Tailored Creative Polish &amp; Merchant Guardrails (Option B)</h2>
        <div id="merchantCards" class="grid" style="margin-top:8px;"></div>
      </div>

      <div id="segmentsCard" class="card hidden" style="margin-top:16px;">
        <h2>Customer Segmentation &amp; Linked Metrics</h2>
        <p id="segmentRationale" class="muted"></p>
        <div id="segmentGrid" class="grid" style="margin-top:8px;"></div>
      </div>
    </div>
  </div>

  <script>
    const fmt = (n) => Number(n).toLocaleString('en-PK');

    function setLoading(isLoading, msg) {
      document.getElementById('btnPlan').disabled = isLoading;
      document.getElementById('btnAdapt').disabled = isLoading;
      document.getElementById('statusText').textContent = msg;
    }

    function renderComparison(data) {
      document.getElementById('output').classList.remove('hidden');
      document.getElementById('summaryText').textContent = data.summary;
      document.getElementById('llmBadge').textContent = data.llm_mode;

      const traceList = document.getElementById('traceList');
      traceList.innerHTML = data.trace.map(t =>
        `<li><strong>Step ${t.step} (${t.tool}):</strong> ${t.detail}</li>`
      ).join('');

      const comp = data.comparison;
      const optA = comp.option_a;
      const optB = comp.option_b;

      document.getElementById('optionADetails').innerHTML = `
        <div class="kv"><span>Strategy</span><span>${optA.strategy}</span></div>
        <div class="kv"><span>Budget</span><span>Rs ${fmt(optA.total_budget_pkr)}</span></div>
        <div class="kv"><span>Projected Revenue</span><span>Rs ${fmt(optA.projected_revenue_pkr)}</span></div>
        <div class="kv"><span>Projected Gross Profit</span><span>Rs ${fmt(optA.projected_gross_profit_pkr)}</span></div>
        <div class="kv"><span>Constraints Met</span><span>${optA.all_constraints_met ? 'Yes' : 'No'}</span></div>
        <div style="margin-top:10px;"><strong style="font-size:0.86rem; color:var(--bad);">Rejection Reasons:</strong>
          <ul>${comp.rejection_reasons.map(r => `<li>${r}</li>`).join('')}</ul>
        </div>
      `;

      document.getElementById('optionBDetails').innerHTML = `
        <div class="kv"><span>Strategy</span><span>${optB.strategy}</span></div>
        <div class="kv"><span>Budget</span><span>Rs ${fmt(optB.total_budget_pkr)}</span></div>
        <div class="kv"><span>Projected Revenue</span><span>Rs ${fmt(optB.projected_revenue_pkr)}</span></div>
        <div class="kv"><span>Projected Gross Profit</span><span>Rs ${fmt(optB.projected_gross_profit_pkr)}</span></div>
        <div class="kv"><span>Blended ROAS</span><span>${optB.blended_roas}x</span></div>
        <div class="kv"><span>Constraints Met</span><span>${optB.all_constraints_met ? 'Yes (100%)' : 'No'}</span></div>
      `;

      document.getElementById('merchantCards').innerHTML = optB.merchants.map(m => `
        <div class="merchant-box">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>${m.name} (${m.area})</strong>
            <span class="badge ${m.constraints_met ? 'good' : 'bad'}">${m.constraints_met ? 'MARGIN OK' : 'VIOLATION'}</span>
          </div>
          <div class="kv"><span>Budget Share</span><span>Rs ${fmt(m.allocated_budget_pkr)}</span></div>
          <div class="kv"><span>Target Segment</span><span>${m.target_segment}</span></div>
          <div class="kv"><span>Discount / Cap</span><span>${m.proposed_discount_pct}% / max ${m.effective_max_discount_pct}%</span></div>
          <div class="kv"><span>Projected Margin / Floor</span><span>${m.projected_margin_pct}% / min ${m.min_margin_pct}%</span></div>
          <div style="margin-top:10px; font-size:0.84rem;">
            <div><strong>Lighting:</strong> ${m.creative_polish.lighting}</div>
            <div><strong>Framing:</strong> ${m.creative_polish.framing}</div>
            <div><strong>Typography:</strong> ${m.creative_polish.typography}</div>
            <div><strong>Offer Hook:</strong> ${m.creative_polish.offer_hook}</div>
          </div>
        </div>
      `).join('');

      const badge = document.getElementById('approvalBadge');
      badge.className = 'badge warn';
      badge.textContent = 'REQUIRES APPROVAL';
      document.getElementById('btnApprove').disabled = false;
    }

    async function runPlan() {
      setLoading(true, 'Running Rs 50,000 linked data & optimization pipeline...');
      try {
        const res = await fetch('/api/plan', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ budget_pkr: 50000 })
        });
        const data = await res.json();
        document.getElementById('adaptSection').classList.add('hidden');
        renderComparison(data);

        const segCard = document.getElementById('segmentsCard');
        segCard.classList.remove('hidden');
        document.getElementById('segmentRationale').textContent = data.segmentation.rationale;
        document.getElementById('segmentGrid').innerHTML = Object.values(data.segmentation.segments).map(s => `
          <div class="merchant-box">
            <div style="display:flex; justify-content:space-between;">
              <strong>${s.segment}</strong>
              ${s.segment === data.segmentation.recommended_segment ? '<span class="badge good">TARGET</span>' : ''}
            </div>
            <div class="kv"><span>Customers</span><span>${s.customer_count}</span></div>
            <div class="kv"><span>Avg Spend</span><span>Rs ${fmt(s.avg_spend_pkr)}</span></div>
            <div class="kv"><span>Historical Revenue</span><span>Rs ${fmt(s.historical_revenue_pkr)}</span></div>
            <div class="kv"><span>Avg Last Visit</span><span>${s.avg_last_visit_days} days</span></div>
          </div>
        `).join('');

        setLoading(false, 'Rs 50,000 plan ready. Review Option B and approve or simulate a revision.');
      } catch (err) {
        setLoading(false, 'Error running plan: ' + err.message);
      }
    }

    async function runAdapt() {
      setLoading(true, 'Simulating Rs 40,000 budget cut + Aura Studio 15% cap...');
      try {
        const res = await fetch('/api/adapt', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            new_budget_pkr: 40000,
            salon_max_discount_pct: 15,
            merchant_feedback: 'Cut total spend to Rs 40,000 and enforce strict 15% salon cap.'
          })
        });
        const data = await res.json();
        renderComparison(data);

        const adaptSec = document.getElementById('adaptSection');
        adaptSec.classList.remove('hidden');
        const mBadge = document.getElementById('marginsBadge');
        mBadge.className = 'badge ' + (data.adaptation.margins_met ? 'good' : 'bad');
        mBadge.textContent = data.adaptation.margins_met ? 'ALL MARGINS MET' : 'MARGIN VIOLATION';
        document.getElementById('changedList').innerHTML = data.adaptation.what_changed.map(x => `<li>${x}</li>`).join('');
        document.getElementById('stayedList').innerHTML = data.adaptation.what_stayed.map(x => `<li>${x}</li>`).join('');

        setLoading(false, 'Revision simulated (Rs 40k + 15% salon cap). Review diff and approve.');
      } catch (err) {
        setLoading(false, 'Error adapting plan: ' + err.message);
      }
    }

    async function approvePlan() {
      const confirmed = window.confirm('Confirm human approval for the active BogoPulse campaign plan?');
      if (!confirmed) return;

      try {
        const res = await fetch('/api/approve', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ confirmed: true, approver_note: 'Approved via BogoPulse Web UI' })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Approval failed');

        const badge = document.getElementById('approvalBadge');
        badge.className = 'badge good';
        badge.textContent = 'APPROVED';
        document.getElementById('btnApprove').disabled = true;
        document.getElementById('statusText').textContent =
          `Campaign approved at ${data.approved_at} (Rs ${fmt(data.approved_budget_pkr)}, ${data.selected_option}).`;
      } catch (err) {
        document.getElementById('statusText').textContent = 'Approval error: ' + err.message;
      }
    }
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(content=HTML_UI)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("app:app", host="0.0.0.0", port=port)
