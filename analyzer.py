"""Read a bank statement, clean it, and work out where the money went.

This file knows nothing about the dashboard, so it can be tested on its own.
"""
import csv
import io
import json
import re
from pathlib import Path

import pandas as pd

RULES_FILE = Path(__file__).parent / "categories.json"
OTHER = "Uncategorized"

# Banks name the same column differently. Names are compared in lower case with
# everything except letters removed, so "Withdrawal Amt." becomes "withdrawalamt".
COLUMN_NAMES = {
    "date": ["date", "txndate", "transactiondate", "trandate", "valuedate"],
    "narration": ["narration", "description", "particulars", "transactiondetails",
                  "transactionremarks", "details", "remarks"],
    "paid": ["withdrawalamt", "withdrawalamount", "withdrawal", "withdrawals",
             "withdrawalamtinr", "withdrawalamountinr", "debit", "debitamount", "dr"],
    "received": ["depositamt", "depositamount", "deposit", "deposits",
                 "depositamtinr", "depositamountinr", "credit", "creditamount", "cr"],
    "balance": ["closingbalance", "balance", "balanceinr", "runningbalance",
                "availablebalance", "balanceamt"],
    "amount": ["amount", "amountinr", "transactionamount"],
    "kind": ["type", "drcr", "crdr", "debitcredit", "transactiontype"],
}
DATE_FORMATS = ["%d/%m/%y", "%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d",
                "%Y-%m-%d %H:%M:%S", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %y"]


class StatementError(ValueError):
    """The file isn't a statement this program can read."""


# ---------- 1. Load ----------

def _read_grid(content, filename):
    """Return the raw file as a list of rows of text."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".xlsx":
        try:
            sheet = pd.read_excel(io.BytesIO(content), header=None, dtype=object)
        except Exception as error:
            raise StatementError("This Excel file couldn't be opened. If it has a "
                                 "password, remove it first.") from error
        return [["" if pd.isna(v) else str(v).strip() for v in row]
                for row in sheet.itertuples(index=False)]
    if suffix == ".csv":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252", errors="replace")
        return [[v.strip() for v in row] for row in csv.reader(io.StringIO(text))]
    raise StatementError("Please use a .csv or .xlsx statement.")


def _match_columns(row):
    """Map our column names to positions in this row, e.g. {"date": 0}."""
    cleaned = [re.sub(r"[^a-z]", "", str(cell).lower()) for cell in row]
    found = {}
    for ours, theirs in COLUMN_NAMES.items():
        for name in theirs:
            if name in cleaned:
                found[ours] = cleaned.index(name)
                break
    return found


def _to_money(series):
    """Turn text such as "1,250.00", "₹90" or "500.00 Dr" into numbers."""
    text = series.astype(str).str.replace(r"[^\d.\-]", "", regex=True).str.strip(".")
    return pd.to_numeric(text, errors="coerce")


def _to_dates(series):
    """Try each known format. Slashed dates are read day first, as in India."""
    dates = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for date_format in DATE_FORMATS:
        missing = dates.isna()
        if not missing.any():
            break
        dates[missing] = pd.to_datetime(series[missing], format=date_format,
                                        errors="coerce")
    return dates


def load_statement(content, filename):
    """Return one clean row per transaction: date, narration, paid, received, balance."""
    grid = _read_grid(content, filename)

    # The table can start several lines down, so look for its heading row.
    for start, row in enumerate(grid):
        columns = _match_columns(row)
        has_amounts = {"paid", "received"} <= columns.keys() or {"amount", "kind"} <= columns.keys()
        if {"date", "narration"} <= columns.keys() and has_amounts:
            break
    else:
        raise StatementError("No transaction table found. The file needs a date, a "
                             "description, and withdrawal and deposit columns.")

    raw = pd.DataFrame([{name: row[i] if i < len(row) else "" for name, i in columns.items()}
                        for row in grid[start + 1:]], columns=list(columns))
    table = pd.DataFrame({"date": _to_dates(raw["date"]), "narration": raw["narration"]})
    if "paid" in raw and "received" in raw:
        table["paid"] = _to_money(raw["paid"])
        table["received"] = _to_money(raw["received"])
    else:
        amount = _to_money(raw["amount"]).abs()
        is_debit = raw["kind"].str.lower().str.startswith("d")
        is_credit = raw["kind"].str.lower().str.startswith("c")
        table["paid"] = amount.where(is_debit)
        table["received"] = amount.where(is_credit)
    table["balance"] = _to_money(raw["balance"]) if "balance" in raw else float("nan")

    has_money = table[["paid", "received"]].fillna(0).ne(0).any(axis=1)
    good = table["date"].notna() & has_money
    result = table[good].fillna({"paid": 0.0, "received": 0.0}).reset_index(drop=True)
    if result.empty:
        raise StatementError("The table was found, but no transactions could be read.")
    # Rows with an amount but no readable date. Reported, never hidden.
    result.attrs["skipped"] = int((has_money & table["date"].isna()).sum())
    return result


def count_balance_gaps(table):
    """Count rows where the previous balance and this amount don't give this balance.

    Returns None when the statement has no balance column.
    """
    if table["balance"].isna().any() or len(table) < 2:
        return None

    def gaps(rows):
        expected = rows["balance"].shift() + rows["received"] - rows["paid"]
        return int((expected - rows["balance"]).abs().iloc[1:].gt(0.01).sum())

    first, last = table["date"].iloc[0], table["date"].iloc[-1]
    if first == last:  # one day only, so the dates can't tell us the order
        return min(gaps(table), gaps(table[::-1]))
    return gaps(table if first < last else table[::-1])  # some banks list newest first


# ---------- 2. Categorize ----------

def extract_payee(narration):
    """Pull the payee out of a bank's narration.

    "UPI-SWIGGY-swiggy@bank-..."      -> "SWIGGY"
    "UPI/DR/412345678901/SWIGGY/..."  -> "SWIGGY"
    """
    text = re.sub(r"\s+", " ", str(narration)).strip()
    upi = re.search(r"\bUPI\s*([-/])(.*)", text, flags=re.IGNORECASE)
    if not upi:
        return text.upper()
    for part in upi.group(2).split(upi.group(1)):
        part = part.strip()
        is_code = part.upper() in {"DR", "CR", "P2M", "P2A", "P2P"}
        if re.search(r"[A-Za-z]", part) and not is_code:
            return part.upper()
    return text.upper()


def load_rules(path=RULES_FILE):
    """Return (keyword, category) pairs, longest keyword first.

    Longest first means "amazon prime" is tried before "amazon".
    """
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs = [(word.lower(), category) for category, words in rules.items() for word in words]
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def categorize(payee, rules):
    for word, category in rules:
        # \b matches whole words only, so "ola" doesn't match "COLA".
        if re.search(rf"\b{re.escape(word)}\b", payee.lower()):
            return category
    return OTHER


def analyze(table, rules=None):
    """Add payee, category, month and spend columns."""
    rules = load_rules() if rules is None else rules
    result = table.copy()
    result["payee"] = result["narration"].map(extract_payee)
    category_of = {payee: categorize(payee, rules) for payee in result["payee"].unique()}
    result["category"] = result["payee"].map(category_of)
    result["month"] = result["date"].dt.strftime("%Y-%m")
    is_refund = result["received"].gt(0) & result["narration"].str.contains(
        r"\b(?:refund|reversal|reversed)\b", case=False, regex=True)
    # A refund cancels earlier spending. Other money coming in isn't spending.
    result["spend"] = result["paid"] - result["received"].where(is_refund, 0.0)
    result["income"] = result["received"].where(~is_refund, 0.0)
    return result


# ---------- 3. Summarize ----------

def spend_by(data, column):
    return data.groupby(column)["spend"].sum().sort_values(ascending=False)


def monthly_spend(data):
    """Total per month, with 0 for months that have no transactions."""
    months = pd.period_range(data["date"].min(), data["date"].max(), freq="M").strftime("%Y-%m")
    return data.groupby("month")["spend"].sum().reindex(months, fill_value=0.0)


def daily_spend(data, start=None, end=None):
    """Total for every calendar day from start to end.

    Days with no spending are 0. Without them, averages would be too high.
    """
    start = data["date"].min() if start is None else start
    end = data["date"].max() if end is None else end
    days = pd.date_range(start.normalize(), end.normalize())
    return data.groupby(data["date"].dt.normalize())["spend"].sum().reindex(days, fill_value=0.0)


def daily_average(per_day):
    """Average per weekday and per weekend day, from daily_spend()."""
    weekend = per_day.index.day_of_week >= 5
    return {"weekday": per_day[~weekend].mean(), "weekend": per_day[weekend].mean()}


def weekday_averages(per_day):
    """Average for each day of the week, Monday first, from daily_spend()."""
    averages = per_day.groupby(per_day.index.day_of_week).mean().reindex(range(7), fill_value=0.0)
    averages.index = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return averages


def recurring_payments(data, min_months=3):
    """Payees charged once a month, the same amount, in at least min_months months."""
    paid = data[data["paid"] > 0].assign(day=lambda rows: rows["date"].dt.day)
    groups = paid.groupby("payee").agg(
        amount=("paid", "median"), lowest=("paid", "min"), highest=("paid", "max"),
        payments=("paid", "size"), months=("month", "nunique"), day=("day", "median"))
    same_amount = groups["highest"] - groups["lowest"] <= groups["amount"] * 0.05
    once_a_month = groups["payments"] == groups["months"]
    found = groups[same_amount & once_a_month & (groups["months"] >= min_months)]
    return found[["amount", "months", "day"]].sort_values("amount", ascending=False).reset_index()


def small_payments(data, limit=100):
    small = data[(data["paid"] > 0) & (data["paid"] < limit)]
    return {"count": len(small), "total": small["paid"].sum()}
