"""Simple backup exchange-rate source using open.er-api.com."""

from __future__ import annotations

from datetime import date, datetime

import requests

BACKUP_URL = "https://open.er-api.com/v6/latest/RWF"
CURRENCIES = ("USD", "EUR", "GBP", "KES", "UGX", "TZS", "ZAR", "CNY")

def fetch_backup_rates(timeout: int = 30) -> tuple[date, list[dict]]:
    """Fetch today's RWF conversion rates from the backup API."""
    response = requests.get(BACKUP_URL, timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    if payload.get("result") != "success":
        raise RuntimeError("Backup exchange-rate API did not return successful data")

    rates = payload.get("rates")
    if not isinstance(rates, dict):
        raise RuntimeError("Backup exchange-rate API returned no currency rates")

    collected_at = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = []

    for currency in CURRENCIES:
        foreign_per_rwf = rates.get(currency)
        if foreign_per_rwf is None:
            raise RuntimeError(f"Backup API has no rate for {currency}")

        # The API gives foreign units per 1 RWF.
        # Converting 1 / value gives RWF per one foreign currency unit.
        rwf_per_currency = 1 / float(foreign_per_rwf)
        rows.append(
            {
                "date": date.today().isoformat(),
                "currency": currency,
                "average_rate": round(rwf_per_currency, 6),
                "source": "Backup",
                "collected_at": collected_at,
            }
        )

    return date.today(), rows


def compare_rates(bnr_csv_path, backup_rows: list[dict], output_csv_path) -> list[dict]:
    """Compare latest BNR average rates with backup rates."""
    import pandas as pd

    bnr = pd.read_csv(bnr_csv_path)
    bnr["date"] = pd.to_datetime(bnr["date"], errors="coerce")

    latest_date = bnr["date"].max()
    bnr = bnr.loc[bnr["date"] == latest_date]

    comparison = []
    for backup in backup_rows:
        currency = backup["currency"]
        matches = bnr.loc[bnr["currency"] == currency]
        if matches.empty:
            continue

        bnr_rate = float(matches.iloc[0]["average_rate"])
        backup_rate = float(backup["average_rate"])
        gap = backup_rate - bnr_rate
        gap_percent = (gap / bnr_rate * 100) if bnr_rate else 0

        comparison.append(
            {
                "date": latest_date.strftime("%Y-%m-%d"),
                "currency": currency,
                "bnr_average_rate": round(bnr_rate, 6),
                "backup_average_rate": round(backup_rate, 6),
                "gap": round(gap, 6),
                "gap_percent": round(gap_percent, 4),
            }
        )

    frame = pd.DataFrame(comparison)
    output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_csv_path, index=False)
    return comparison


def save_backup_history(rows: list[dict], csv_path) -> None:
    """Append today's backup values to a separate backup CSV file."""
    import pandas as pd

    incoming = pd.DataFrame(rows)
    if csv_path.exists():
        existing = pd.read_csv(csv_path)
        combined = pd.concat([existing, incoming], ignore_index=True)
    else:
        combined = incoming

    combined = combined.drop_duplicates(subset=["date", "currency"], keep="last")
    combined = combined.sort_values(["date", "currency"])
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(csv_path, index=False)
