"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Author:
    Kelly Slone
    Associate Director, Network Operations

Email:
    kelly.slone@marshall.edu

LinkedIn:
    https://www.linkedin.com/in/kelly-slone-57369484/

Version:
    v0.7.0-beta

License:
    MIT

Copyright (c) 2026 Kelly Slone
==============================================================================
"""

import re
from datetime import datetime

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import state
from classification import confidence_score, engineering_summary, recommendation
from config_loader import RESULTS_DIR
from jobs import log_activity, set_last_action


PREFERRED_COLUMNS = [
    "Hostname", "Management IP", "Device Class", "Platform", "Serial Number",
    "Software Version", "Reachability", "Last Seen", "Collection Status", "Site",
    "Delete Candidate", "Confidence", "Engineering Summary", "Connected Switch",
    "Connected Port", "Port Description", "Switchport Config Summary", "Connection Source",
    "Ethernet MAC", "Base Radio MAC", "Known AP MACs", "Known AP MAC Labels",
    "Expected MAC", "Port Status", "PoE Status", "PoE Device", "PoE Clue",
    "Port Speed", "Seen MAC", "MAC Match", "MAC Match Reason", "Seen IP", "Seen DNS",
    "Current Device Name", "Current Device Platform", "Current Device Type",
    "Current Device Reachability", "Replacement AP Detected", "New AP Default Name",
    "Validation Notes", "Source CatCenter", "Device ID", "Device Key",
]


def export_excel(rows):
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    output_file = RESULTS_DIR / f"catcenter_ap_recovery_console_{timestamp}.xlsx"
    df = pd.DataFrame(rows)

    for col in PREFERRED_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    if not df.empty:
        df["Recommendation"] = df.apply(lambda r: recommendation(r.to_dict()), axis=1)
        df["Confidence"] = df.apply(lambda r: confidence_score(r.to_dict()), axis=1)
        df["Engineering Summary"] = df.apply(lambda r: engineering_summary(r.to_dict()), axis=1)
    else:
        df["Recommendation"] = ""

    df = df[["Recommendation"] + PREFERRED_COLUMNS]

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="AP Recovery", index=False)

        summary = [
            {"Metric": "Unreachable APs", "Value": len(df)},
            {"Metric": "Ports Found", "Value": len(df[~df["Connected Port"].isin(["", "Not Found", "Unknown Switch Port"])]) if not df.empty else 0},
            {"Metric": "Known MAC Matches", "Value": len(df[df["MAC Match"] == "Known AP MAC Match"]) if not df.empty else 0},
            {"Metric": "Replacement APs", "Value": len(df[df["Recommendation"] == "Replacement AP Found"]) if not df.empty else 0},
            {"Metric": "New AP Default Names", "Value": len(df[df["Recommendation"] == "Provision New AP"]) if not df.empty else 0},
            {"Metric": "IEEE PD Clues", "Value": len(df[df["PoE Device"] == "IEEE PD"]) if not df.empty else 0},
            {"Metric": "Suggested Deletes", "Value": len(df[df["Delete Candidate"] == "Yes"]) if not df.empty else 0},
        ]
        pd.DataFrame(summary).to_excel(writer, sheet_name="Summary", index=False)

        if not df.empty:
            df.groupby("Recommendation").size().reset_index(name="Count").sort_values("Count", ascending=False).to_excel(writer, sheet_name="Recommendation Summary", index=False)
            df.groupby("Platform").size().reset_index(name="Count").sort_values("Count", ascending=False).to_excel(writer, sheet_name="Model Summary", index=False)
            df.groupby("PoE Device").size().reset_index(name="Count").sort_values("Count", ascending=False).to_excel(writer, sheet_name="PoE Summary", index=False)

            for state_name in [
                "Bounce Recommended", "Replacement AP Found", "Provision New AP",
                "IEEE PD Bounce", "Wrong Device Connected", "Check cabling/PoE",
                "Find Port", "Delete Stale Record", "Review",
            ]:
                subset = df[df["Recommendation"] == state_name]
                if not subset.empty:
                    sheet_name = re.sub(r"[^A-Za-z0-9 ]", "", state_name)[:31]
                    subset.to_excel(writer, sheet_name=sheet_name, index=False)

        pd.DataFrame(state.ACTIVITY_LOG).to_excel(writer, sheet_name="Activity Log", index=False)

        for ws in writer.book.worksheets:
            style_worksheet(ws)

    state.LAST_EXPORT_FILE = str(output_file)
    message = f"XLSX export written to {output_file}"
    set_last_action(message)
    log_activity("Export XLSX", message)
    return output_file


def autosize_columns(ws):
    for column_cells in ws.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            value_length = len(str(cell.value)) if cell.value is not None else 0
            max_length = max(max_length, value_length)
        ws.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 55)


def style_worksheet(ws):
    header_fill = PatternFill(start_color="00AC3E", end_color="00AC3E", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    autosize_columns(ws)
