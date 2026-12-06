"""CSV storage and data transformations for FX Watch."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = [
    "date",
    "currency",
    "currency_name",
    "buying_rate",
    "average_rate",
    "selling_rate",
    "source",
    "collected_at",
    "daily_change_percent",
]


def load_history(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_csv(csv_path)
    if frame.empty:
        return pd.DataFrame(columns=COLUMNS)
    return frame

def save_history(rows: list[dict], csv_path: Path) -> pd.DataFrame:
    """Merge incoming rows into history and remove duplicate date/currency pairs."""
    incoming = pd.DataFrame(rows)
    existing = load_history(csv_path)

    if existing.empty:
        combined = incoming
    elif incoming.empty:
        combined = existing
    else:
        combined = pd.concat([existing, incoming], ignore_index=True)

    if combined.empty:
        return combined

    combined = combined.drop_duplicates(subset=["date", "currency"], keep="last")
    combined["date"] = pd.to_datetime(combined["date"], errors="coerce")
    combined = combined.dropna(subset=["date"])

    numeric_columns = ["buying_rate", "average_rate", "selling_rate"]
    for column in numeric_columns:
        if column in combined:
            combined[column] = pd.to_numeric(combined[column], errors="coerce")

    combined = combined.sort_values(["currency", "date"])
    combined["daily_change_percent"] = (
        combined.groupby("currency", sort=False)["average_rate"]
        .pct_change(fill_method=None)
        .mul(100)
        .round(4)
    )
    combined = combined.sort_values(["date", "currency"], ascending=[False, True])

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(csv_path, index=False, date_format="%Y-%m-%d")
    return combined
