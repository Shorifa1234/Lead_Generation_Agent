#!/usr/bin/env python3
"""
Lead Generation Automation — No API Required
Reads company list from Excel, scrapes Google for executives + emails.

Usage:
  python main.py                                      # auto-detect input file
  python main.py --input "input/companies.xlsx"
  python main.py --input "input/companies.xlsx" --no-verify
  python main.py --input "input/companies.xlsx" --fresh   # ignore checkpoint
"""

import argparse
import sys
import os
from pathlib import Path

from lead_processor import read_company_input, process_all_companies, clear_checkpoint
from output_handler import save_to_excel, save_to_google_sheets
from config import INPUT_DIR


def print_banner():
    print()
    print("=" * 55)
    print("   LEAD GENERATION AUTOMATION  (No API Required)")
    print("=" * 55)


def print_summary(leads: list, excel_path: str, sheets_url: str):
    print()
    print("-" * 55)
    print(f"  DONE  --  {len(leads)} leads total")
    print("-" * 55)

    level_counts = {}
    for lead in leads:
        lvl = lead.get("Level") or "Other"
        level_counts[lvl] = level_counts.get(lvl, 0) + 1

    if level_counts:
        print("\n  By Level:")
        for lvl, cnt in sorted(level_counts.items(), key=lambda x: -x[1]):
            bar = "█" * min(cnt, 25)
            print(f"    {lvl:<20} {cnt:>4}  {bar}")

    with_email = sum(1 for l in leads if l.get("Corporate Email"))
    verified   = sum(1 for l in leads if l.get("Status") == "Verified")
    print(f"\n  With corporate email : {with_email}")
    print(f"  Verified emails      : {verified}")

    print()
    if excel_path:
        print(f"  Excel  -> {excel_path}")
    if sheets_url:
        print(f"  Sheets -> {sheets_url}")
    print("-" * 55)


def auto_find_input() -> str:
    """Pick the first xlsx/csv found in input/ folder."""
    folder = Path(INPUT_DIR)
    if not folder.exists():
        return ""
    for pattern in ("*.xlsx", "*.xls", "*.csv"):
        files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        # Prefer the investor file if present
        for f in files:
            if "template" not in f.name.lower():
                return str(f)
        if files:
            return str(files[0])
    return ""


def run(filepath: str, verify_emails: bool, skip_sheets: bool, fresh: bool):
    print_banner()

    label = Path(filepath).stem
    if fresh:
        clear_checkpoint(label)
        print("  (Fresh run — previous checkpoint cleared)\n")

    print(f"  Input  : {filepath}")
    print(f"  Verify : {'SMTP on' if verify_emails else 'off (faster)'}\n")

    companies = read_company_input(filepath)
    print(f"  {len(companies)} companies loaded.\n")

    leads = process_all_companies(
        companies,
        label=label,
        verify_emails=verify_emails,
        resume=not fresh,
    )

    if not leads:
        print("\n  No leads found.")
        return

    print(f"\nSaving {len(leads)} leads...")
    excel_path  = save_to_excel(leads, label=label)
    sheets_url  = "" if skip_sheets else save_to_google_sheets(leads, label=label)

    print_summary(leads, excel_path, sheets_url)


def main():
    parser = argparse.ArgumentParser(
        description="Lead Generation — scrapes executives + emails from company list",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Input Excel columns (only Company Name is required):
  Company Name  |  Website  |  Country

Examples:
  python main.py
  python main.py --input "input/companies.xlsx"
  python main.py --input "input/companies.xlsx" --no-verify
  python main.py --input "input/companies.xlsx" --fresh
        """,
    )
    parser.add_argument("--input",     "-i", type=str, help="Path to input Excel/CSV file")
    parser.add_argument("--no-verify", action="store_true", help="Skip SMTP email verification (faster)")
    parser.add_argument("--no-sheets", action="store_true", help="Skip Google Sheets upload")
    parser.add_argument("--fresh",     action="store_true", help="Ignore saved checkpoint, start fresh")

    args = parser.parse_args()

    filepath = args.input or auto_find_input()

    if not filepath:
        print(f"No input file found in '{INPUT_DIR}/' folder.")
        print("Put your Excel file there and run again.")
        sys.exit(1)

    if not Path(filepath).exists():
        print(f"File not found: {filepath}")
        sys.exit(1)

    run(
        filepath=filepath,
        verify_emails=not args.no_verify,
        skip_sheets=args.no_sheets,
        fresh=args.fresh,
    )


if __name__ == "__main__":
    main()
