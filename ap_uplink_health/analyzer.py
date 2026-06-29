"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    AP Uplink Health - Analyzer

Description:
    Classifies AP speed validation rows into operational buckets used by the
    AP Uplink Health UI and XLSX export.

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

from collections import Counter
from typing import Any


AP_SUSPECTED = "No - AP"
PORT_BOTTLENECK = "No - Port"
CABLE_PATH = "No - Cable/Path"
UNKNOWN = "Unknown"
PASSED = "Yes"


def is_below_1g(row: dict[str, Any]) -> bool:
    return row.get("Port Speed") in {"100 Mbps", "10 Mbps"}


def is_ap_suspected(row: dict[str, Any]) -> bool:
    return row.get("Meets Expected Speed") == AP_SUSPECTED


def classify_row(row: dict[str, Any]) -> str:
    status = row.get("Meets Expected Speed", "")

    if is_below_1g(row):
        return "Below 1G"

    if status == PASSED:
        return "Passed"

    if status == AP_SUSPECTED:
        return "AP Suspected"

    if status == PORT_BOTTLENECK:
        return "Port Bottleneck"

    if status == CABLE_PATH:
        return "Cable/Path"

    return "Unknown"


def add_analysis_fields(row: dict[str, Any]) -> dict[str, Any]:
    analyzed = dict(row)
    bucket = analyzed.get("Health Bucket") or classify_row(analyzed)

    analyzed["Health Bucket"] = bucket
    analyzed["Interactive Action Eligible"] = "Yes" if bucket == "AP Suspected" else "No"

    if bucket == "AP Suspected":
        analyzed["Recommended Action"] = "Run interface diagnostics and TDR. Review AP uplink negotiation."
    elif bucket == "Below 1G":
        analyzed["Recommended Action"] = "Immediate physical-layer review. Check patch cable, jack, and AP uplink path."
    elif bucket == "Cable/Path":
        analyzed["Recommended Action"] = "Report likely cable/path issue. Dispatch cabling review if confirmed."
    elif bucket == "Port Bottleneck":
        analyzed["Recommended Action"] = "Switchport capability limits AP uplink. Move AP to suitable mGig/10G port if required."
    elif bucket == "Passed":
        analyzed["Recommended Action"] = "No action."
    else:
        analyzed["Recommended Action"] = "Review model, speed parsing, CDP mapping, and interface status."

    return analyzed


def analyze_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [add_analysis_fields(row) for row in rows]


def build_summary(rows: list[dict[str, Any]], failures: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    failures = failures or []
    analyzed = analyze_rows(rows)
    buckets = Counter(row.get("Health Bucket", "Unknown") for row in analyzed)

    return {
        "total_aps": len(analyzed),
        "passed": buckets.get("Passed", 0),
        "ap_suspected": buckets.get("AP Suspected", 0),
        "below_1g": buckets.get("Below 1G", 0),
        "cable_path": buckets.get("Cable/Path", 0),
        "port_bottleneck": buckets.get("Port Bottleneck", 0),
        "unknown": buckets.get("Unknown", 0),
        "switch_failures": len(failures),
        "interactive_targets": len([row for row in analyzed if row.get("Interactive Action Eligible") == "Yes"]),
    }


def filter_interactive_targets(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in analyze_rows(rows) if row.get("Interactive Action Eligible") == "Yes"]
