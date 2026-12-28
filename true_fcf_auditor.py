#!/usr/bin/env python3
"""
sec-true-fcf-auditor — Zero-dependency SEC EDGAR XBRL True Free Cash Flow (ex-SBC) & Reverse DCF CLI.

Fetches audited US-GAAP 10-K / 10-Q cash flow tags directly from SEC EDGAR (data.sec.gov)
and computes:
  - TTM Operating Cash Flow (OCF)
  - TTM Capital Expenditures (CapEx)
  - Headline Free Cash Flow (OCF - CapEx)
  - TTM Stock-Based Compensation (SBC) & SBC Drag (% of FCF)
  - SBC-Adjusted True Free Cash Flow (Headline FCF - SBC)
  - Optional 10-Year Reverse DCF Implied Growth Rate (Headline vs. True FCF)

Live browser calculators & 45-stock SEC Buy Strike Zone screener:
  https://movo.market/tools/true-fcf-calculator
  https://movo.market/tools/reverse-dcf-calculator
  https://movo.market/value

License: MIT
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import sys
import urllib.request
from typing import Any, Optional

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

OCF_TAGS = [
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
]
CAPEX_TAGS = [
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
    "PaymentsForCapitalImprovements",
]
SBC_TAGS = [
    "ShareBasedCompensation",
    "AllocatedShareBasedCompensationExpense",
    "StockOptionPlanExpense",
]
REV_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
]


def _sec_get_json(url: str, user_agent: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def lookup_cik(ticker: str, user_agent: str) -> tuple[int, str]:
    target = ticker.strip().upper().replace(".", "-")
    data = _sec_get_json(SEC_TICKERS_URL, user_agent)
    for item in data.values():
        sym = str(item.get("ticker", "")).upper().replace(".", "-")
        if sym == target:
            return int(item["cik_str"]), str(item.get("title") or target)
    raise ValueError(f"Ticker '{ticker}' not found in SEC EDGAR company_tickers.json")


def _duration_days(start: str, end: str) -> int:
    try:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days
    except Exception:
        return 0


def _extract_ttm_usd(us_gaap: dict[str, Any], candidate_tags: list[str]) -> Optional[tuple[float, str, str]]:
    """
    Return (ttm_usd, latest_end_date, matched_tag) from SEC XBRL facts.
    Evaluates all candidate tags and picks the freshest filing period (preferring 4 discrete ~90d quarters,
    falling back to latest ~365d annual 10-K).
    """
    best: Optional[tuple[float, str, str]] = None
    for tag in candidate_tags:
        node = us_gaap.get(tag)
        if not node:
            continue
        entries = (node.get("units") or {}).get("USD") or []
        quarterly: dict[str, tuple[str, float]] = {}
        annual: dict[str, tuple[str, float]] = {}
        for row in entries:
            form = str(row.get("form") or "")
            if form not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            start, end, val = row.get("start"), row.get("end"), row.get("val")
            filed = str(row.get("filed") or "")
            if not start or not end or not isinstance(val, (int, float)):
                continue
            days = _duration_days(start, end)
            if 75 <= days <= 105:
                prev = quarterly.get(end)
                if not prev or filed >= prev[0]:
                    quarterly[end] = (filed, float(val))
            elif 340 <= days <= 385:
                prev = annual.get(end)
                if not prev or filed >= prev[0]:
                    annual[end] = (filed, float(val))

        cand: Optional[tuple[float, str, str]] = None
        if len(quarterly) >= 4:
            latest_4 = sorted(quarterly.keys(), reverse=True)[:4]
            if _duration_days(latest_4[-1], latest_4[0]) <= 310:
                cand = (sum(quarterly[k][1] for k in latest_4), latest_4[0], tag)
        if annual:
            latest_yr = max(annual.keys())
            ann_cand = (annual[latest_yr][1], latest_yr, tag)
            if cand is None or ann_cand[1] > cand[1]:
                cand = ann_cand

        if cand and (best is None or cand[1] > best[1]):
            best = cand
    return best


def solve_reverse_dcf_cagr(
    ev_b: float,
    fcf0_b: float,
    wacc: float = 0.095,
    terminal_g: float = 0.03,
    years: int = 10,
) -> Optional[float]:
    """Solve 10-year FCF CAGR (%) implied by Enterprise Value, WACC, and terminal growth."""
    if ev_b <= 0 or fcf0_b <= 0 or wacc <= terminal_g + 0.005:
        return None

    def pv(g: float) -> float:
        total = 0.0
        fcf = fcf0_b
        for t in range(1, years + 1):
            fcf *= 1.0 + g
            total += fcf / ((1.0 + wacc) ** t)
        tv = (fcf * (1.0 + terminal_g)) / (wacc - terminal_g)
        total += tv / ((1.0 + wacc) ** years)
        return total

    lo, hi = -0.35, 0.85
    if pv(lo) > ev_b or pv(hi) < ev_b:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if pv(mid) < ev_b:
            lo = mid
        else:
            hi = mid
    return ((lo + hi) / 2.0) * 100.0


def audit_ticker(
    ticker: str,
    user_agent: str,
    ev_b: Optional[float] = None,
    wacc_pct: float = 9.5,
    term_g_pct: float = 3.0,
) -> dict[str, Any]:
    cik, company_name = lookup_cik(ticker, user_agent)
    facts = _sec_get_json(SEC_FACTS_URL.format(cik=cik), user_agent)
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}

    ocf_res = _extract_ttm_usd(us_gaap, OCF_TAGS)
    capex_res = _extract_ttm_usd(us_gaap, CAPEX_TAGS)
    sbc_res = _extract_ttm_usd(us_gaap, SBC_TAGS)
    rev_res = _extract_ttm_usd(us_gaap, REV_TAGS)

    if not ocf_res or not capex_res:
        raise ValueError(f"Incomplete SEC XBRL cash flow tags for {ticker} (CIK {cik})")

    ocf_b = ocf_res[0] / 1e9
    capex_b = abs(capex_res[0]) / 1e9
    sbc_b = abs(sbc_res[0]) / 1e9 if sbc_res else 0.0
    rev_b = (rev_res[0] / 1e9) if rev_res else None

    headline_fcf_b = ocf_b - capex_b
    true_fcf_b = headline_fcf_b - sbc_b
    sbc_drag_pct = (sbc_b / headline_fcf_b * 100.0) if headline_fcf_b > 0 else None
    sbc_rev_pct = (sbc_b / rev_b * 100.0) if (rev_b and rev_b > 0) else None

    out: dict[str, Any] = {
        "ticker": ticker.upper(),
        "company": company_name,
        "cik": f"{cik:010d}",
        "as_of_period_end": ocf_res[1],
        "ocf_ttm_b": round(ocf_b, 3),
        "capex_ttm_b": round(capex_b, 3),
        "headline_fcf_b": round(headline_fcf_b, 3),
        "sbc_ttm_b": round(sbc_b, 3),
        "true_fcf_ex_sbc_b": round(true_fcf_b, 3),
        "sbc_drag_pct_of_fcf": round(sbc_drag_pct, 2) if sbc_drag_pct is not None else None,
        "sbc_pct_of_rev": round(sbc_rev_pct, 2) if sbc_rev_pct is not None else None,
        "web_calculator": f"https://movo.market/tools/true-fcf-calculator?symbol={ticker.upper()}",
        "sec_memo": f"https://movo.market/value/{ticker.lower()}",
    }

    if ev_b and ev_b > 0:
        out["ev_b"] = round(ev_b, 2)
        out["ev_to_headline_fcf"] = round(ev_b / headline_fcf_b, 2) if headline_fcf_b > 0 else None
        out["ev_to_true_fcf"] = round(ev_b / true_fcf_b, 2) if true_fcf_b > 0 else None
        imp_head = solve_reverse_dcf_cagr(ev_b, headline_fcf_b, wacc_pct / 100.0, term_g_pct / 100.0)
        imp_true = solve_reverse_dcf_cagr(ev_b, true_fcf_b, wacc_pct / 100.0, term_g_pct / 100.0)
        out["implied_10y_cagr_headline_pct"] = round(imp_head, 2) if imp_head is not None else None
        out["implied_10y_cagr_true_fcf_pct"] = round(imp_true, 2) if imp_true is not None else None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit US stock Headline FCF vs. SBC-Adjusted True FCF directly from SEC EDGAR XBRL."
    )
    parser.add_argument("tickers", nargs="+", help="One or more US tickers (e.g. NVDA MSFT META ADBE)")
    parser.add_argument(
        "--user-agent",
        default="MovoMarketResearch/1.0 (https://movo.market)",
        help="SEC EDGAR compliant User-Agent string (include name + contact/URL)",
    )
    parser.add_argument("--ev", type=float, default=None, help="Optional Enterprise Value ($B) for Reverse DCF")
    parser.add_argument("--wacc", type=float, default=9.5, help="WACC %% for Reverse DCF (default: 9.5)")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of table")
    args = parser.parse_args()

    results: list[dict[str, Any]] = []
    for t in args.tickers:
        try:
            results.append(audit_ticker(t, args.user_agent, ev_b=args.ev, wacc_pct=args.wacc))
        except Exception as exc:
            print(f"[ERROR] {t.upper()}: {exc}", file=sys.stderr)

    if args.json:
        print(json.dumps(results, indent=2))
        return 0

    if not results:
        return 1

    print(
        f"{'TICKER':<7} {'END DATE':<11} {'OCF($B)':>8} {'CAPEX':>8} "
        f"{'HEAD FCF':>9} {'SBC($B)':>8} {'TRUE FCF':>9} {'SBC DRAG':>9}"
    )
    print("-" * 77)
    for r in results:
        drag = f"{r['sbc_drag_pct_of_fcf']:.1f}%" if r["sbc_drag_pct_of_fcf"] is not None else "N/M"
        print(
            f"{r['ticker']:<7} {r['as_of_period_end']:<11} {r['ocf_ttm_b']:>8.2f} {r['capex_ttm_b']:>8.2f} "
            f"{r['headline_fcf_b']:>9.2f} {r['sbc_ttm_b']:>8.2f} {r['true_fcf_ex_sbc_b']:>9.2f} {drag:>9}"
        )
        if "ev_b" in r:
            h_g = f"{r['implied_10y_cagr_headline_pct']:.1f}%" if r["implied_10y_cagr_headline_pct"] is not None else "N/M"
            t_g = f"{r['implied_10y_cagr_true_fcf_pct']:.1f}%" if r["implied_10y_cagr_true_fcf_pct"] is not None else "N/M"
            print(
                f"   -> Reverse DCF (EV ${r['ev_b']:.1f}B, WACC {args.wacc:.1f}%): "
                f"Headline Implied CAGR = {h_g} | True FCF (ex-SBC) Implied CAGR = {t_g}"
            )
    print("\nInteractive browser calculators & 45-stock Buy Strike Zones: https://movo.market/tools/true-fcf-calculator")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
