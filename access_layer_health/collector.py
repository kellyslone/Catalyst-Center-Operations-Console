"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    Access Layer Health - Collector

Description:
    Parsing and collection helpers for AP-to-switchport speed validation.

    This module contains the non-destructive parsing logic used to interpret:
    - show cdp neighbors detail
    - show interface status

    Later phases will add Catalyst Center switch scoping and live SSH collection.
    This first version intentionally focuses on testable parsing/build logic.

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

from access_layer_health.models import (
    canonical_ap_model,
    evaluate_speed_status,
    format_speed,
    get_ap_max_speed_mbps,
    get_port_capability_mbps,
    get_wifi_version,
    normalize_ap_model,
    normalize_interface_name,
    speed_text_to_mbps,
)


def parse_cdp_neighbors_detail(raw: str) -> list[dict[str, str]]:
    """
    Parse Cisco IOS-XE 'show cdp neighbors detail' output.

    Returns only AP-like neighbors.
    """
    neighbors: list[dict[str, str]] = []
    current: dict[str, str] = {}

    for line in raw.splitlines():
        line = line.rstrip()

        if line.startswith("-------------------------"):
            if current:
                neighbors.append(current)
                current = {}
            continue

        if "Device ID:" in line:
            current["device_id"] = line.split("Device ID:", 1)[1].strip()

        elif "IP address:" in line and "ip_address" not in current:
            current["ip_address"] = line.split("IP address:", 1)[1].strip()

        elif "Platform:" in line:
            platform = line.split("Platform:", 1)[1].strip().split(",", 1)[0].strip()
            current["platform"] = platform

        elif "Interface:" in line and "Port ID" in line:
            match = re.search(r"Interface:\s+(.+?),\s+Port ID", line)
            if match:
                current["local_interface"] = match.group(1).strip()

        elif "Port ID" in line:
            match = re.search(r"Port ID\s+\(outgoing port\):\s+(.+)", line)
            if match:
                current["remote_port_id"] = match.group(1).strip()

    if current:
        neighbors.append(current)

    ap_neighbors: list[dict[str, str]] = []

    for neighbor in neighbors:
        device_id = neighbor.get("device_id", "")
        platform = neighbor.get("platform", "")
        combined = f"{device_id} {platform}".upper()

        if (
            device_id.upper().startswith(("AP-", "WAP-"))
            or "AIR-AP" in combined
            or "C91" in combined
            or "CW91" in combined
            or "CATALYST 91" in combined
            or "AP" in platform.upper()
        ):
            ap_neighbors.append(neighbor)

    return ap_neighbors


def parse_interface_status(raw: str) -> dict[str, dict[str, str]]:
    """
    Parse Cisco IOS-XE 'show interface status' output.

    Returns a dictionary keyed by normalized interface name.
    """
    status_map: dict[str, dict[str, str]] = {}

    for line in raw.splitlines():
        line = line.rstrip()

        if not line.strip() or line.lower().startswith("port") or line.startswith("---"):
            continue

        parts = line.split()

        if len(parts) < 6:
            continue

        port = parts[0]
        status = parts[-5]
        vlan = parts[-4]
        duplex = parts[-3]
        speed = parts[-2]
        port_type = parts[-1]

        status_map[normalize_interface_name(port)] = {
            "raw_port": port,
            "status": status,
            "vlan": vlan,
            "duplex": duplex,
            "speed": speed,
            "type": port_type,
            "raw_line": line,
        }

    return status_map


def build_ap_rows_from_switch_output(
    switch: dict[str, Any],
    cdp_raw: str,
    interface_status_raw: str,
) -> list[dict[str, Any]]:
    """
    Build Access Layer Health AP rows from CDP and interface status output.

    This is the core non-destructive data model used by the web UI and XLSX.
    """
    ap_neighbors = parse_cdp_neighbors_detail(cdp_raw)
    status_map = parse_interface_status(interface_status_raw)

    rows: list[dict[str, Any]] = []
    switch_hostname = switch.get("hostname") or switch.get("management_ip") or ""

    for ap in ap_neighbors:
        local_int = ap.get("local_interface", "")
        short_int = normalize_interface_name(local_int)
        status_entry = status_map.get(short_int, {})

        raw_speed = status_entry.get("speed", "")
        actual_mbps = speed_text_to_mbps(raw_speed)

        ap_name = ap.get("device_id", "")
        ap_model = ap.get("platform", "")
        normalized_model = normalize_ap_model(ap_model)
        canonical_model = canonical_ap_model(ap_model)
        wifi_version = get_wifi_version(ap_model)
        ap_max_mbps = get_ap_max_speed_mbps(ap_model)
        port_capability_mbps = get_port_capability_mbps(local_int, actual_mbps)
        speed_status, effective_expected_mbps = evaluate_speed_status(
            actual_mbps,
            ap_max_mbps,
            port_capability_mbps,
        )

        rows.append({
            "AP Hostname": ap_name,
            "AP IP": ap.get("ip_address", ""),
            "AP Model": ap_model,
            "Normalized Model": normalized_model,
            "Canonical Model": canonical_model,
            "WiFi Version": wifi_version,
            "AP Max Speed": format_speed(ap_max_mbps),
            "Switch Hostname": switch_hostname,
            "Switch Management IP": switch.get("management_ip", ""),
            "Switch Platform": switch.get("platform", ""),
            "Switch Role": switch.get("role", ""),
            "Switch Site": switch.get("site", ""),
            "Switch Software Version": switch.get("software_version", ""),
            "Switch Serial Number": switch.get("serial_number", ""),
            "Switch Port": local_int,
            "Normalized Switch Port": short_int,
            "Remote Port ID": ap.get("remote_port_id", ""),
            "Port Status": status_entry.get("status", ""),
            "Port VLAN": status_entry.get("vlan", ""),
            "Port Duplex": status_entry.get("duplex", ""),
            "Port Speed": format_speed(actual_mbps),
            "Raw Port Speed": raw_speed,
            "Port Type": status_entry.get("type", ""),
            "Port Capability": format_speed(port_capability_mbps),
            "Effective Expected Speed": format_speed(effective_expected_mbps),
            "Meets Expected Speed": speed_status,
            "Mapping Source": "CDP",
            "Raw Interface Status Line": status_entry.get("raw_line", ""),
        })

    return rows
