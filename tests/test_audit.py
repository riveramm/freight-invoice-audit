import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audit import clean_carrier, clean_date, clean_money, find_exceptions  # noqa: E402

QUOTES = pd.DataFrame([{"carrier": "Gator Express", "lane": "ORL-ATL",
                        "quoted_linehaul": 600.0, "quoted_fuel_pct": 0.25}])
APPROVALS = pd.DataFrame([{"shipment_id": "S1", "accessorial_type": "Liftgate", "approved_amount": 75.0}])


def invoice(**overrides):
    row = {"invoice_number": "I1", "shipment_id": "S1", "carrier": "Gator Express", "lane": "ORL-ATL",
           "ship_date": pd.Timestamp("2026-09-01"), "linehaul": 600.0, "fuel_surcharge": 150.0,
           "accessorial_type": "", "accessorial_amount": 0.0, "invoice_total": 750.0}
    row.update(overrides)
    return row


def checks(rows):
    return list(find_exceptions(pd.DataFrame(rows), QUOTES, APPROVALS)["check"])


# --- cleaning ---

@pytest.mark.parametrize("raw,expected", [("$ 1,234.50", 1234.5), ("640.00", 640.0), ("", 0.0), (None, 0.0)])
def test_clean_money(raw, expected):
    assert clean_money(raw) == expected


@pytest.mark.parametrize("raw", ["GATOR EXPRESS", "Gator Exp.", " gator express inc "])
def test_clean_carrier_variants(raw):
    assert clean_carrier(raw) == "Gator Express"


@pytest.mark.parametrize("raw", ["2026-09-01", "09/01/2026", "Sep 01 2026"])
def test_clean_date_formats(raw):
    assert clean_date(raw) == pd.Timestamp("2026-09-01")


# --- audit rules ---

def test_clean_invoice_has_no_exceptions():
    assert checks([invoice()]) == []


def test_linehaul_over_quote():
    assert "Linehaul over quote" in checks([invoice(linehaul=680.0, fuel_surcharge=170.0, invoice_total=850.0)])


def test_fuel_over_contract():
    assert "Fuel over contract" in checks([invoice(fuel_surcharge=180.0, invoice_total=780.0)])


def test_unapproved_accessorial():
    row = invoice(shipment_id="S2", accessorial_type="Detention", accessorial_amount=150.0, invoice_total=900.0)
    assert "Unapproved accessorial" in checks([row])


def test_accessorial_over_approval():
    row = invoice(accessorial_type="Liftgate", accessorial_amount=150.0, invoice_total=900.0)
    assert "Accessorial over approval" in checks([row])


def test_total_does_not_add_up():
    assert "Total doesn't add up" in checks([invoice(invoice_total=800.0)])


def test_duplicate_invoice_number():
    assert checks([invoice(), invoice()]) == ["Duplicate invoice"]


def test_same_shipment_billed_twice():
    assert checks([invoice(), invoice(invoice_number="I1-R")]) == ["Duplicate shipment"]


def test_small_rounding_difference_is_ignored():
    assert checks([invoice(invoice_total=750.40)]) == []
