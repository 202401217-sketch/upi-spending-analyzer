import csv
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import analyzer  # noqa: E402

RULES = analyzer.load_rules()
HEADER = "Date,Narration,Withdrawal Amt.,Deposit Amt.,Closing Balance\n"


def load(text, name="s.csv"):
    return analyzer.load_statement(text.encode(), name)


def test_finds_the_table_below_bank_details_and_ignores_the_footer():
    t = load("My Bank\n\n" + HEADER +
             '01/07/26,UPI-SWIGGY-x,"1,250.50",,100\n,Total,1250.50,,\n')
    assert len(t) == 1
    assert t.loc[0, "paid"] == 1250.50
    assert t.loc[0, "date"] == pd.Timestamp(2026, 7, 1)


def test_dates_are_day_first_in_every_format():
    dates = ["03/07/26", "03/07/2026", "03-07-2026", "2026-07-03", "03 Jul 2026", "03-Jul-26"]
    t = load(HEADER + "".join(f"{d},X,1,,1\n" for d in dates))
    assert len(t) == len(dates)
    assert (t["date"] == pd.Timestamp(2026, 7, 3)).all()


def test_unreadable_dates_are_counted_not_hidden():
    t = load(HEADER + "01/07/26,A,10,,90\nsoon,B,20,,70\n")
    assert len(t) == 1 and t.attrs["skipped"] == 1


def test_single_amount_column_with_debit_credit():
    t = load("Txn Date,Description,Amount,Dr/Cr\n01/07/2026,A,50.00,DR\n02/07/2026,B,70,CR\n")
    assert list(t["paid"]) == [50, 0] and list(t["received"]) == [0, 70]


def test_excel_statement():
    buffer = io.BytesIO()
    pd.DataFrame([["Bank", None, None, None], ["Date", "Narration", "Debit", "Credit"],
                  [pd.Timestamp(2026, 7, 3), "UPI-ZOMATO-x", 250.5, None]]
                 ).to_excel(buffer, index=False, header=False)
    t = analyzer.load_statement(buffer.getvalue(), "s.xlsx")
    assert t.loc[0, "paid"] == 250.5 and t.loc[0, "date"] == pd.Timestamp(2026, 7, 3)


@pytest.mark.parametrize("text,name", [("a,b\n1,2\n", "s.csv"), ("", "s.csv"),
                                        (HEADER, "s.csv"), ("x", "s.pdf"), ("x", "s.xlsx")])
def test_bad_files_give_a_clear_error(text, name):
    with pytest.raises(analyzer.StatementError):
        load(text, name)


@pytest.mark.parametrize("narration,payee", [
    ("UPI-SWIGGY-swiggy@bank-TEST-123-PAY", "SWIGGY"),
    ("UPI/DR/412345678901/ZOMATO/ICIC/x", "ZOMATO"),
    ("TO TRANSFER-UPI/DR/4123/Uber India/HDFC", "UBER INDIA"),
    ("UPI/412345678901/Payment/x", "PAYMENT"),
    ("ATM  WDL 123", "ATM WDL 123"),
])
def test_extract_payee(narration, payee):
    assert analyzer.extract_payee(narration) == payee


@pytest.mark.parametrize("payee,category", [
    ("SWIGGY", "Food delivery"), ("SWIGGY INSTAMART", "Groceries"),
    ("AMAZON PRIME", "Subscriptions"), ("AMAZON PAY", "Shopping"),
    ("COCA COLA", analyzer.OTHER), ("RAHUL TESTUSER", analyzer.OTHER),
])
def test_categories(payee, category):
    assert analyzer.categorize(payee, RULES) == category


def test_refund_lowers_spending_but_salary_does_not():
    d = analyzer.analyze(load(HEADER + "01/07/26,UPI-MYNTRA-x-PAY,1000,,0\n"
                              "02/07/26,UPI-MYNTRA-x-REFUND,,400,400\n"
                              "03/07/26,UPI-DAD-x-PAY,,5000,5400\n"), RULES)
    assert d["spend"].sum() == 600 and d["income"].sum() == 5000


def test_balance_check_both_orders_and_missing_row():
    rows = ["01/07/26,A,10,,90\n", "02/07/26,B,20,,70\n", "03/07/26,C,,30,100\n"]
    assert analyzer.count_balance_gaps(load(HEADER + "".join(rows))) == 0
    assert analyzer.count_balance_gaps(load(HEADER + "".join(rows[::-1]))) == 0
    assert analyzer.count_balance_gaps(load(HEADER + rows[0] + rows[2])) == 1


def test_months_and_days_without_spending_count_as_zero():
    d = analyzer.analyze(load(HEADER + "01/07/26,A,70,,0\n30/09/26,B,30,,0\n"), RULES)
    assert list(analyzer.monthly_spend(d)) == [70, 0, 30]
    # 1 Jul to 30 Sep 2026 has 92 days: 66 weekdays and 26 weekend days.
    average = analyzer.daily_average(analyzer.daily_spend(d))
    assert average["weekday"] == pytest.approx(100 / 66) and average["weekend"] == 0


def test_recurring_ignores_changing_amounts():
    rows = "".join(f"05/0{m}/26,UPI-SPOTIFY-x,119,,0\n06/0{m}/26,UPI-CANTEEN-x,{m * 20},,0\n"
                   for m in (7, 8, 9))
    found = analyzer.recurring_payments(analyzer.analyze(load(HEADER + rows), RULES))
    assert list(found["payee"]) == ["SPOTIFY"] and found.loc[0, "months"] == 3


def test_sample_totals_match_a_plain_count():
    """Add the sample up again without pandas and compare."""
    path = ROOT / "data" / "sample_statement.csv"
    rows = [r for r in csv.reader(path.open(encoding="utf-8")) if len(r) == 6][1:]
    paid = sum(float(r[3] or 0) for r in rows)
    refunds = sum(float(r[4] or 0) for r in rows if r[1].endswith("REFUND"))
    t = analyzer.load_statement(path.read_bytes(), path.name)
    d = analyzer.analyze(t)
    assert len(d) == len(rows)
    assert d["spend"].sum() == pytest.approx(paid - refunds)
    assert analyzer.spend_by(d, "category").sum() == pytest.approx(paid - refunds)
    assert analyzer.monthly_spend(d).sum() == pytest.approx(paid - refunds)
    assert analyzer.count_balance_gaps(t) == 0


def test_weekday_averages_use_every_day_in_the_period():
    d = analyzer.analyze(load(HEADER + "06/07/26,A,70,,0\n"), RULES)  # a Monday
    per_day = analyzer.daily_spend(d, pd.Timestamp(2026, 7, 1), pd.Timestamp(2026, 7, 14))
    week = analyzer.weekday_averages(per_day)
    assert len(per_day) == 14 and week["Mon"] == 35 and week.drop("Mon").sum() == 0
