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

from utils import normalize_mac


def is_default_ap_name(name):
    return bool(re.fullmatch(r"AP[0-9A-F]{4}\.[0-9A-F]{4}\.[0-9A-F]{4}", str(name or "").strip().upper()))


def is_ap_like_record(record):
    combined = (
        f"{record.get('family','')} {record.get('type','')} "
        f"{record.get('platformId','')} {record.get('hostname','')} {record.get('name','')}"
    ).lower()
    return any(x in combined for x in [
        "wireless ap", "access point", "aironet", "ap-", "wap-",
        "cisco catalyst 91", "cw91", "c9130", "c9120", "c9115",
        "c9105", "c917", "c916", "ap18", "air-ap",
    ])


def classify_device(device):
    return "📡 AP" if is_ap_like_record(device) else "❔ Other"


def collect_mac_identity(record):
    key_labels = [
        ("ethernetMac", "Ethernet MAC"),
        ("ethernetMacAddress", "Ethernet MAC"),
        ("apEthernetMacAddress", "AP Ethernet MAC"),
        ("wiredMacAddress", "Wired MAC"),
        ("managementMacAddress", "Management MAC"),
        ("managementMac", "Management MAC"),
        ("macAddress", "Inventory MAC"),
        ("baseMacAddress", "Base MAC"),
        ("baseRadioMac", "Base Radio MAC"),
        ("baseRadioMacAddress", "Base Radio MAC"),
        ("radioMacAddress", "Radio MAC"),
    ]

    found = {}
    for key, label in key_labels:
        mac = normalize_mac(record.get(key, ""))
        if mac and len(re.sub(r"[^0-9a-fA-F]", "", mac)) == 12:
            found[mac] = label

    # Catch extra Catalyst Center MAC fields without hardcoding every name.
    for key, value in record.items():
        if "mac" in str(key).lower() and isinstance(value, str):
            mac = normalize_mac(value)
            if mac and len(re.sub(r"[^0-9a-fA-F]", "", mac)) == 12:
                found.setdefault(mac, str(key))

    ethernet_mac = ""
    base_radio_mac = ""

    for mac, label in found.items():
        label_l = label.lower()
        if not ethernet_mac and "ethernet" in label_l:
            ethernet_mac = mac
        if not base_radio_mac and ("radio" in label_l or "base" in label_l):
            base_radio_mac = mac

    if not ethernet_mac:
        ethernet_mac = normalize_mac(
            record.get("ethernetMac", "")
            or record.get("apEthernetMacAddress", "")
            or record.get("ethernetMacAddress", "")
        )
    if not base_radio_mac:
        base_radio_mac = normalize_mac(
            record.get("baseRadioMac", "")
            or record.get("baseRadioMacAddress", "")
            or record.get("macAddress", "")
        )

    return {
        "known_macs": sorted(found.keys()),
        "mac_labels": found,
        "ethernet_mac": ethernet_mac,
        "base_radio_mac": base_radio_mac,
    }


def known_mac_label(row, seen_mac):
    seen = normalize_mac(seen_mac)
    try:
        labels = json.loads(row.get("Known AP MAC Labels", "{}"))
    except Exception:
        labels = {}
    return labels.get(seen, "Known AP MAC")


def is_delete_candidate(row):
    text = f"{row.get('Platform','')} {row.get('Connected Switch','')} {row.get('Hostname','')} {row.get('Site','')}".upper()
    return "1815" in text or "DL436-CLUS" in text


def recommendation(row):
    if row.get("Replacement AP Detected") == "Yes":
        return "Replacement AP Found"
    if row.get("New AP Default Name") == "Yes":
        return "Provision New AP"
    if row.get("MAC Match") == "Known AP MAC Match":
        return "Bounce Recommended"
    if row.get("MAC Match") == "Different Device":
        return "Wrong Device Connected"
    if row.get("PoE Device") == "IEEE PD":
        return "IEEE PD Bounce"
    if row.get("Connected Port") in ("", "Not Found", "Unknown Switch Port"):
        return "Find Port"
    if row.get("Delete Candidate") == "Yes":
        return "Delete Stale Record"
    if row.get("Seen MAC") in ("", "Not Checked", "No MAC"):
        return "Check cabling/PoE"
    return "Review"


def confidence_score(row):
    state = recommendation(row)
    base = {
        "Bounce Recommended": 96 if "Ethernet" in row.get("MAC Match Reason", "") else 91,
        "Replacement AP Found": 92,
        "Provision New AP": 88,
        "IEEE PD Bounce": 78,
        "Wrong Device Connected": 82,
        "Delete Stale Record": 68,
        "Check cabling/PoE": 52,
        "Find Port": 35,
        "Review": 25,
    }.get(state, 25)

    if row.get("Port Description"):
        base += 2
    if row.get("Seen IP") not in ("", "Not Checked", "No ARP Entry"):
        base += 2
    if row.get("Current Device Name"):
        base += 2
    if row.get("Validation Notes") == "Validated by SSH":
        base += 3

    return min(base, 99)


def engineering_summary(row):
    state = recommendation(row)
    host = row.get("Hostname", "")
    switch = row.get("Connected Switch", "")
    port = row.get("Connected Port", "")
    desc = row.get("Port Description", "")
    seen_mac = row.get("Seen MAC", "")
    current_name = row.get("Current Device Name", "")
    seen_ip = row.get("Seen IP", "")

    if state == "Bounce Recommended":
        return f"Seen MAC belongs to this AP identity ({row.get('MAC Match Reason','')}). AP {host} is on {switch} {port}. Bounce is reasonable if still unreachable."
    if state == "Replacement AP Found":
        return f"Likely replacement AP on old AP port. Old record {host} has known MACs {row.get('Known AP MACs','')}; current AP-like device {current_name or seen_mac} is on {switch} {port}. Use port description '{desc}' to locate/name/provision new AP, then delete old stale record after confirmation."
    if state == "Provision New AP":
        return f"AP appears to have default name {current_name or host}. Locate using {switch} {port} and port description '{desc}'. Rename and provision before cleanup."
    if state == "IEEE PD Bounce":
        return f"Switch sees IEEE PD on {switch} {port}. AP may be powered but not identifying properly. Bounce is often worth trying."
    if state == "Wrong Device Connected":
        return f"MAC {seen_mac} on {switch} {port} does not match any known MAC for AP {host} and does not look like an AP replacement. Check IP/DNS ({seen_ip}), port description '{desc}', and physical jack before deleting or bouncing."
    if state == "Delete Stale Record":
        return f"Stale inventory rule matched for {host}. Confirm AP is retired/replaced/removed before deleting from Catalyst Center."
    if state == "Check cabling/PoE":
        return "Port was identified but validation did not prove the AP is present. Check cabling, PoE, switchport state, and physical AP."
    if state == "Find Port":
        return f"No reliable switchport found for {host}. Do not bounce/delete until the AP location or last port is confirmed."
    return "Manual review required. Evidence is not strong enough for a confident automated recommendation."


def refresh_derived_fields(row):
    row["Confidence"] = confidence_score(row)
    row["Engineering Summary"] = engineering_summary(row)


def state_css(state):
    return {
        "Find Port": "state-find",
        "Check cabling/PoE": "state-cabling",
        "IEEE PD Bounce": "state-ieee",
        "Bounce Recommended": "state-bounce",
        "Wrong Device Connected": "state-wrong",
        "Delete Stale Record": "state-delete",
        "Review": "state-review",
        "Replacement AP Found": "state-replacement",
        "Provision New AP": "state-newap",
    }.get(state, "state-review")


def state_pill(state):
    return f'<span class="pill {state_css(state)}">{state}</span>'
