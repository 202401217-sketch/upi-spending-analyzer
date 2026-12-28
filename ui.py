"""Small building blocks that give the app its iPhone look."""
from html import escape
from pathlib import Path

import streamlit as st

STYLE = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")

# category: (icon name, colour name in style.css)
ICONS = {
    "Food delivery": ("takeout_dining", "orange"),
    "Eating out": ("restaurant", "blue"),
    "Shopping": ("shopping_bag", "pink"),
    "Health and fitness": ("favorite", "leaf"),
    "Travel": ("directions_car", "violet"),
    "Groceries": ("shopping_basket", "aqua"),
    "Bills and recharge": ("bolt", "yellow"),
    "Study": ("menu_book", "red"),
    "Subscriptions": ("autorenew", "brown"),
    "Cash": ("local_atm", "slate"),
}
DEFAULT_ICON = ("person", "gray")


def apply_style():
    st.html(f"<style>{STYLE}</style>")


def style_sheet():
    """Sheets sit outside the main page, so tell them which mode is on."""
    mode = "dark" if st.context.theme.type == "dark" else "light"
    st.html(f"<style>.stDialog {{ color-scheme: {mode}; }}</style>")


def rupees(value):
    """Format with Indian commas: 115000 -> ₹1,15,000."""
    digits = f"{abs(value):.0f}"
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    sign = "-" if value < 0 and digits != "0" else ""
    return f"{sign}₹{','.join([*groups, tail])}"


def title(text, subtitle=""):
    st.html(f'<h1 class="ios-title">{escape(text)}</h1>'
            + (f'<p class="ios-sub">{escape(subtitle)}</p>' if subtitle else ""))


def heading(text):
    st.html(f'<h2 class="ios-head">{escape(text)}</h2>')


def note(text):
    st.html(f'<p class="ios-note">{escape(text)}</p>')


def colour(category):
    return f"var(--c-{ICONS.get(category, DEFAULT_ICON)[1]})"


def row(name, amount, category, small="", money_in=False, arrow=False):
    """One line of a list. Payee names come from the user's file, so every
    piece of text is escaped before it goes into the page."""
    icon = ICONS.get(category, DEFAULT_ICON)[0]
    under = f'<div class="small">{escape(small)}</div>' if small else ""
    return (f'<li class="ios-row"><span class="tile" aria-hidden="true" style="background:{colour(category)}">{icon}</span>'
            f'<div class="body"><div class="words"><div class="name">{escape(name)}</div>{under}</div>'
            f'<div class="amount{" in" if money_in else ""}">{escape(amount)}</div>'
            f'{"<span class=arrow aria-hidden=true>chevron_right</span>" if arrow else ""}</div></li>')


def listing(rows, day=None):
    """Show rows as one rounded group, with an optional (left, right) line above."""
    above = "" if day is None else (
        f'<div class="ios-day"><span>{escape(day[0])}</span><span>{escape(day[1])}</span></div>')
    st.html(f'{above}<ul class="ios-list">{"".join(rows)}</ul>')


def tappable_listing(rows):
    """Like listing(), but each row can be tapped. rows is [(name, html)].

    Each row has a see-through button on top of it. Returns the tapped name.
    """
    tapped = None
    with st.container(key="tappable", gap=None):
        for name, html in rows:
            with st.container(key=f"taprow_{name}", gap=None):
                st.html(f'<ul class="ios-list">{html}</ul>')
                if st.button(f"Show {name}", key=f"open_{name}", width="stretch"):
                    tapped = name
    return tapped


def strip(shares):
    """A thin bar split by colour, like iPhone Storage. shares is [(category, 0 to 1)].

    Only the first five get a colour. The rest are drawn together in grey.
    """
    parts = [(colour(name), share) for name, share in shares[:5]]
    rest = sum(share for _, share in shares[5:])
    if rest > 0:
        parts.append(("var(--c-gray)", rest))
    bars = "".join(f'<i style="flex:{share:.4f};background:{paint}"></i>' for paint, share in parts)
    st.html(f'<div class="strip" aria-hidden="true">{bars}</div>')


def hero(label, number, detail=""):
    st.html(f'<div class="hero-label">{escape(label)}</div><div class="hero-number">{escape(number)}</div>'
            f'<div class="hero-change">{escape(detail)}</div>')


def pair(first, second):
    """Two small cards side by side. Each is (label, value)."""
    cards = "".join(f'<div><div class="label">{escape(label)}</div><div class="value">{escape(value)}</div></div>'
                    for label, value in (first, second))
    st.html(f'<div class="ios-pair">{cards}</div>')
