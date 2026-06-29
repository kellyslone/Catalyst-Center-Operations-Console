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

import requests

import state
from classification import (
    classify_device,
    collect_mac_identity,
    is_default_ap_name,
    is_delete_candidate,
    is_ap_like_record,
    refresh_derived_fields,
)
from config_loader import CAT_CENTERS, PAGE_SIZE, REQUEST_TIMEOUT, SSL_VERIFY
from jobs import job_append, job_set, log_activity, set_last_action
from utils import normalize_timestamp, safe_get


def get_token(host, username, password):
    url = f"https://{host}/dna/system/api/v1/auth/token"
    response = requests.post(url, auth=(username, password), verify=SSL_VERIFY, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()["Token"]


def get_headers(token):
    return {"X-Auth-Token": token, "Content-Type": "application/json", "Accept": "application/json"}


def api_get(host, token, path, params=None):
    url = f"https://{host}{path}"
    response = requests.get(url, headers=get_headers(token), params=params, verify=SSL_VERIFY, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def api_delete(host, token, path):
    url = f"https://{host}{path}"
    return requests.delete(url, headers=get_headers(token), verify=SSL_VERIFY, timeout=REQUEST_TIMEOUT)


def authenticate_all(username, password):
    state.TOKENS = {}
    for host in CAT_CENTERS:
        job_append(None, f"[{host}] Authenticating...")
        state.TOKENS[host] = get_token(host, username, password)
        job_append(None, f"[{host}] Token acquired.")


def get_all_network_devices(host, token, job_id=None):
    job_append(job_id, f"[{host}] Collecting network device inventory...")
    devices = []
    offset = 1

    while True:
        data = api_get(host, token, "/dna/intent/api/v1/network-device", params={"limit": PAGE_SIZE, "offset": offset})
        batch = data.get("response", [])
        if not batch:
            break
        devices.extend(batch)
        job_append(job_id, f"[{host}] Retrieved {len(devices)} devices...")
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    return devices


def get_device_detail(host, token, device_id):
    if not device_id:
        return {}
    try:
        data = api_get(host, token, f"/dna/intent/api/v1/network-device/{device_id}")
        response = data.get("response", {})
        return response if isinstance(response, dict) else {}
    except Exception:
        return {}


def get_device_location(host, token, device_id):
    try:
        data = api_get(host, token, "/dna/intent/api/v1/device-detail", params={"identifier": "uuid", "searchBy": device_id})
        response = data.get("response", {})
        if isinstance(response, dict):
            return safe_get(response, "location", "locationName", "siteName", "siteHierarchy", default="")
    except Exception:
        return ""
    return ""


def normalize_ap_side_port(value):
    value = str(value or "").strip().lower().replace(" ", "")
    return value in {"gigabitethernet0", "gig0", "gi0", "eth0", "ethernet0"}


def get_ap_connected_port(host, token, device):
    device_id = device.get("id", "")
    switch_keys = [
        "connectedDeviceName", "neighborDevice", "neighborDeviceName",
        "switchName", "connectedSwitchName", "lastConnectedDeviceName",
        "cdpNeighborDevice", "cdpNeighborDeviceName",
        "lldpNeighborDevice", "lldpNeighborDeviceName",
    ]
    port_keys = [
        "connectedInterfaceName", "neighborInterface", "neighborInterfaceName",
        "switchPort", "connectedSwitchPort", "lastConnectedInterfaceName",
        "cdpNeighborPort", "cdpNeighborPortName",
        "lldpNeighborPort", "lldpNeighborPortName",
    ]

    connected_switch = safe_get(device, *switch_keys, default="")
    connected_port = safe_get(device, *port_keys, default="")

    if connected_switch or connected_port:
        if normalize_ap_side_port(connected_port):
            return connected_switch, "Unknown Switch Port", "Inventory Field / AP-side port ignored"
        return connected_switch, connected_port, "Inventory Field"

    try:
        data = api_get(host, token, "/dna/intent/api/v1/topology/physical-topology")
        response = data.get("response", {})
        nodes = response.get("nodes", [])
        links = response.get("links", [])
        node_lookup = {node.get("id"): node.get("label", "") for node in nodes}

        for link in links:
            source = link.get("source")
            target = link.get("target")
            if source != device_id and target != device_id:
                continue

            ap_is_source = source == device_id
            switch_id = target if ap_is_source else source
            connected_switch = node_lookup.get(switch_id, "Unknown Switch")

            connected_port = safe_get(
                link,
                "endPortName" if ap_is_source else "startPortName",
                "targetPortName" if ap_is_source else "sourcePortName",
                "targetInterfaceName" if ap_is_source else "sourceInterfaceName",
                default="Unknown Port",
            )

            if normalize_ap_side_port(connected_port):
                connected_port = "Unknown Switch Port"

            return connected_switch, connected_port, "Physical Topology"
    except Exception:
        pass

    return "Not Found", "Not Found", "Unavailable"


def index_device_inventory(devices):
    state.ALL_DEVICE_INDEX_BY_MAC = {}
    state.ALL_DEVICE_INDEX_BY_NAME = {}

    for device in devices:
        hostname = safe_get(device, "hostname", "name", default="")
        if hostname:
            state.ALL_DEVICE_INDEX_BY_NAME[str(hostname).lower()] = device

        identity = collect_mac_identity(device)
        for mac in identity["known_macs"]:
            state.ALL_DEVICE_INDEX_BY_MAC[mac] = device


def build_record(host, token, device):
    device_id = str(device.get("id", ""))
    detail = get_device_detail(host, token, device_id)

    merged = {}
    merged.update(device)
    merged.update(detail)

    if not classify_device(merged).startswith("📡"):
        return None

    connected_switch, connected_port, connection_source = get_ap_connected_port(host, token, merged)

    site = safe_get(merged, "siteName", "siteHierarchy", "location", "locationName", default="")
    if not site:
        site = get_device_location(host, token, device_id)

    identity = collect_mac_identity(merged)
    hostname = safe_get(merged, "hostname", "name", default="")

    row = {
        "Delete Candidate": "",
        "Hostname": hostname,
        "Management IP": safe_get(merged, "managementIpAddress", "managementIp", "ipAddress", default=""),
        "Device Class": "📡 AP",
        "Device Type": safe_get(merged, "type", "family", default=""),
        "Family": safe_get(merged, "family", default=""),
        "Platform": safe_get(merged, "platformId", "platform", default=""),
        "Serial Number": safe_get(merged, "serialNumber", default=""),
        "Software Version": safe_get(merged, "softwareVersion", "osVersion", default=""),
        "Reachability": safe_get(merged, "reachabilityStatus", "reachability", default=""),
        "Last Seen": normalize_timestamp(safe_get(merged, "lastUpdated", "lastSeen", "lastSyncTime", "collectionStatusTime", default="")),
        "Collection Status": safe_get(merged, "collectionStatus", "inventoryStatusDetail", default=""),
        "Site": site,
        "Connected Switch": connected_switch,
        "Connected Port": connected_port,
        "Connection Source": connection_source,
        "Ethernet MAC": identity["ethernet_mac"],
        "Base Radio MAC": identity["base_radio_mac"],
        "Known AP MACs": ", ".join(identity["known_macs"]),
        "Known AP MAC Labels": json.dumps(identity["mac_labels"], sort_keys=True),
        "Expected MAC": identity["ethernet_mac"] or identity["base_radio_mac"],
        "Port Description": "",
        "Switchport Config Summary": "",
        "Port Status": "Not Checked",
        "PoE Status": "Not Checked",
        "PoE Device": "Not Checked",
        "PoE Clue": "",
        "Port Speed": "Not Checked",
        "Seen MAC": "Not Checked",
        "MAC Match": "Not Checked",
        "MAC Match Reason": "Not Checked",
        "Seen IP": "Not Checked",
        "Seen DNS": "Not Checked",
        "Current Device Name": "",
        "Current Device Platform": "",
        "Current Device Type": "",
        "Current Device Reachability": "",
        "Replacement AP Detected": "No",
        "New AP Default Name": "Yes" if is_default_ap_name(hostname) else "No",
        "Validation Notes": "",
        "Confidence": 0,
        "Engineering Summary": "",
        "Source CatCenter": host,
        "Device ID": device_id,
    }

    row["Device Key"] = f"{host}|{device_id}"
    row["Delete Candidate"] = "Yes" if is_delete_candidate(row) else "No"
    refresh_derived_fields(row)
    return row


def refresh_inventory(job_id=None):
    rows = []
    all_devices_for_index = []
    by_host_devices = {}

    job_append(job_id, "Starting inventory refresh from both Catalyst Centers...")
    job_set(job_id, status="running", percent=1)

    for host in CAT_CENTERS:
        try:
            token = state.TOKENS[host]
            devices = get_all_network_devices(host, token, job_id=job_id)
            by_host_devices[host] = devices
            all_devices_for_index.extend(devices)
        except Exception as exc:
            job_append(job_id, f"[{host}] ERROR during inventory collection: {exc}")
            by_host_devices[host] = []

    index_device_inventory(all_devices_for_index)

    for host_index, host in enumerate(CAT_CENTERS, start=1):
        devices = by_host_devices.get(host, [])
        unreachable = [
            d for d in devices
            if str(safe_get(d, "reachabilityStatus", "reachability", default="")).lower() == "unreachable"
        ]

        job_append(job_id, f"[{host}] Unreachable devices found: {len(unreachable)}")
        total = len(unreachable) or 1

        for index, device in enumerate(unreachable, start=1):
            hostname = safe_get(device, "hostname", "name", default="UNKNOWN")
            job_append(job_id, f"[{host}] [{index}/{len(unreachable)}] Processing {hostname}")
            try:
                token = state.TOKENS[host]
                record = build_record(host, token, device)
                if record:
                    rows.append(record)
            except Exception as exc:
                job_append(job_id, f"[{host}] {hostname}: build record failed - {exc}")

            host_base = ((host_index - 1) / len(CAT_CENTERS)) * 100
            host_span = 100 / len(CAT_CENTERS)
            job_set(job_id, percent=min(int(host_base + ((index / total) * host_span)), 99))

    state.DEVICE_ROWS = rows
    state.LAST_REFRESH_TIME = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    message = f"Collected {len(rows)} unreachable APs from both Catalyst Centers."
    set_last_action(message)
    log_activity("Refresh Inventory", message)
    job_append(job_id, message)
    job_set(job_id, status="complete", percent=100, current="Refresh complete.")
    return rows


def delete_device(row, job_id=None, index=None, total=None):
    host = row["Source CatCenter"]
    device_id = row["Device ID"]
    hostname = row["Hostname"]
    token = state.TOKENS.get(host)
    prefix = f"[{index}/{total}] " if index and total else ""

    job_append(job_id, f"{prefix}{hostname}: submitting delete from {host}")

    if not token:
        return {"target": hostname, "ok": False, "message": "No token found."}

    try:
        response = api_delete(host, token, f"/dna/intent/api/v1/network-device/{device_id}")
        ok = response.status_code in (200, 202, 204)
        try:
            message = json.dumps(response.json(), indent=2)
        except Exception:
            message = response.text
        return {"target": hostname, "ok": ok, "message": f"HTTP {response.status_code}\n{message}"}
    except Exception as exc:
        return {"target": hostname, "ok": False, "message": str(exc)}
