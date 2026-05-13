import os
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from config import OUTPUT_DIR, GOOGLE_SHEETS_CREDS_FILE, GOOGLE_SHEETS_NAME, OUTPUT_COLUMNS

logger = logging.getLogger(__name__)


def _ensure_output_dir():
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)


def _make_filename(label: str) -> str:
    safe = label.replace(" ", "_").replace("/", "-")[:40]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    return f"leads_{safe}_{timestamp}.xlsx"


def _style_excel(filepath: str, sheet_name: str):
    wb = load_workbook(filepath)
    ws = wb[sheet_name]

    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(border_style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    alt_fill = PatternFill(start_color="EBF3FB", end_color="EBF3FB", fill_type="solid")

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        cell.border = border

    for row_idx, row in enumerate(ws.iter_rows(min_row=2), start=2):
        fill = alt_fill if row_idx % 2 == 0 else None
        for cell in row:
            if fill:
                cell.fill = fill
            cell.border = border
            cell.alignment = Alignment(vertical="center")

    col_widths = {
        "Company Name": 25, "Website": 30, "Domain": 22,
        "Company LinkedIn": 35, "First Name": 15, "Last Name": 15,
        "Title": 30, "Level": 12, "Corporate Email": 30,
        "Status": 12, "LinkedIn": 35, "Personal Email": 30, "Country": 15,
    }
    for col_idx, col_name in enumerate(OUTPUT_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = col_widths.get(col_name, 20)

    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(filepath)


def save_to_excel(leads: list[dict], label: str = "output") -> str:
    _ensure_output_dir()
    filepath = os.path.join(OUTPUT_DIR, _make_filename(label))
    df = pd.DataFrame(leads, columns=OUTPUT_COLUMNS)
    df.to_excel(filepath, index=False, sheet_name="Leads")
    _style_excel(filepath, "Leads")
    print(f"  Excel saved: {filepath}")
    return filepath


def save_to_google_sheets(leads: list[dict], label: str = "Leads") -> str:
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError:
        logger.error("gspread not installed. Run: pip install gspread google-auth")
        return ""

    if not os.path.exists(GOOGLE_SHEETS_CREDS_FILE):
        logger.warning(f"Google credentials not found at '{GOOGLE_SHEETS_CREDS_FILE}'. Skipping.")
        return ""

    try:
        scopes = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = Credentials.from_service_account_file(GOOGLE_SHEETS_CREDS_FILE, scopes=scopes)
        client = gspread.authorize(creds)

        tab_name = f"{label[:50]} - {datetime.now().strftime('%Y-%m-%d %H:%M')}"

        try:
            spreadsheet = client.open(GOOGLE_SHEETS_NAME)
        except gspread.SpreadsheetNotFound:
            spreadsheet = client.create(GOOGLE_SHEETS_NAME)
            spreadsheet.share(None, perm_type="anyone", role="writer")
            print(f"  Created Google Sheet: {GOOGLE_SHEETS_NAME}")

        ws = spreadsheet.add_worksheet(title=tab_name, rows=len(leads) + 5, cols=len(OUTPUT_COLUMNS))
        rows = [[lead.get(col, "") for col in OUTPUT_COLUMNS] for lead in leads]
        ws.update([OUTPUT_COLUMNS] + rows)
        ws.format("A1:M1", {
            "backgroundColor": {"red": 0.12, "green": 0.31, "blue": 0.47},
            "textFormat": {"foregroundColor": {"red": 1, "green": 1, "blue": 1}, "bold": True},
            "horizontalAlignment": "CENTER",
        })

        url = f"https://docs.google.com/spreadsheets/d/{spreadsheet.id}"
        print(f"  Google Sheets: {url}")
        return url

    except Exception as e:
        logger.error(f"Google Sheets upload failed: {e}")
        return ""
