"""Create a made-up bank statement, so the project can be shared safely.

Run:  python generate_sample.py
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUTPUT = Path(__file__).parent / "data" / "sample_statement.csv"

# payee: (chance of paying on a weekday, chance on a weekend, lowest Rs, highest Rs)
HABITS = {
    "CAMPUS CANTEEN": (0.70, 0.35, 40, 120),
    "RAJU TEA STALL": (0.55, 0.30, 10, 40),
    "SWIGGY": (0.16, 0.38, 160, 420),
    "ZOMATO": (0.10, 0.28, 180, 450),
    "BLINKIT": (0.10, 0.16, 90, 380),
    "RAPIDO": (0.10, 0.22, 45, 160),
    "UBER INDIA": (0.04, 0.16, 120, 390),
    "SHREE XEROX": (0.10, 0.02, 10, 90),
    "AMAZON PAY": (0.03, 0.06, 199, 1500),
    "MYNTRA": (0.01, 0.04, 499, 1800),
    "APOLLO PHARMACY": (0.02, 0.02, 60, 450),
    "RAHUL TESTUSER": (0.03, 0.08, 50, 600),
}
# payee: (day of the month, amount)
MONTHLY = {
    "SPOTIFY INDIA": (5, 119),
    "JIO PREPAID": (12, 299),
    "CITY GYM": (3, 800),
}


def build_rows(start=date(2026, 7, 1), end=date(2026, 12, 31), seed=28):
    rng = random.Random(seed)  # a fixed seed gives the same file every time
    balance = 6000.0
    rows = []

    def add(day, payee, paid=0.0, received=0.0, note="PAYMENT"):
        nonlocal balance
        balance += received - paid
        ref = rng.randrange(10**11, 10**12)
        handle = payee.lower().replace(" ", "")
        rows.append([
            day.strftime("%d/%m/%y"),
            f"UPI-{payee}-{handle}@example-TEST0000001-{ref}-{note}",
            ref,
            f"{paid:.2f}" if paid else "",
            f"{received:.2f}" if received else "",
            f"{balance:.2f}",
        ])

    day = start
    while day <= end:
        if day.day == 1:
            add(day, "PARENT TESTUSER", received=15000, note="MONTHLY ALLOWANCE")
        for payee, (due, amount) in MONTHLY.items():
            if day.day == due:
                add(day, payee, paid=amount)
        weekend = day.weekday() >= 5
        for payee, (weekday_p, weekend_p, low, high) in HABITS.items():
            if rng.random() < (weekend_p if weekend else weekday_p):
                add(day, payee, paid=rng.randint(low, high))
        if day == date(2026, 10, 9):
            add(day, "MYNTRA", received=899, note="REFUND")
        day += timedelta(days=1)
    return rows


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        # Real statements have lines above the table, so the sample does too.
        writer.writerow(["SAMPLE STATEMENT - MADE-UP DATA"])
        writer.writerow(["Account holder: Test User"])
        writer.writerow([])
        writer.writerow(["Date", "Narration", "Chq./Ref.No.", "Withdrawal Amt.",
                         "Deposit Amt.", "Closing Balance"])
        writer.writerows(build_rows())
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
