# Freight Invoice Audit (Python)

**Sample data, learning project.** All carriers, shipments and amounts are fictional.

## The question
Which carrier invoices should not be paid as billed, and how much money is at risk?

## The data
`data/generate_sample_data.py` creates three files with a fixed seed, so the results are the same on every run:

- `raw_invoices.csv`: 318 invoice rows from four carriers over three months, made messy on purpose: carrier names spelled several ways, three date formats, dollar signs and commas in amounts, lowercase lane codes, and resent invoices.
- `quotes.csv`: the contracted linehaul rate and fuel surcharge % for each carrier and lane.
- `approved_accessorials.csv`: accessorial charges (liftgate, detention, residential, inside delivery) approved before billing.

## What it does
1. **Cleans the invoices:** standardizes carrier names, lane codes and dates, and turns text amounts into numbers.
2. **Runs seven audit checks:**
   - Duplicate invoice: the same invoice number billed again
   - Duplicate shipment: one shipment billed under two invoice numbers
   - Linehaul over quote
   - Fuel surcharge over the contracted %
   - Accessorial with no approval on file
   - Accessorial above the approved amount
   - Invoice total that doesn't equal its line items
3. **Writes the results:** `reports/exceptions.csv` (one row per problem, ready to send back to the carrier), `reports/clean_invoices.csv`, and `reports/audit_summary.md`.

Differences of $1.00 or less are ignored as rounding.

## What I found

| Check | Count | Amount at risk |
|---|---:|---:|
| Duplicate invoice | 13 | $15,919.51 |
| Duplicate shipment | 5 | $4,405.48 |
| Linehaul over quote | 18 | $1,958.92 |
| Accessorial over approval | 11 | $1,150.00 |
| Unapproved accessorial | 10 | $900.00 |
| Fuel over contract | 22 | $707.18 |
| Total doesn't add up | 10 | $550.00 |

- 83 of 318 invoices (26.1%) had at least one problem.
- $25,591 was at risk, 6.7% of the $379,331 billed.
- Duplicates were the biggest dollar risk, because the whole invoice would be paid twice. Fuel overcharges happened most often, but each one was small.
- Carrier A had the most money at risk ($8,956). Carrier C had the most problems (27), but they were smaller.

## How I'd use this at work
- Run the audit before invoices go to payment, so duplicates are stopped instead of recovered later.
- Send each carrier its rows from `exceptions.csv` as a dispute list.
- Require accessorial approvals before pickup, since every unapproved charge has to be disputed after the fact.

## Run it
```bash
pip install -r requirements.txt
python data/generate_sample_data.py
python src/audit.py --data data --out reports
pytest
```

## Project layout
```
data/      sample data generator and the generated CSVs
src/       audit.py - cleaning, audit checks, summary
tests/     pytest tests for the cleaning and each audit check
reports/   exceptions, clean invoices, summary
```

## Tools
Python (pandas, pytest)

## Copyright
© 2026 Melanie Rivera. All rights reserved. Shared as a portfolio for viewing. Please don't copy, reuse or redistribute this work without permission.
