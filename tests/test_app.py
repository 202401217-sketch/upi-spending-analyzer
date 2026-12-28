import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

import ui  # noqa: E402


def start():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not app.exception
    return app


def html(app):
    return " ".join(e.proto.body for e in app.get("html"))


def choose(app, key, value):
    app.session_state[key] = value
    app.run()
    assert not app.exception, app.exception
    return html(app)


def test_every_screen_opens():
    app = start()
    assert "₹60,677" in html(app) and "Food delivery" in html(app)
    assert "Friday, " in choose(app, "tab", "Activity")
    assert "₹1,218" in choose(app, "tab", "Monthly")
    assert "nothing looks missing" in choose(app, "tab", "Statement")


def test_month_and_left_out_categories_survive_changing_screen():
    app = start()
    page = choose(app, "month", "2026-08")
    assert "₹9,606" in page and "₹900 less than July" in page
    choose(app, "tab", "Statement")
    app.multiselect(key="left_out").set_value(["Food delivery"]).run()
    page = choose(app, "tab", "Summary")
    assert "August 2026" in page and "₹9,606" not in page and "Food delivery" not in page


def test_leaving_out_everything_does_not_crash():
    app = start()
    choose(app, "tab", "Statement")
    box = app.multiselect(key="left_out")
    box.set_value(box.options).run()
    for tab in ("Summary", "Activity", "Monthly"):
        choose(app, "tab", tab)


def test_search_and_show_more():
    app = start()
    choose(app, "tab", "Activity")
    before = html(app).count("ios-row")
    app.button(key="more").click().run()
    assert html(app).count("ios-row") > before
    app.text_input(key="search").set_value("spotify").run()
    assert html(app).count('class="ios-row"') == 6


def test_text_from_the_file_cannot_become_html():
    assert "<img" not in ui.row("<img src=x>", "₹1", "Other", small="<img>")


def test_indian_commas():
    assert [ui.rupees(v) for v in (0, 999, 1000, 115000, 12345678, -500)] == [
        "₹0", "₹999", "₹1,000", "₹1,15,000", "₹1,23,45,678", "-₹500"]


def upload(app, name, text):
    app.file_uploader(key="upload").set_value((name, text.encode(), "text/csv")).run()
    assert not app.exception, app.exception
    return html(app)


def test_upload_replaces_the_sample_and_clears_old_filters():
    app = start()
    choose(app, "month", "2026-08")
    choose(app, "tab", "Statement")
    page = upload(app, "mine.csv", "Date,Narration,Debit,Credit\n01/02/26,UPI-ZOMATO-x,250,\n")
    assert "mine.csv" in page
    assert "₹250" in choose(app, "tab", "Summary")
    choose(app, "tab", "Statement")
    app.button(key="sample").click().run()
    assert "₹60,677" in choose(app, "tab", "Summary")


def test_bad_upload_shows_an_error_and_keeps_the_current_data():
    app = start()
    choose(app, "tab", "Statement")
    page = upload(app, "bad.csv", "a,b\n1,2\n")
    assert app.error and "Sample data" in page


def test_tapping_a_category_opens_its_sheet():
    app = start()
    choose(app, "month", "2026-12")
    app.button(key="open_Shopping").click().run()
    assert not app.exception, app.exception
    assert "Where it went" in html(app) and "30% of your spending" in html(app)
