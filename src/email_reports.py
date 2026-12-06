"""Email reports and chart generation for FX Watch."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

REPORT_CURRENCIES = ("USD", "EUR", "KES")


def load_email_settings() -> dict[str, str]:
    """Load SMTP settings from Streamlit Secrets or environment variables."""
    import os

    secrets: dict[str, str] = {}
    try:
        import streamlit as st

        for name in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO"):
            if name in st.secrets:
                secrets[name] = str(st.secrets[name])
    except Exception:
        pass

    def get_setting(name: str, default: str | None = None) -> str | None:
        return secrets.get(name) or os.getenv(name) or default

    required = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO")
    missing = [name for name in required if not get_setting(name)]
    if missing:
        raise RuntimeError(
            "Missing email settings: " + ", ".join(missing)
            + ". Configure Streamlit Secrets for hosted deployment or copy .env.example to .env locally."
        )

    host = get_setting("SMTP_HOST")
    user = get_setting("SMTP_USER")
    password = get_setting("SMTP_PASSWORD")
    to = get_setting("EMAIL_TO")
    assert host and user and password and to

    return {
        "host": host,
        "port": get_setting("SMTP_PORT", "587") or "587",
        "user": user,
        "password": password,
        "from": get_setting("EMAIL_FROM", user) or user,
        "to": to,
    }


def create_chart(csv_path: Path, output_path: Path) -> Path:
    """Create a 30-day chart for USD, EUR, and KES."""
    frame = pd.read_csv(csv_path)
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date", "average_rate"])

    latest_date = frame["date"].max()
    start_date = latest_date - pd.Timedelta(days=29)
    frame = frame[
        frame["currency"].isin(REPORT_CURRENCIES)
        & frame["date"].between(start_date, latest_date)
    ]

    chart = frame.pivot(index="date", columns="currency", values="average_rate").sort_index()
    fig, axis = plt.subplots(figsize=(10, 5.5))
    for currency in REPORT_CURRENCIES:
        if currency in chart:
            axis.plot(chart.index, chart[currency], marker="o", linewidth=2, label=currency)

    axis.set_title("FX Watch - 30-day average exchange rates")
    axis.set_xlabel("Date")
    axis.set_ylabel("Rwandan Franc per unit")
    axis.grid(alpha=0.25)
    axis.legend()
    fig.autofmt_xdate()
    fig.tight_layout()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


def build_comparison_html(comparison_csv: Path) -> str:
    """Build a small HTML table showing the BNR and backup difference."""
    if not comparison_csv.exists():
        return "<p>Backup comparison is not available.</p>"

    comparison = pd.read_csv(comparison_csv)
    if comparison.empty:
        return "<p>Backup comparison is not available.</p>"

    rows = []
    for _, row in comparison.iterrows():
        rows.append(
            "<tr>"
            f"<td>{row['currency']}</td>"
            f"<td>{float(row['bnr_average_rate']):,.2f}</td>"
            f"<td>{float(row['backup_average_rate']):,.2f}</td>"
            f"<td>{float(row['gap_percent']):+.2f}%</td>"
            "</tr>"
        )

    return f"""
    <h3>BNR and backup comparison</h3>
    <table border="1" cellpadding="7" cellspacing="0" style="border-collapse:collapse">
      <tr><th>Currency</th><th>BNR</th><th>Backup</th><th>Gap</th></tr>
      {''.join(rows)}
    </table>
    """


def build_rates_html(frame: pd.DataFrame) -> str:
    """Build an HTML table for the latest available rates."""
    latest_date = frame["date"].max()
    latest = frame.loc[frame["date"] == latest_date].copy()
    latest = latest.sort_values("currency")

    rows = []
    for _, row in latest.iterrows():
        change = row.get("daily_change_percent")
        change_text = f"{float(change):+.2f}%" if pd.notna(change) else "—"
        rows.append(
            "<tr>"
            f"<td>{row['currency']}</td>"
            f"<td>{row['currency_name']}</td>"
            f"<td>{float(row['buying_rate']):,.2f}</td>"
            f"<td>{float(row['average_rate']):,.2f}</td>"
            f"<td>{float(row['selling_rate']):,.2f}</td>"
            f"<td>{change_text}</td>"
            "</tr>"
        )

    date_text = pd.Timestamp(latest_date).strftime("%Y-%m-%d")
    return f"""
    <h2>FX Watch exchange rates - {date_text}</h2>
    <table border="1" cellpadding="7" cellspacing="0" style="border-collapse:collapse">
      <tr><th>Currency</th><th>Name</th><th>Buying</th><th>Average</th><th>Selling</th><th>Change</th></tr>
      {''.join(rows)}
    </table>
    <p>The chart of the last 30 days is attached.</p>
    """


def send_report(csv_path: Path, chart_path: Path | None = None) -> str:
    """Send the latest exchange-rate report and attach a chart."""
    settings = load_email_settings()
    frame = pd.read_csv(csv_path)
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"])
    if frame.empty:
        raise RuntimeError("There is no exchange-rate data to email")

    if chart_path is None:
        chart_path = Path("data") / "derived-data" / "fx_watch_30_days.png"
    create_chart(csv_path, chart_path)

    latest_date = pd.Timestamp(frame["date"].max()).strftime("%Y-%m-%d")
    message = EmailMessage()
    message["Subject"] = f"FX Watch daily report - {latest_date}"
    message["From"] = settings["from"]
    message["To"] = settings["to"]
    message.set_content("Today's FX Watch report is available in the HTML section of this email.")
    report_html = build_rates_html(frame)
    comparison_csv = Path("data") / "derived-data" / "bnr_backup_comparison.csv"
    report_html += build_comparison_html(comparison_csv)
    message.add_alternative(report_html, subtype="html")
    message.add_attachment(
        chart_path.read_bytes(),
        maintype="image",
        subtype="png",
        filename=chart_path.name,
    )

    _send_message(message, settings)
    return latest_date


def send_error_report(error: Exception) -> None:
    """Send an alert if collection or reporting fails."""
    settings = load_email_settings()
    message = EmailMessage()
    message["Subject"] = "FX Watch collection a lert"
    message["From"] = settings["from"]
    message["To"] = settings["to"]
    message.set_content(
        "The FX Watch job failed.\n\n"
        f"Error: {type(error).__name__}: {error}\n"
    )
    _send_message(message, settings)


def _send_message(message: EmailMessage, settings: dict[str, str]) -> None:
    context = ssl.create_default_context()
    port = int(settings["port"])
    if port == 465:
        with smtplib.SMTP_SSL(settings["host"], port, context=context, timeout=30) as server:
            server.login(settings["user"], settings["password"])
            server.send_message(message)
    else:
        with smtplib.SMTP(settings["host"], port, timeout=30) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(settings["user"], settings["password"])
            server.send_message(message)
