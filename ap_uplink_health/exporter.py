"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    AP Uplink Health - XLSX Exporter

Description:
    Creates Excel workbooks for AP Uplink Health AP speed validation results.

Author:
    Kelly Slone
    Associate Director, Network Operations

Email:
    kelly.slone@marshall.edu

LinkedIn:
    https://www.linkedin.com/in/kelly-slone-57369484/

Version:
    1.1.0-dev

License:
    MIT
==============================================================================
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ap_uplink_health.analyzer import analyze_rows, build_summary


HEADER_FILL = PatternFill(start_color="D9EAF7", end_color="D9EAF7", fill_type="solid")
PASS_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
AP_FILL = PatternFill(start_color="FF9999", end_color="FF9999", fill_type="solid")
BELOW_1G_FILL = PatternFill(start_color="D00000", end_color="D00000", fill_type="solid")
CABLE_FILL = PatternFill(start_color="F4B183", end_color="F4B183", fill_type="solid")
PORT_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
UNKNOWN_FILL = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
BOLD_FONT = Font(bold=True)
WHITE_BOLD_FONT = Font(color="FFFFFF", bold=True)


AP_HEADERS = [
    "Health Bucket",
    "Interactive Action Eligible",
    "Recommended Action",
    "AP Hostname",
    "AP IP",
    "AP Model",
    "Normalized Model",
    "Canonical Model",
    "WiFi Version",
    "AP Max Speed",
    "Switch Hostname",
    "Switch Management IP",
    "Switch Platform",
    "Switch Role",
    "Switch Site",
    "Switch Software Version",
    "Switch Serial Number",
    "Switch Port",
    "Normalized Switch Port",
    "Remote Port ID",
    "Port Status",
    "Port VLAN",
    "Port Duplex",
    "Port Speed",
    "Raw Port Speed",
    "Port Type",
    "Port Capability",
    "Effective Expected Speed",
    "Meets Expected Speed",
    "Mapping Source",
    "Raw Interface Status Line",
]

DIAG_HEADERS = [
    "AP Hostname",
    "AP IP",
    "AP Model",
    "WiFi Version",
    "Switch Hostname",
    "Switch Port",
    "Port Speed",
    "AP Max Speed",
    "Port Capability",
    "Effective Expected Speed",
    "Meets Expected Speed",
    "Interface Health",
    "Interface Summary",
    "Line State",
    "Negotiated Duplex",
    "Negotiated Speed",
    "Input Errors",
    "CRC Errors",
    "Output Errors",
    "Collisions",
    "TDR Health",
    "TDR Failed Pairs",
    "TDR Fault Location",
    "TDR Interpretation",
    "TDR Notes",
    "Overall Diagnostic Result",
    "Operator Summary",
    "Raw Show Interface",
    "Raw Counters Errors",
    "Raw TDR",
]

FAILURE_HEADERS = [
    "Switch Hostname",
    "Switch Management IP",
    "Switch Platform",
    "Switch Role",
    "Switch Site",
    "Failure",
]


def autosize(ws) -> None:
    for column_cells in ws.columns:
        max_length = 0
        letter = get_column_letter(column_cells[0].column)

        for cell in column_cells:
            value = "" if cell.value is None else str(cell.value)
            max_length = max(max_length, len(value))

        ws.column_dimensions[letter].width = min(max_length + 3, 80)


def format_sheet(ws) -> None:
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = BOLD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    autosize(ws)


def highlight_ap_row(ws, row_number: int, headers: list[str]) -> None:
    if "Health Bucket" not in headers:
        return

    bucket_col = headers.index("Health Bucket") + 1
    bucket = ws.cell(row=row_number, column=bucket_col).value

    fill = None
    font = None

    if bucket == "Passed":
        fill = PASS_FILL
    elif bucket == "AP Suspected":
        fill = AP_FILL
    elif bucket == "Below 1G":
        fill = BELOW_1G_FILL
        font = WHITE_BOLD_FONT
    elif bucket == "Cable/Path":
        fill = CABLE_FILL
    elif bucket == "Port Bottleneck":
        fill = PORT_FILL
    elif bucket == "Unknown":
        fill = UNKNOWN_FILL

    if not fill:
        return

    for col in range(1, ws.max_column + 1):
        ws.cell(row=row_number, column=col).fill = fill
        if font:
            ws.cell(row=row_number, column=col).font = font


def add_sheet(
    wb: Workbook,
    title: str,
    headers: list[str],
    rows: list[dict[str, Any]],
    highlight: bool = True,
) -> None:
    ws = wb.create_sheet(title[:31])
    ws.append(headers)

    for row in rows:
        ws.append([row.get(header, "") for header in headers])

    if highlight:
        for row_number in range(2, ws.max_row + 1):
            highlight_ap_row(ws, row_number, headers)

    format_sheet(ws)


def create_ap_uplink_health_workbook(
    output_dir: Path,
    ap_rows: list[dict[str, Any]],
    failures: list[dict[str, Any]] | None = None,
    diagnostics: list[dict[str, Any]] | None = None,
    generated_at: datetime | None = None,
) -> Path:
    failures = failures or []
    diagnostics = diagnostics or []
    generated_at = generated_at or datetime.now()

    output_dir.mkdir(parents=True, exist_ok=True)

    analyzed_rows = analyze_rows(ap_rows)
    summary = build_summary(ap_rows, failures)

    timestamp = generated_at.strftime("%Y%m%d-%H%M%S")
    output_file = output_dir / f"ccoc-ap-uplink-health-{timestamp}.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    summary_rows = [
        ["Generated", generated_at.strftime("%Y-%m-%d %H:%M:%S")],
        ["Total APs", summary["total_aps"]],
        ["Passed", summary["passed"]],
        ["AP Suspected", summary["ap_suspected"]],
        ["Below 1G", summary["below_1g"]],
        ["Cable/Path", summary["cable_path"]],
        ["Port Bottleneck", summary["port_bottleneck"]],
        ["Unknown", summary["unknown"]],
        ["Switch Failures", summary["switch_failures"]],
        ["Interactive Targets", summary["interactive_targets"]],
        ["Diagnostics", len(diagnostics)],
    ]

    for row in summary_rows:
        ws.append(row)

    format_sheet(ws)

    add_sheet(wb, "All APs", AP_HEADERS, analyzed_rows)
    add_sheet(wb, "AP Suspected", AP_HEADERS, [r for r in analyzed_rows if r.get("Health Bucket") == "AP Suspected"])
    add_sheet(wb, "Below 1G", AP_HEADERS, [r for r in analyzed_rows if r.get("Health Bucket") == "Below 1G"])
    add_sheet(wb, "Cable Path", AP_HEADERS, [r for r in analyzed_rows if r.get("Health Bucket") == "Cable/Path"])
    add_sheet(wb, "Port Bottleneck", AP_HEADERS, [r for r in analyzed_rows if r.get("Health Bucket") == "Port Bottleneck"])
    add_sheet(wb, "Unknown", AP_HEADERS, [r for r in analyzed_rows if r.get("Health Bucket") == "Unknown"])

    add_sheet(wb, "Diagnostics", DIAG_HEADERS, diagnostics, highlight=False)
    add_sheet(wb, "Switch Failures", FAILURE_HEADERS, failures, highlight=False)

    wb.save(output_file)
    return output_file


WORKLIST_HEADERS = [
    "Priority",
    "AP Hostname",
    "Switch Hostname",
    "Switch Port",
    "Port Speed",
    "Effective Expected Speed",
    "Initial Bucket",
    "Interface Health",
    "TDR Health",
    "TDR Fault Location",
    "Overall Diagnostic Result",
    "Bounce Candidate",
    "Recommended Next Step",
    "Operator Summary",
    "Assigned To",
    "Field Notes",
    "Resolved",
]


def create_access_layer_worklist_workbook(
    output_dir: Path,
    ap_rows: list[dict[str, Any]],
    diagnostics: list[dict[str, Any]] | None = None,
    generated_at: datetime | None = None,
) -> Path:
    """
    Create a technician-focused AP Uplink Health worklist workbook.

    This workbook is intentionally smaller than the full report. It is designed
    for field follow-up after AP speed validation and diagnostics/TDR.
    """
    diagnostics = diagnostics or []
    generated_at = generated_at or datetime.now()
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = generated_at.strftime("%Y%m%d-%H%M%S")
    output_file = output_dir / f"ccoc-access-layer-worklist-{timestamp}.xlsx"

    analyzed_rows = analyze_rows(ap_rows)

    diagnostics_by_key = {}
    for row in diagnostics:
        key = "|".join([
            str(row.get("AP Hostname", "")),
            str(row.get("Switch Hostname", "")),
            str(row.get("Switch Port", "")),
        ])
        diagnostics_by_key[key] = row

    work_rows = []

    for row in analyzed_rows:
        bucket = row.get("Health Bucket", "")

        # Worklist focuses on issues, not healthy APs.
        if bucket == "Passed":
            continue

        key = "|".join([
            str(row.get("AP Hostname", "")),
            str(row.get("Switch Hostname", "")),
            str(row.get("Switch Port", "")),
        ])

        diag = diagnostics_by_key.get(key, {})

        if bucket == "Below 1G":
            priority = "1 - Immediate"
        elif diag.get("Bounce Candidate") == "Yes":
            priority = "2 - Bounce Candidate"
        elif bucket == "AP Suspected":
            priority = "3 - Diagnostics Needed"
        elif bucket in {"Cable/Path", "Port Bottleneck"}:
            priority = "4 - Field Review"
        else:
            priority = "5 - Review"

        if diag.get("Bounce Candidate") == "Yes":
            next_step = "Bounce AP switchport, then recheck negotiated speed."
        elif diag.get("TDR Health") == "Fail":
            next_step = "Open cabling/field ticket and review fault location."
        elif bucket == "Below 1G":
            next_step = "Prioritize physical-layer review: patch cable, jack, horizontal cabling, AP uplink."
        elif bucket == "Port Bottleneck":
            next_step = "Review switchport capability. Move AP to mGig/10G if required."
        elif bucket == "AP Suspected":
            next_step = "Run diagnostics/TDR before bounce or hardware replacement."
        else:
            next_step = row.get("Recommended Action", "Review.")

        work_rows.append({
            "Priority": priority,
            "AP Hostname": row.get("AP Hostname", ""),
            "Switch Hostname": row.get("Switch Hostname", ""),
            "Switch Port": row.get("Switch Port", ""),
            "Port Speed": row.get("Port Speed", ""),
            "Effective Expected Speed": row.get("Effective Expected Speed", ""),
            "Initial Bucket": bucket,
            "Interface Health": diag.get("Interface Health", ""),
            "TDR Health": diag.get("TDR Health", ""),
            "TDR Fault Location": diag.get("TDR Fault Location", ""),
            "Overall Diagnostic Result": diag.get("Overall Diagnostic Result", ""),
            "Bounce Candidate": diag.get("Bounce Candidate", "No"),
            "Recommended Next Step": next_step,
            "Operator Summary": diag.get("Operator Summary", row.get("Recommended Action", "")),
            "Assigned To": "",
            "Field Notes": "",
            "Resolved": "",
        })

    work_rows = sorted(work_rows, key=lambda r: (r.get("Priority", ""), r.get("Switch Hostname", ""), r.get("Switch Port", "")))

    wb = Workbook()
    ws = wb.active
    ws.title = "Field Worklist"

    ws.append(WORKLIST_HEADERS)
    for row in work_rows:
        ws.append([row.get(header, "") for header in WORKLIST_HEADERS])

    format_sheet(ws)

    summary = wb.create_sheet("Summary")
    summary.append(["Generated", generated_at.strftime("%Y-%m-%d %H:%M:%S")])
    summary.append(["Worklist Items", len(work_rows)])
    summary.append(["Diagnostics Included", len(diagnostics)])
    summary.append(["Purpose", "Field follow-up for AP Uplink Health AP speed findings"])
    format_sheet(summary)

    wb.save(output_file)
    return output_file
