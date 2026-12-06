"""FX Watch command-line collector and scheduled report runner."""

import argparse
from pathlib import Path

from dotenv import load_dotenv

from src.backup_source import compare_rates, fetch_backup_rates, save_backup_history
from src.bnr_scraper import fetch_bnr_rates
from src.data_storage import save_history
from src.email_reports import send_error_report, send_report

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent
CSV_PATH = PROJECT_ROOT / "data" / "raw-data" / "bnr_exchange_rates.csv"
BACKUP_CSV_PATH = PROJECT_ROOT / "data" / "raw-data" / "backup_exchange_rates.csv"
COMPARISON_CSV_PATH = PROJECT_ROOT / "data" / "derived-data" / "bnr_backup_comparison.csv"


def run_collection(send_email: bool = False) -> Path:
    try:
        rows = fetch_bnr_rates()
        save_history(rows, CSV_PATH)
        print(f"Collected {len(rows)} rows into {CSV_PATH}")

        backup_date, backup_rows = fetch_backup_rates()
        save_backup_history(backup_rows, BACKUP_CSV_PATH)
        comparisons = compare_rates(CSV_PATH, backup_rows, COMPARISON_CSV_PATH)
        print(f"Compared {len(comparisons)} currencies with the backup source")

        if send_email:
            report_date = send_report(CSV_PATH)
            print(f"Sent FX Watch report for {report_date}")
        return CSV_PATH
    except Exception as exc:
        if send_email:
            try:
                send_error_report(exc)
            except Exception:
                pass
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect FX Watch rates and optionally email them")
    parser.add_argument("--send-email", action="store_true", help="send today's report after collection")
    args = parser.parse_args()
    run_collection(send_email=args.send_email)
