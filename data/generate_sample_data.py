"""Generate fictional, deliberately messy freight invoice data for the audit demo.

All carriers, shipments and amounts are made up. A fixed random seed makes the
output the same on every run.

Usage:
    python data/generate_sample_data.py
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parent

CARRIERS = {
    # clean name: messy spellings that appear on invoices
    "Bluewater Freight": ["Bluewater Freight", "BLUEWATER FREIGHT", "bluewater freight inc", " Bluewater Frt "],
    "Sunline Logistics": ["Sunline Logistics", "SUNLINE LOGISTICS LLC", "Sunline Logistics, LLC", "sunline"],
    "Gator Express": ["Gator Express", "GATOR EXPRESS", "Gator Exp.", "gator express inc"],
    "Palmetto Transport": ["Palmetto Transport", "PALMETTO TRANSPORT CO", "Palmetto Trans", "palmetto transport"],
}

LANES = {
    "ORL-ATL": 640.0,
    "ORL-MIA": 520.0,
    "ORL-CLT": 780.0,
    "ORL-DAL": 1450.0,
    "ORL-NSH": 910.0,
}

FUEL_PCT = {"Bluewater Freight": 0.28, "Sunline Logistics": 0.30, "Gator Express": 0.27, "Palmetto Transport": 0.29}
RATE_FACTOR = {"Bluewater Freight": 1.00, "Sunline Logistics": 1.04, "Gator Express": 0.97, "Palmetto Transport": 1.02}
ACCESSORIAL_TYPES = {"Liftgate": 75.0, "Detention": 150.0, "Residential": 95.0, "Inside delivery": 120.0}


def fmt_date(d: date, rng: random.Random) -> str:
    style = rng.choice(["iso", "us", "text"])
    if style == "iso":
        return d.isoformat()
    if style == "us":
        return d.strftime("%m/%d/%Y")
    return d.strftime("%b %d %Y")


def fmt_money(x: float, rng: random.Random) -> str:
    return rng.choice([f"{x:.2f}", f"${x:,.2f}", f"$ {x:,.2f}"])


def main() -> None:
    rng = random.Random(SEED)

    # Quotes: one contracted linehaul and fuel % per carrier and lane.
    quotes = []
    for carrier, factor in RATE_FACTOR.items():
        for lane, base in LANES.items():
            quotes.append({
                "carrier": carrier,
                "lane": lane,
                "quoted_linehaul": round(base * factor, 2),
                "quoted_fuel_pct": FUEL_PCT[carrier],
            })
    quote_lookup = {(q["carrier"], q["lane"]): q for q in quotes}

    invoices, approvals = [], []
    start = date(2026, 9, 1)
    for i in range(1, 301):
        carrier = rng.choice(list(CARRIERS))
        lane = rng.choice(list(LANES))
        q = quote_lookup[(carrier, lane)]
        ship_id = f"SH{10000 + i}"
        inv_no = f"INV-{carrier[:3].upper()}-{5000 + i}"
        ship_date = start + timedelta(days=rng.randint(0, 89))

        linehaul = q["quoted_linehaul"]
        fuel_pct = q["quoted_fuel_pct"]
        acc_type, acc_amt = "", 0.0

        if rng.random() < 0.35:
            acc_type = rng.choice(list(ACCESSORIAL_TYPES))
            acc_amt = ACCESSORIAL_TYPES[acc_type]
            approvals.append({"shipment_id": ship_id, "accessorial_type": acc_type, "approved_amount": acc_amt})

        # Injected billing problems (known rates so the audit has something to find).
        roll = rng.random()
        if roll < 0.08:
            linehaul = round(linehaul * rng.uniform(1.05, 1.18), 2)        # rate over quote
        elif roll < 0.13:
            fuel_pct = round(fuel_pct + rng.choice([0.03, 0.05]), 2)        # fuel over contract
        elif roll < 0.18 and not acc_type:
            acc_type = rng.choice(list(ACCESSORIAL_TYPES))                  # unapproved accessorial
            acc_amt = ACCESSORIAL_TYPES[acc_type]
        elif roll < 0.21 and acc_type:
            acc_amt = round(acc_amt * 2, 2)                                 # accessorial over approval

        fuel = round(linehaul * fuel_pct, 2)
        total = round(linehaul + fuel + acc_amt, 2)
        if rng.random() < 0.03:
            total = round(total + rng.choice([50.0, 100.0]), 2)             # math error on total

        row = {
            "invoice_number": inv_no,
            "shipment_id": ship_id,
            "carrier_name": rng.choice(CARRIERS[carrier]),
            "lane": lane if rng.random() > 0.1 else lane.lower(),
            "ship_date": fmt_date(ship_date, rng),
            "linehaul": fmt_money(linehaul, rng),
            "fuel_surcharge": fmt_money(fuel, rng),
            "accessorial_type": acc_type,
            "accessorial_amount": fmt_money(acc_amt, rng) if acc_amt else "",
            "invoice_total": fmt_money(total, rng),
        }
        invoices.append(row)

        if rng.random() < 0.04:
            invoices.append(dict(row))                                      # same invoice sent twice
        elif rng.random() < 0.02:
            dup = dict(row)
            dup["invoice_number"] = inv_no + "-R"                           # rebilled under a new number
            invoices.append(dup)

    rng.shuffle(invoices)

    def write(name: str, rows: list[dict]) -> None:
        with open(OUT / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    write("raw_invoices.csv", invoices)
    write("quotes.csv", quotes)
    write("approved_accessorials.csv", approvals)
    print(f"Wrote {len(invoices)} invoice rows, {len(quotes)} quotes, {len(approvals)} approvals")


if __name__ == "__main__":
    main()
