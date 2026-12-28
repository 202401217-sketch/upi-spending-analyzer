"""The app's four screens. Calculations are in analyzer.py, the look is in ui.py.

Run:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import streamlit as st

import analyzer
import ui
from ui import rupees

SAMPLE = Path(__file__).parent / "data" / "sample_statement.csv"
ALL = "all"
DAY_NAMES = {"Mon": "Mondays", "Tue": "Tuesdays", "Wed": "Wednesdays", "Thu": "Thursdays",
             "Fri": "Fridays", "Sat": "Saturdays", "Sun": "Sundays"}
PAGE = 40  # transactions shown before "Show more"
TABS = {
    "Summary": ":material/pie_chart:",
    "Activity": ":material/receipt_long:",
    "Monthly": ":material/event_repeat:",
    "Statement": ":material/description:",
}

st.set_page_config(page_title="UPI spending analyzer", page_icon=":material/payments:")
ui.apply_style()
state = st.session_state
state.setdefault("file", None)  # (content, filename) of the user's statement
state.setdefault("file_error", None)
state.setdefault("shown", PAGE)


# ---------- Actions ----------

def use_file(file):
    """Switch statement. Old filters may not exist in the new one, so clear them."""
    state.file, state.file_error, state.shown = file, None, PAGE
    state.month, state.left_out, state.search = ALL, [], ""


def on_upload():
    upload = state.upload
    if upload is None:
        return use_file(None)
    file = (upload.getvalue(), upload.name)
    try:
        analyzer.load_statement(*file)
    except analyzer.StatementError as error:
        state.file_error = str(error)
    else:
        use_file(file)


def show_more():
    state.shown += PAGE


def reset_list():
    state.shown = PAGE


# ---------- Data ----------

using_sample = state.file is None
statement = analyzer.load_statement(*(state.file or (SAMPLE.read_bytes(), SAMPLE.name)))
everything = analyzer.analyze(statement)
data = everything[~everything["category"].isin(state.get("left_out", []))]
months = sorted(everything["month"].unique())
several_years = len({m[:4] for m in months}) > 1


def month_name(month, style="%B %Y"):
    return pd.Period(month).strftime(style)


def ordinal(day):
    """5 -> 5th, 21 -> 21st."""
    ending = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{ending}"


def nice(payee):
    return payee.title()


def month_switch():
    """The segmented control under the title. Returns the rows for that month."""
    chosen = st.segmented_control(
        "Month", [ALL, *months], default=None if "month" in state else ALL, required=True,
        format_func=lambda m: "All" if m == ALL else month_name(m, "%b %y" if several_years else "%b"),
        key="month", persist_state="session", on_change=reset_list,
        label_visibility="collapsed", width="stretch", wrap=False)
    return chosen, data if chosen == ALL else data[data["month"] == chosen]


def compare_with_previous(month, by_month):
    """Say how a month compares, but only when both months are complete."""
    position = list(by_month.index).index(month)
    if position == 0:
        return ""
    previous = by_month.index[position - 1]
    first, last = everything["date"].min(), everything["date"].max()
    starts_late = position == 1 and first.day > 3
    ends_early = position == len(by_month) - 1 and last.day < last.days_in_month - 2
    if starts_late or ends_early:
        return ""
    change = by_month[month] - by_month[previous]
    word = "more" if change >= 0 else "less"
    return f"{rupees(abs(change))} {word} than {month_name(previous, '%B')}"


def bars(values, alt, highlight=None, average=None, height=190):
    """Draw one bar per label. `highlight` keeps one bar blue and greys the rest."""
    blue = pd.Series(True, index=values.index) if highlight is None else pd.Series(
        values.index == highlight, index=values.index)
    table = pd.DataFrame({"Label": values.index.astype(str), "Spent": values.where(blue).values,
                          "Others": values.where(~blue).values})
    series = [{"type": "bar", "name": name, "barMaxWidth": 34, "barCategoryGap": "28%", "barGap": "-100%",
               "encode": {"x": "Label", "y": name}} for name in ("Spent", "Others")]
    if average:
        series[0]["markLine"] = {"symbol": "none", "silent": True, "data": [{"yAxis": round(average)}],
                                 "label": {"formatter": "avg", "position": "insideStartTop"}}
    st.echarts_chart(
        {
            "tooltip": {"trigger": "item", "valueFormatter": "₹%,.0f"},
            "grid": {"left": 0, "right": 0, "top": 12, "bottom": 0, "containLabel": True},
            "dataset": {"source": table},
            "xAxis": {"type": "category", "axisTick": {"show": False}, "axisLine": {"show": False},
                      "axisLabel": {"interval": 0 if len(table) <= 12 else 6}},
            "yAxis": {"type": "value", "position": "right", "splitNumber": 2,
                      "axisLabel": {"formatter": "₹%,.0f"}},
            "series": series,
        }, height=height, alt=alt)


def period(chosen):
    """First and last day covered by the statement within the chosen month."""
    first, last = everything["date"].min(), everything["date"].max()
    if chosen == ALL:
        return first, last
    whole = pd.Period(chosen)
    return max(first, whole.start_time), min(last, whole.end_time)


def spending_chart(rows, chosen):
    """Months when everything is shown, days when one month is chosen."""
    start, end = period(chosen)
    if chosen == ALL:
        by_month = analyzer.monthly_spend(rows)
        average = by_month.mean() if len(by_month) > 1 else None
        best = month_name(by_month.idxmax())
        by_month.index = [month_name(m, "%b\n%Y" if several_years else "%b") for m in by_month.index]
        bars(by_month, f"Spending by month, highest in {best}", average=average)
    else:
        per_day = analyzer.daily_spend(rows, start, end)
        average, best = per_day.mean(), per_day.idxmax()
        month = pd.Period(chosen)
        per_day = per_day.reindex(pd.date_range(month.start_time, month.end_time.normalize()), fill_value=0.0)
        per_day.index = [str(day.day) for day in per_day.index]
        bars(per_day, f"Spending by day, highest on {best.day} {best:%B}", average=average)


def place_rows(rows, count):
    places = rows.groupby("payee").agg(spent=("spend", "sum"), category=("category", "first"),
                                       payments=("paid", lambda paid: (paid > 0).sum()))
    places = places[places["spent"] > 0].sort_values("spent", ascending=False).head(count)
    return [ui.row(nice(p.Index), rupees(p.spent), p.category,
                   small=f"{p.payments} payment{'' if p.payments == 1 else 's'}") for p in places.itertuples()]


def category_sheet(name, rows, chosen, total):
    """The sheet that opens when a category is tapped."""
    @st.dialog(name)
    def sheet():
        ui.style_sheet()
        spent = rows["spend"].sum()
        payments = int((rows["paid"] > 0).sum())
        with st.container(key="sheethero"):
            ui.hero("All months" if chosen == ALL else month_name(chosen), rupees(spent),
                    f"{spent / total:.0%} of your spending" if total > 0 else "")
            spending_chart(rows, chosen)
        if payments:
            ui.pair(("Payments", str(payments)), ("Average payment", rupees(rows["paid"].sum() / payments)))
        top = place_rows(rows, 5)
        if top:
            ui.heading("Where it went")
            ui.listing(top)
    sheet()


# ---------- Screens ----------

def summary():
    ui.title("Spending", "Sample data" if using_sample else state.file[1])
    chosen, shown = month_switch()
    by_month = analyzer.monthly_spend(data) if len(data) else pd.Series(dtype=float)
    if shown["paid"].sum() == 0:
        return ui.note("No spending here. Pick another month, or check the categories left out in Statement.")
    total = shown["spend"].sum()
    if chosen == ALL:
        label, detail = "Total spent", f"{rupees(by_month.mean())} a month on average"
    else:
        label, detail = month_name(chosen), compare_with_previous(chosen, by_month)
    with st.container(key="hero"):
        ui.hero(label, rupees(total), detail)
        spending_chart(shown, chosen)

    ui.heading("Categories")
    categories = analyzer.spend_by(shown, "category")
    categories = categories[categories != 0]
    paid_for = categories[categories > 0]
    with st.container(key="categories", gap=None):
        ui.strip(list((paid_for / paid_for.sum()).items()))
        tapped = ui.tappable_listing([
            (name, ui.row(name, rupees(spent), name, arrow=True,
                          small=f"{spent / total:.0%} of spending" if total > 0 else ""))
            for name, spent in categories.items()])
    if tapped:
        category_sheet(tapped, shown[shown["category"] == tapped], chosen, total)

    ui.heading("Top places")
    ui.listing(place_rows(shown, 5))

    ui.heading("Your week")
    per_day = analyzer.daily_spend(shown, *period(chosen))
    if len(per_day) >= 7:
        week = analyzer.weekday_averages(per_day)
        with st.container(key="week"):
            ui.hero("You spend most on", DAY_NAMES[week.idxmax()], f"{rupees(week.max())} on average")
            bars(week, f"Average spending by day of the week, highest on {week.idxmax()}",
                 highlight=week.idxmax(), height=150)
        average = analyzer.daily_average(per_day)
        ui.pair(("Average weekday", rupees(average["weekday"])),
                ("Average weekend day", rupees(average["weekend"])))
    small = analyzer.small_payments(shown)
    ui.pair(("Payments under ₹100", str(small["count"])), ("They add up to", rupees(small["total"])))


def activity():
    ui.title("Activity")
    _, shown = month_switch()
    search = st.text_input("Search", placeholder="Search", key="search", persist_state="session",
                           icon=":material/search:", label_visibility="collapsed", on_change=reset_list)
    if search and search.strip():
        word = search.strip()
        shown = shown[shown["payee"].str.contains(word, case=False, regex=False)
                      | shown["category"].str.contains(word, case=False, regex=False)]
    if shown.empty:
        return ui.note("No transactions found.")
    newest = shown.sort_values("date", ascending=False, kind="stable")
    for day, rows in newest.head(state.shown).groupby(newest["date"].dt.normalize(), sort=False):
        whole_day = shown[shown["date"].dt.normalize() == day]
        ui.listing(
            [ui.row(nice(t.payee), f"+{rupees(t.received)}" if t.received else rupees(t.paid),
                    t.category if t.paid or t.spend else "Money in", money_in=bool(t.received),
                    small=("Refund" if t.spend < 0 else "Money received") if t.received else t.category)
             for t in rows.itertuples()],
            day=(f"{day:%A}, {day.day} {day:%B}" + (f" {day:%Y}" if several_years else ""),
                 f"{rupees(whole_day['spend'].sum())} spent"))
    if len(newest) > state.shown:
        st.button(f"Show more ({len(newest) - state.shown} left)", key="more", width="stretch", on_click=show_more)


def monthly():
    found = analyzer.recurring_payments(data)
    ui.title("Monthly", "Same amount, once a month, for 3 months or more")
    if found.empty:
        return ui.note("Nothing repeats every month in this statement.")
    cost = found["amount"].sum()
    ui.pair(("Every month", rupees(cost)), ("Over a year", rupees(cost * 12)))
    category = data.drop_duplicates("payee").set_index("payee")["category"]
    ui.heading("Charges")
    ui.listing([ui.row(nice(c.payee), rupees(c.amount), category[c.payee], small=f"Around the {ordinal(int(c.day))} · {c.months} months so far")
                for c in found.sort_values("day").itertuples()])


def statement_screen():
    ui.title("Statement", "Sample data, made up" if using_sample else state.file[1])
    if state.file_error:
        st.error(state.file_error, title="Couldn't read this file")
    st.file_uploader("Add your bank statement", type=["csv", "xlsx"], key="upload", on_change=on_upload)
    ui.note("Download it from your bank's website as CSV or Excel. The app reads it in memory and doesn't save it.")
    if not using_sample:
        st.button("Go back to sample data", key="sample", width="stretch", on_click=use_file, args=(None,))

    ui.heading("In this statement")
    first, last = everything["date"].min(), everything["date"].max()
    gaps = analyzer.count_balance_gaps(statement)
    ui.pair(("Transactions", str(len(everything))), ("Months", str(len(analyzer.monthly_spend(everything)))))
    ui.note(f"{first.day} {first:%b %Y} to {last.day} {last:%b %Y}."
            + (" The running balance adds up, so nothing looks missing." if gaps == 0 else ""))
    if gaps:
        st.warning(f"The running balance doesn't add up in {gaps} place{'' if gaps == 1 else 's'}. "
                   "Some transactions may be missing.")
    skipped = statement.attrs.get("skipped", 0)
    if skipped:
        st.warning(f"{skipped} row{' was' if skipped == 1 else 's were'} left out, because the date couldn't be read.")

    ui.heading("Leave out categories")
    st.multiselect("Leave out categories", sorted(everything["category"].unique()), key="left_out",
                   persist_state="session", placeholder="None", label_visibility="collapsed")
    ui.note("Useful for rent, or transfers to your own accounts.")

    unknown = everything[(everything["category"] == analyzer.OTHER) & (everything["paid"] > 0)]
    if not unknown.empty:
        ui.heading("No category yet")
        ui.listing([ui.row(nice(name), rupees(spent), analyzer.OTHER)
                    for name, spent in analyzer.spend_by(unknown, "payee").head(20).items()])
        ui.note("To sort these, add a word from the name to categories.json, then refresh.")


tab = st.segmented_control("Screen", list(TABS), default="Summary", required=True, key="tab",
                           format_func=lambda name: f"{TABS[name]} {name}", label_visibility="collapsed",
                           width="stretch", wrap=False)
{"Summary": summary, "Activity": activity, "Monthly": monthly, "Statement": statement_screen}[tab]()
