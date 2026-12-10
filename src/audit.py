"""Freight invoice audit.

Cleans messy carrier invoices, then checks each one against the contracted
quote and the approved accessorials. Writes an exceptions file and a summary.

Usage:
    python src/audit.py --data data --out reports
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

# Amounts within this tolerance are treated as matching (rounding differences).
TOLERANCE = 1.00

# Messy carrier names mapped to one clean name. Matching is on a simplified key.
CARRIER_ALIASES = {
    "bluewater": "Bluewater Freight",
    "sunline": "Sunline Logistics",
    "gator": "Gator Express",
    "palmetto": "Palmetto Transport",
}


# ---------- cleaning ----------

def clean_money(value) -> float:
    """'$ 1,234.50' -> 1234.5; blank -> 0.0."""
    if pd.isna(value) or str(value).strip() == "":
        return 0.0
    return float(re.sub(r"[^0-9.\-]", "", str(value)))


def clean_carrier(name) -> str | None:
    key = re.sub(r"[^a-z]", " ", str(name).lower()).split()
    for word in key:
        if word in CARRIER_ALIASES:
            return CARRIER_ALIASES[word]
    return None


def clean_date(value) -> pd.Timestamp:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%b %d %Y"):
        try:
            return pd.to_datetime(str(value).strip(), format=fmt)
        except ValueError:
            continue
    return pd.NaT


def clean_invoices(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["carrier"] = df["carrier_name"].map(clean_carrier)
    df["lane"] = df["lane"].str.strip().str.upper()
    df["ship_date"] = df["ship_date"].map(clean_date)
    for col in ["linehaul", "fuel_surcharge", "accessorial_amount", "invoice_total"]:
        df[col] = df[col].map(clean_money)
    df["accessorial_type"] = df["accessorial_type"].fillna("").str.strip()
    return df.drop(columns=["carrier_name"])


# ---------- audit rules ----------

def find_exceptions(inv: pd.DataFrame, quotes: pd.DataFrame, approvals: pd.DataFrame) -> pd.DataFrame:
    """Return one row per problem found, with the amount at risk."""
    rows = []

    def add(r, check, detail, amount):
        rows.append({
            "invoice_number": r["invoice_number"], "shipment_id": r["shipment_id"],
            "carrier": r["carrier"], "lane": r["lane"], "check": check,
            "detail": detail, "amount_at_risk": round(amount, 2),
        })

    # 1. Duplicates: the same invoice number twice, or one shipment billed under two numbers.
    seen_inv = inv.duplicated("invoice_number", keep="first")
    for _, r in inv[seen_inv].iterrows():
        add(r, "Duplicate invoice", "Same invoice number billed again", r["invoice_total"])
    unique = inv[~seen_inv]
    rebilled = unique.duplicated("shipment_id", keep="first")
    for _, r in unique[rebilled].iterrows():
        add(r, "Duplicate shipment", "Shipment already billed under another invoice number", r["invoice_total"])
    checked = unique[~rebilled]

    merged = checked.merge(quotes, on=["carrier", "lane"], how="left")
    approved = approvals.set_index(["shipment_id", "accessorial_type"])["approved_amount"]

    for _, r in merged.iterrows():
        if pd.isna(r["quoted_linehaul"]):
            add(r, "No contract rate", "No quote on file for this carrier and lane", 0.0)
            continue

        # 2. Linehaul above the contracted rate.
        over = r["linehaul"] - r["quoted_linehaul"]
        if over > TOLERANCE:
            add(r, "Linehaul over quote", f"Billed {r['linehaul']:.2f} vs quoted {r['quoted_linehaul']:.2f}", over)

        # 3. Fuel surcharge above the contracted % of the billed linehaul.
        allowed_fuel = r["linehaul"] * r["quoted_fuel_pct"]
        fuel_over = r["fuel_surcharge"] - allowed_fuel
        if fuel_over > TOLERANCE:
            add(r, "Fuel over contract",
                f"Fuel {r['fuel_surcharge']:.2f} vs allowed {allowed_fuel:.2f} ({r['quoted_fuel_pct']:.0%})",
                fuel_over)

        # 4. Accessorials without approval, or above the approved amount.
        if r["accessorial_type"]:
            key = (r["shipment_id"], r["accessorial_type"])
            if key not in approved.index:
                add(r, "Unapproved accessorial", f"{r['accessorial_type']} with no approval on file",
                    r["accessorial_amount"])
            elif r["accessorial_amount"] - approved[key] > TOLERANCE:
                add(r, "Accessorial over approval",
                    f"{r['accessorial_type']} billed {r['accessorial_amount']:.2f} vs approved {approved[key]:.2f}",
                    r["accessorial_amount"] - approved[key])

        # 5. Invoice total does not add up.
        expected = r["linehaul"] + r["fuel_surcharge"] + r["accessorial_amount"]
        if abs(r["invoice_total"] - expected) > TOLERANCE:
            add(r, "Total doesn't add up", f"Total {r['invoice_total']:.2f} vs lines {expected:.2f}",
                r["invoice_total"] - expected)

    return pd.DataFrame(rows, columns=["invoice_number", "shipment_id", "carrier", "lane",
                                       "check", "detail", "amount_at_risk"])


# ---------- reporting ----------

def summary_markdown(inv: pd.DataFrame, exc: pd.DataFrame) -> str:
    billed = inv["invoice_total"].sum()
    at_risk = exc["amount_at_risk"].sum()
    flagged = exc["invoice_number"].nunique()
    lines = [
        "# Freight invoice audit summary", "",
        f"- Invoices reviewed: {len(inv):,}",
        f"- Total billed: ${billed:,.2f}",
        f"- Invoices with at least one problem: {flagged:,} ({flagged / len(inv):.1%})",
        f"- Amount at risk: ${at_risk:,.2f} ({at_risk / billed:.1%} of billed)", "",
        "## By check", "",
        "| Check | Count | Amount at risk |", "|---|---:|---:|",
    ]
    by_check = exc.groupby("check")["amount_at_risk"].agg(["count", "sum"]).sort_values("sum", ascending=False)
    for check, r in by_check.iterrows():
        lines.append(f"| {check} | {r['count']:,.0f} | ${r['sum']:,.2f} |")
    lines += ["", "## By carrier", "", "| Carrier | Count | Amount at risk |", "|---|---:|---:|"]
    by_carrier = exc.groupby("carrier")["amount_at_risk"].agg(["count", "sum"]).sort_values("sum", ascending=False)
    for carrier, r in by_carrier.iterrows():
        lines.append(f"| {carrier} | {r['count']:,.0f} | ${r['sum']:,.2f} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(args.data / "raw_invoices.csv", dtype=str)
    quotes = pd.read_csv(args.data / "quotes.csv")
    approvals = pd.read_csv(args.data / "approved_accessorials.csv")

    inv = clean_invoices(raw)
    unmatched = inv["carrier"].isna().sum() + inv["ship_date"].isna().sum()
    if unmatched:
        print(f"Warning: {unmatched} carrier names or dates could not be cleaned")

    exc = find_exceptions(inv, quotes, approvals)
    inv.to_csv(args.out / "clean_invoices.csv", index=False)
    exc.to_csv(args.out / "exceptions.csv", index=False)
    (args.out / "audit_summary.md").write_text(summary_markdown(inv, exc))
    print(f"{len(exc)} exceptions written to {args.out / 'exceptions.csv'}")


if __name__ == "__main__":
    main()
