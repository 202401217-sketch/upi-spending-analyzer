# UPI spending analyzer

An iPhone-style web app that turns a bank statement into clear answers: where the money goes, which payments repeat every month, and how much small payments add up to.

Built with Python, pandas and Streamlit.

| Summary | Tap a category | Activity (dark mode) |
|---|---|---|
| ![Total spent, a chart by month, and categories](docs/summary.jpg) | ![A sheet with details for food delivery](docs/category.jpg) | ![Payments grouped by day](docs/activity-dark.jpg) |

*The screenshots use made-up data from `generate_sample.py`.*

## What it does

- Reads CSV and Excel (.xlsx) statements and finds the transaction table, even below bank details
- Handles different column names, day-first dates and amounts such as `1,250.50`
- Pulls the payee out of UPI descriptions and puts it in a category
- Subtracts refunds, and doesn't count money received as spending
- Finds charges that repeat every month
- Shows which day of the week you spend most
- Checks the running balance, to warn you if transactions are missing

## Run it

Needs Python 3.11 or newer.

```
pip install -r requirements.txt
streamlit run app.py
```

It opens with sample data. Add your own in the Statement tab.

## Files

| File | Job |
|---|---|
| `analyzer.py` | Loads, cleans, categorizes and summarizes |
| `app.py` | The four screens |
| `ui.py`, `style.css` | The iPhone look, in light and dark mode |
| `categories.json` | Words that decide each category. Edit it to add your own |
| `generate_sample.py` | Makes the sample statement |
| `tests/` | Automatic checks. Run with `pip install pytest`, then `pytest` |

## Privacy

Run on your own computer, your statement stays there and isn't saved by the app. If you host the app online, uploaded files go to that server, so only use sample data there. `.gitignore` stops statements being added to Git by accident.

## Limits

- PDF and old `.xls` statements aren't supported
- Payments to people stay "Uncategorized", because the statement doesn't say what they were for
- Refunds are found by words such as "refund" in the description
