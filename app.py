"""Streamlit dashboard for FX Watch."""

from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src.bnr_scraper import CURRENCIES
from src.email_reports import send_report

load_dotenv()

st.set_page_config(page_title="FX Watch", page_icon="💱", layout="wide")

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "data" / "raw-data" / "bnr_exchange_rates.csv"

st.markdown("# 💱 FX Watch")
st.caption("Rwandan Franc exchange-rate monitor · National Bank of Rwanda")


def load_data() -> pd.DataFrame:
    if not CSV_PATH.exists():
        return pd.DataFrame()
    frame = pd.read_csv(CSV_PATH)
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    return frame.dropna(subset=["date"])


frame = load_data()

if frame.empty:
    st.info("No exchange-rate history exists yet. Run `python main.py` in the project terminal.")
    st.code("python main.py", language="bash")
    st.stop()

with st.sidebar:
    st.header("Filters")
    available = sorted(frame["currency"].dropna().unique().tolist())
    selected = st.multiselect("Currencies", available, default=[c for c in ("USD", "EUR", "KES") if c in available])
    latest_date = frame["date"].max()
    start_default = max(frame["date"].min(), latest_date - pd.Timedelta(days=29))
    date_range = st.date_input(
        "Date range",
        value=(start_default.date(), latest_date.date()),
        min_value=frame["date"].min().date(),
        max_value=latest_date.date(),
    )

    st.divider()
    st.subheader("Email report")
    if st.button("Email Tester", type="primary", use_container_width=True):
        try:
            report_date = send_report(CSV_PATH)
            st.success(f"Test report sent successfully for {report_date}.")
        except Exception as exc:
            st.error(f"Email test failed: {type(exc).__name__}: {exc}")

if not selected:
    st.warning("Select at least one currency from the sidebar.")
    st.stop()

if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
else:
    start_date, end_date = frame["date"].min(), frame["date"].max()

filtered = frame[
    frame["currency"].isin(selected)
    & frame["date"].between(start_date, end_date)
].copy()

latest = frame.loc[frame["date"] == frame["date"].max()].copy()

metric_columns = st.columns(min(4, len(selected)))
for index, currency in enumerate(selected[:4]):
    row = latest[latest["currency"] == currency]
    if not row.empty:
        value = row.iloc[0]["average_rate"]
        change = row.iloc[0].get("daily_change_percent")
        metric_columns[index].metric(
            f"{currency} / RWF",
            f"{value:,.2f}" if pd.notna(value) else "—",
            f"{change:+.2f}%" if pd.notna(change) else "No prior rate",
        )

st.divider()

comparison_path = ROOT / "data" / "derived-data" / "bnr_backup_comparison.csv"
if comparison_path.exists():
    comparison = pd.read_csv(comparison_path)
    st.subheader("BNR and backup comparison")
    st.dataframe(comparison, use_container_width=True, hide_index=True)

st.divider()

chart_tab, table_tab = st.tabs(["30-day movement", "Exchange-rate table"])

with chart_tab:
    chart_data = filtered.pivot(index="date", columns="currency", values="average_rate").sort_index()
    if chart_data.empty:
        st.info("No chart data in this date range.")
    else:
        st.line_chart(chart_data)

with table_tab:
    display = filtered.sort_values(["date", "currency"], ascending=[False, True]).copy()
    display["date"] = display["date"].dt.strftime("%Y-%m-%d")
    display = display.rename(columns={
        "date": "Date",
        "currency": "Currency",
        "currency_name": "Currency name",
        "buying_rate": "Buying",
        "average_rate": "Average",
        "selling_rate": "Selling",
        "source": "Source",
        "daily_change_percent": "Change %",
    })
    st.dataframe(
        display[["Date", "Currency", "Currency name", "Buying", "Average", "Selling", "Change %", "Source"]],
        use_container_width=True,
        hide_index=True,
    )

st.caption(f"Last collected row: {latest_date.strftime('%Y-%m-%d')} · Data source: BNR")
