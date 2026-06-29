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

import json
import re
import socket
import time

import state
from classification import (
    is_ap_like_record,
    is_default_ap_name,
    known_mac_label,
    recommendation,
    refresh_derived_fields,
)
from jobs import job_append
from utils import normalize_mac, safe_get

try:
    from netmiko import ConnectHandler
except ImportError:
    ConnectHandler = None


def switch_connect(hostname):
    if ConnectHandler is None:
        raise RuntimeError("netmiko is not installed. Run: pip install netmiko")

    return ConnectHandler(
        device_type="cisco_ios",
        host=hostname,
        username=state.CAT_USERNAME,
        password=state.CAT_PASSWORD,
        timeout=20,
        conn_timeout=15,
        auth_timeout=15,
        banner_timeout=15,
        fast_cli=False,
    )


def shorten_interface(interface):
    mapping = {
        "TwentyFiveGigE": "Twe",
        "TenGigabitEthernet": "Te",
        "GigabitEthernet": "Gi",
        "FastEthernet": "Fa",
        "FortyGigabitEthernet": "Fo",
        "HundredGigE": "Hu",
    }
    out = str(interface)
    for long, short in mapping.items():
        out = out.replace(long, short)
    return out


def parse_mac_from_interface(output):
    candidates = re.findall(r"([0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4})", output)
    if not candidates:
        candidates = re.findall(r"([0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2})", output)
    return normalize_mac(candidates[0]) if candidates else ""


def parse_interface_status(output, interface):
    short = shorten_interface(interface)
    for line in output.splitlines():
        l = line.lower()
        if l.startswith(interface.lower()) or l.startswith(short.lower()):
            parts = line.split()
            if len(parts) >= 2:
                return " ".join(parts[-2:])
    if "notconnect" in output.lower():
        return "notconnect"
    if "connected" in output.lower():
        return "connected"
    return ""


def parse_interface_description(output, interface):
    short = shorten_interface(interface)
    for line in output.splitlines():
        if line.lower().startswith(short.lower()) or line.lower().startswith(interface.lower()):
            parts = line.split()
            if len(parts) >= 4:
                return " ".join(parts[3:])
    return ""


def parse_switchport_config(output):
    interesting = []
    for line in output.splitlines():
        clean = line.strip()
        if clean.startswith(("description ", "switchport ", "ip access-group", "authentication ", "mab", "dot1x", "power inline")):
            interesting.append(clean)
    return " | ".join(interesting[:12])


def parse_poe_output(output, interface):
    short = shorten_interface(interface)
    matching_line = ""

    for line in output.splitlines():
        if short.lower() in line.lower() or interface.lower() in line.lower():
            matching_line = line.strip()
            break

    search_text = matching_line if matching_line else output
    search_l = search_text.lower()

    poe_status = "No/Unknown PoE"
    poe_device = "Unknown"
    poe_clue = ""

    if re.search(r"\b(on|power\s+on|ieee|air-|cisco|pd)\b", search_l, re.I):
        poe_status = "Power Seen"

    if "ieee pd" in search_l or re.search(r"\bieee\b", search_l):
        poe_device = "IEEE PD"
        poe_clue = "IEEE PD detected - AP may be powered but not identified; bounce is often worth trying."
    elif re.search(r"air-|cisco\s+ap|c91|cw91|ap\d{4}", search_l, re.I):
        poe_device = "Cisco AP Detected"
        poe_clue = "Switch recognizes AP-like PoE device."
    elif re.search(r"\bpd\b", search_l):
        poe_device = "Generic PD"
        poe_clue = "Generic powered device detected."
    elif "off" in search_l or "n/a" in search_l:
        poe_device = "No Powered Device"
        poe_clue = "No useful PoE device detected."

    return poe_status, poe_device, poe_clue


def parse_arp_for_mac(output, mac):
    if not mac:
        return ""
    compact = re.sub(r"[^0-9a-fA-F]", "", mac).lower()
    for line in output.splitlines():
        line_compact = re.sub(r"[^0-9a-fA-F]", "", line).lower()
        if compact in line_compact:
            ip_match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
            if ip_match:
                return ip_match.group(1)
    return ""


def reverse_dns(ip):
    if not ip or ip in ("No ARP Entry", "Not Found"):
        return ""
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""


def update_current_device_from_seen_mac(row, seen_mac):
    seen = normalize_mac(seen_mac)
    current_device = state.ALL_DEVICE_INDEX_BY_MAC.get(seen, {})

    if not current_device:
        return

    current_name = safe_get(current_device, "hostname", "name", default="")
    current_platform = safe_get(current_device, "platformId", "platform", default="")
    current_type = safe_get(current_device, "type", "family", default="")
    current_reachability = safe_get(current_device, "reachabilityStatus", "reachability", default="")

    row["Current Device Name"] = current_name
    row["Current Device Platform"] = current_platform
    row["Current Device Type"] = current_type
    row["Current Device Reachability"] = current_reachability

    known_macs = set(m.strip() for m in row.get("Known AP MACs", "").split(",") if m.strip())

    if seen not in known_macs and is_ap_like_record(current_device):
        row["Replacement AP Detected"] = "Yes"

    if is_default_ap_name(current_name):
        row["New AP Default Name"] = "Yes"


def validate_switchport(row, job_id=None, index=None, total=None):
    switch = row.get("Connected Switch", "")
    port = row.get("Connected Port", "")
    hostname = row.get("Hostname", "")
    prefix = f"[{index}/{total}] " if index and total else ""

    job_append(job_id, f"{prefix}{hostname}: validating switch={switch}, port={port}")

    if not switch or switch in ("Not Found", "Unknown Switch"):
        row["Validation Notes"] = "No switch found."
        refresh_derived_fields(row)
        job_append(job_id, f"{prefix}{hostname}: skipped - no switch found")
        return row

    if not port or port in ("Not Found", "Unknown Port", "Unknown Switch Port"):
        row["Validation Notes"] = "No usable switchport found."
        refresh_derived_fields(row)
        job_append(job_id, f"{prefix}{hostname}: skipped - no usable switchport found")
        return row

    short_port = shorten_interface(port)

    try:
        job_append(job_id, f"{prefix}{hostname}: SSH connecting to {switch}")
        conn = switch_connect(switch)

        status_output = conn.send_command(f"show interfaces status | include {short_port}", read_timeout=20)
        desc_output = conn.send_command(f"show interfaces description | include {short_port}", read_timeout=20)
        config_output = conn.send_command(f"show running-config interface {short_port}", read_timeout=20)
        poe_output = conn.send_command(f"show power inline {short_port}", read_timeout=20)
        mac_output = conn.send_command(f"show mac address-table interface {short_port}", read_timeout=20)
        arp_output = conn.send_command("show ip arp", read_timeout=30)

        conn.disconnect()

        seen_mac = parse_mac_from_interface(mac_output)
        known_macs = set(m.strip() for m in row.get("Known AP MACs", "").split(",") if m.strip())

        if seen_mac and seen_mac in known_macs:
            mac_match = "Known AP MAC Match"
            mac_match_reason = f"{known_mac_label(row, seen_mac)} matched"
        elif seen_mac:
            mac_match = "Different Device"
            mac_match_reason = "Seen MAC is not in known AP MAC identity list"
        else:
            mac_match = "No MAC"
            mac_match_reason = "No MAC seen on switchport"

        seen_ip = parse_arp_for_mac(arp_output, seen_mac)
        dns = reverse_dns(seen_ip) if seen_ip else ""
        poe_status, poe_device, poe_clue = parse_poe_output(poe_output, short_port)

        row["Port Description"] = parse_interface_description(desc_output, short_port)
        row["Switchport Config Summary"] = parse_switchport_config(config_output)
        row["Port Status"] = parse_interface_status(status_output, short_port) or "Unknown"
        row["PoE Status"] = poe_status
        row["PoE Device"] = poe_device
        row["PoE Clue"] = poe_clue

        speed_match = re.search(r"\b(a-)?(10|100|1000|2500|5000|10000|25000)\b", status_output)
        row["Port Speed"] = speed_match.group(0) if speed_match else "Unknown"

        row["Seen MAC"] = seen_mac or "No MAC"
        row["MAC Match"] = mac_match
        row["MAC Match Reason"] = mac_match_reason
        row["Seen IP"] = seen_ip or "No ARP Entry"
        row["Seen DNS"] = dns or ""

        if seen_mac:
            update_current_device_from_seen_mac(row, seen_mac)

        row["Validation Notes"] = "Validated by SSH"
        refresh_derived_fields(row)

        job_append(job_id, f"{prefix}{hostname}: complete - state={recommendation(row)}, confidence={row['Confidence']}%, match={row['MAC Match Reason']}, seen={row['Seen MAC']}")

    except Exception as exc:
        row["Validation Notes"] = f"Validation failed: {exc}"
        refresh_derived_fields(row)
        job_append(job_id, f"{prefix}{hostname}: validation failed - {exc}")

    return row


def bounce_switchport(row, delay_seconds=10, job_id=None, index=None, total=None):
    switch = row.get("Connected Switch", "")
    port = row.get("Connected Port", "")
    hostname = row.get("Hostname", "")
    prefix = f"[{index}/{total}] " if index and total else ""

    if not switch or switch in ("Not Found", "Unknown Switch"):
        return False, "No switch found."

    if not port or port in ("Not Found", "Unknown Port", "Unknown Switch Port"):
        return False, "No usable switchport found."

    short_port = shorten_interface(port)
    unsafe_terms = ["port-channel", "po", "vlan", "loopback", "tunnel"]

    if any(term in short_port.lower() for term in unsafe_terms):
        return False, f"Refusing to bounce unsafe interface type: {short_port}"

    try:
        job_append(job_id, f"{prefix}{hostname}: SSH connecting to {switch} for bounce")
        conn = switch_connect(switch)

        job_append(job_id, f"{prefix}{hostname}: shutdown {short_port}")
        output = conn.send_config_set([f"interface {short_port}", "shutdown"])

        if delay_seconds > 0:
            job_append(job_id, f"{prefix}{hostname}: waiting {delay_seconds} seconds")
            time.sleep(delay_seconds)
        else:
            job_append(job_id, f"{prefix}{hostname}: immediate no shutdown")

        job_append(job_id, f"{prefix}{hostname}: no shutdown {short_port}")
        output += "\n" + conn.send_config_set([f"interface {short_port}", "no shutdown"])
        conn.disconnect()

        job_append(job_id, f"{prefix}{hostname}: bounce complete")
        return True, output

    except Exception as exc:
        job_append(job_id, f"{prefix}{hostname}: bounce failed - {exc}")
        return False, str(exc)
