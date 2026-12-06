"""Collect exchange-rate data from the National Bank of Rwanda."""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

import requests

BASE_URL = "https://www.bnr.rw/"
CURRENCIES = {
    "USD": "US Dollar",
    "EUR": "Euro",
    "GBP": "British Pound",
    "KES": "Kenyan Shilling",
    "UGX": "Ugandan Shilling",
    "TZS": "Tanzanian Shilling",
    "ZAR": "South African Rand",
    "CNY": "Chinese Yuan",
}

def clean_number(value: object) -> float:
    """Convert values such as '1,350.25' or ' 1 350.25 ' to float."""
    if value is None:
        raise ValueError("Missing exchange-rate value")
    cleaned = str(value).strip().replace(" ", "").replace("\xa0", "").replace(",", "")
    return float(cleaned)

def fetch_currency_history(
    currency: str,
    start_date: date,
    end_date: date,
    timeout: int = 30,
) -> list[dict]:
    """Fetch daily history from BNR's JSON endpoint."""
    url = f"{BASE_URL}/currency_his/"  
    params = {
        "currency_name": currency,
        "start_date": start_date.strftime("%Y-%m-%d"),
        "end_date": end_date.strftime("%Y-%m-%d"),
    }
    headers = {"User-Agent": "FX-Watch/1.0 (student project)"}

    response = requests.get(url, params=params, headers=headers, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise RuntimeError(f"Unexpected BNR response for {currency}: expected a list")

    collected_at = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = []
    for item in payload:
        try:
            rate_date = datetime.strptime(str(item["post_date"]), "%d-%b-%y").date()
            buying = clean_number(item["buying_rate"])
            average = clean_number(item["average_rate"])
            selling = clean_number(item["selling_rate"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(
                f"BNR page/layout changed or returned invalid data for {currency}: {exc}"
            ) from exc

        rows.append(
            {
                "date": rate_date.isoformat(),
                "currency": currency,
                "currency_name": CURRENCIES[currency],
                "buying_rate": buying,
                "average_rate": average,
                "selling_rate": selling,
                "source": "BNR",
                "collected_at": collected_at,
            }
        )

    return rows


def fetch_bnr_rates(
    currencies: Iterable[str] = CURRENCIES,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict]:
    """Fetch several currencies and return normalised records."""
    end = end_date or date.today()
    start = start_date or date.today().fromordinal(end.toordinal() - 89)

    all_rows = []
    for currency in currencies:
        all_rows.extend(fetch_currency_history(currency, start, end))
    return all_rows
