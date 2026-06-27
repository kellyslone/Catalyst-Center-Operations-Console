"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    Access Layer Health - Diagnostics

Description:
    Parses interface health and TDR output into operator-friendly pass/fail
    results. This module does not initiate live diagnostics yet; it only
    interprets command output.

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

import re
from typing import Any


def _first_int(pattern: str, text: str) -> int | None:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def parse_interface_errors(show_interface_raw: str, counters_errors_raw: str = "") -> dict[str, Any]:
    """
    Parse interface error indicators from show interface and counters output.
    """
    text = show_interface_raw or ""

    input_errors = _first_int(r"(\d+)\s+input errors", text)
    crc_errors = _first_int(r"(\d+)\s+CRC", text)
    output_errors = _first_int(r"(\d+)\s+output errors", text)
    collisions = _first_int(r"(\d+)\s+collisions", text)

    duplex = ""
    speed = ""
    line_state = ""

    for line in text.splitlines():
        stripped = line.strip()

        if "line protocol" in stripped:
            line_state = stripped

        if "duplex" in stripped.lower() and "bit" in stripped.lower():
            parts = [x.strip() for x in stripped.split(",")]
            for part in parts:
                lower = part.lower()
                if "duplex" in lower:
                    duplex = part
                if "bit" in lower or "bps" in lower:
                    speed = part

    issue_flags = []

    for label, value in [
        ("Input Errors", input_errors),
        ("CRC Errors", crc_errors),
        ("Output Errors", output_errors),
        ("Collisions", collisions),
    ]:
        if value and value > 0:
            issue_flags.append(label)

    if issue_flags:
        status = "Fail"
        summary = "Interface counters show errors: " + ", ".join(issue_flags)
    else:
        status = "Pass"
        summary = "No interface error counters detected in parsed output."

    if "half-duplex" in duplex.lower():
        status = "Fail"
        summary = "Half-duplex detected. Duplex mismatch or negotiation issue suspected."

    return {
        "Interface Health": status,
        "Interface Summary": summary,
        "Line State": line_state,
        "Negotiated Duplex": duplex,
        "Negotiated Speed": speed,
        "Input Errors": "" if input_errors is None else input_errors,
        "CRC Errors": "" if crc_errors is None else crc_errors,
        "Output Errors": "" if output_errors is None else output_errors,
        "Collisions": "" if collisions is None else collisions,
        "Raw Show Interface": show_interface_raw,
        "Raw Counters Errors": counters_errors_raw,
    }


def parse_tdr_output(raw_tdr: str) -> dict[str, Any]:
    """
    Parse Cisco cable diagnostics TDR output.

    Returns pass/fail plus suspected fault location:
    - Switch End
    - AP End
    - Mixed
    - Unknown
    """
    result = {
        "TDR Health": "Unknown",
        "TDR Failed Pairs": "",
        "TDR Fault Location": "",
        "TDR Interpretation": "",
        "TDR Notes": "",
        "Raw TDR": raw_tdr or "",
    }

    if not raw_tdr:
        result["TDR Interpretation"] = "No TDR output returned."
        result["TDR Notes"] = "No TDR output returned."
        return result

    failed_pairs: list[str] = []
    unknown_pairs: list[str] = []
    normal_pairs: list[str] = []
    notes: list[str] = []
    locations: set[str] = set()

    pair_pattern = re.compile(
        r"Pair\s+([A-D])\s+(\d+|N/A)\s+\+/-\s+\d+\s+meters\s+(?:Pair\s+[A-D]|N/A)\s+(.+)",
        re.IGNORECASE,
    )

    for line in raw_tdr.splitlines():
        stripped = line.strip()
        match = pair_pattern.search(stripped)

        if not match:
            continue

        pair = match.group(1).upper()
        length_raw = match.group(2).upper()
        status = match.group(3).strip()
        status_lower = status.lower()

        length_m = None
        if length_raw != "N/A":
            try:
                length_m = int(length_raw)
            except ValueError:
                length_m = None

        location = "Unknown"
        if length_m is not None:
            location = "Switch End" if length_m <= 5 else "AP End"

        if "normal" in status_lower:
            normal_pairs.append(pair)
            notes.append(f"Pair {pair}: Normal")

        elif (
            "not supported" in status_lower
            or "not completed" in status_lower
            or length_raw == "N/A"
        ):
            unknown_pairs.append(pair)
            notes.append(f"Pair {pair}: {status} ({length_raw})")

        elif any(bad in status_lower for bad in ["open", "short", "crosstalk", "impedance", "fail", "fault"]):
            failed_pairs.append(pair)
            locations.add(location)
            if length_m is None:
                notes.append(f"Pair {pair}: {status} at unknown distance")
            else:
                notes.append(f"Pair {pair}: {status} at {location} ({length_m}m)")

        else:
            unknown_pairs.append(pair)
            notes.append(f"Pair {pair}: {status} ({length_raw})")

    if failed_pairs:
        result["TDR Health"] = "Fail"
        result["TDR Failed Pairs"] = ",".join(failed_pairs)

        if len(locations) == 1:
            result["TDR Fault Location"] = next(iter(locations))
        elif len(locations) > 1:
            result["TDR Fault Location"] = "Mixed"
        else:
            result["TDR Fault Location"] = "Unknown"

        if result["TDR Fault Location"] == "Switch End":
            result["TDR Interpretation"] = "Cable fault appears close to the switch side."
        elif result["TDR Fault Location"] == "AP End":
            result["TDR Interpretation"] = "Cable fault appears closer to the AP/drop side."
        elif result["TDR Fault Location"] == "Mixed":
            result["TDR Interpretation"] = "Multiple cable pairs indicate faults at different distances."
        else:
            result["TDR Interpretation"] = "Cable fault detected, but location could not be determined."

    elif unknown_pairs:
        result["TDR Health"] = "Unknown"
        result["TDR Failed Pairs"] = ",".join(unknown_pairs)
        result["TDR Fault Location"] = "Unknown"
        result["TDR Interpretation"] = "TDR result could not be confidently interpreted."

    elif normal_pairs:
        result["TDR Health"] = "Pass"
        result["TDR Fault Location"] = "None"
        result["TDR Interpretation"] = "TDR reports normal cable pairs."

    else:
        result["TDR Health"] = "Unknown"
        result["TDR Fault Location"] = "Unknown"
        result["TDR Interpretation"] = "No parseable TDR pair results found."
        notes.append("No parseable pair results found.")

    result["TDR Notes"] = " | ".join(notes)
    return result


def build_diagnostic_result(
    target: dict[str, Any],
    show_interface_raw: str,
    counters_errors_raw: str,
    raw_tdr: str,
) -> dict[str, Any]:
    """
    Combine AP target metadata, interface parsing, and TDR parsing.
    """
    interface_result = parse_interface_errors(show_interface_raw, counters_errors_raw)
    tdr_result = parse_tdr_output(raw_tdr)

    combined = {
        "AP Hostname": target.get("AP Hostname", ""),
        "AP IP": target.get("AP IP", ""),
        "AP Model": target.get("AP Model", ""),
        "WiFi Version": target.get("WiFi Version", ""),
        "Switch Hostname": target.get("Switch Hostname", ""),
        "Switch Port": target.get("Switch Port", ""),
        "Port Speed": target.get("Port Speed", ""),
        "AP Max Speed": target.get("AP Max Speed", ""),
        "Port Capability": target.get("Port Capability", ""),
        "Effective Expected Speed": target.get("Effective Expected Speed", ""),
        "Meets Expected Speed": target.get("Meets Expected Speed", ""),
    }

    combined.update(interface_result)
    combined.update(tdr_result)

    if combined.get("Interface Health") == "Pass" and combined.get("TDR Health") == "Pass":
        combined["Overall Diagnostic Result"] = "Pass"
        combined["Bounce Candidate"] = "Yes"
        combined["Operator Summary"] = "Interface counters and TDR passed. AP-side negotiation issue remains suspected. Bounce candidate."
    elif combined.get("TDR Health") == "Fail":
        combined["Overall Diagnostic Result"] = "Fail"
        combined["Operator Summary"] = combined.get("TDR Interpretation", "")
    elif combined.get("Interface Health") == "Fail":
        combined["Overall Diagnostic Result"] = "Fail"
        combined["Operator Summary"] = combined.get("Interface Summary", "")
    else:
        combined["Overall Diagnostic Result"] = "Unknown"
        combined["Operator Summary"] = "Diagnostics did not produce a clear pass/fail result."

    return combined
