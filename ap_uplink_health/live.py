"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    AP Uplink Health - Live Collection

Description:
    Collects real AP Uplink Health data using Catalyst Center for switch scope
    and SSH/CDP/interface status from switches for AP-to-port speed validation.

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

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests
import urllib3
from scrapli import Scrapli

from ap_uplink_health.collector import build_ap_rows_from_switch_output
from config_loader import CAT_CENTERS, MAX_WORKERS, REQUEST_TIMEOUT, SSL_VERIFY

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _base_url(hostname: str) -> str:
    host = str(hostname).strip().rstrip("/")
    if host.startswith(("http://", "https://")):
        return host
    return f"https://{host}"


def get_auth_token(base_url: str, username: str, password: str) -> str:
    url = f"{base_url}/dna/system/api/v1/auth/token"
    response = requests.post(
        url,
        auth=(username, password),
        verify=SSL_VERIFY,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["Token"]


def get_all_devices(base_url: str, token: str) -> list[dict[str, Any]]:
    headers = {"X-Auth-Token": token}
    devices: list[dict[str, Any]] = []
    limit = 500
    offset = 1

    while True:
        url = f"{base_url}/dna/intent/api/v1/network-device?limit={limit}&offset={offset}"
        response = requests.get(
            url,
            headers=headers,
            verify=SSL_VERIFY,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()

        page = response.json().get("response", [])

        if not page:
            break

        devices.extend(page)
        offset += limit

    return devices


def build_reachable_switch_list(username: str, password: str) -> list[dict[str, Any]]:
    switches: list[dict[str, Any]] = []

    for cat_center in CAT_CENTERS:
        base_url = _base_url(cat_center)
        token = get_auth_token(base_url, username, password)
        devices = get_all_devices(base_url, token)

        for device in devices:
            if device.get("family") != "Switches and Hubs":
                continue

            if device.get("reachabilityStatus") != "Reachable":
                continue

            hostname = device.get("hostname") or device.get("managementIpAddress")

            if not hostname:
                continue

            switches.append({
                "hostname": hostname,
                "management_ip": device.get("managementIpAddress", ""),
                "platform": device.get("platformId", ""),
                "role": device.get("role", ""),
                "site": device.get("siteName", ""),
                "software_version": device.get("softwareVersion", ""),
                "serial_number": device.get("serialNumber", ""),
                "reachability": device.get("reachabilityStatus", ""),
                "source_catcenter": cat_center,
            })

    deduped = {}
    for switch in switches:
        key = switch.get("management_ip") or switch.get("hostname")
        deduped[key] = switch

    return sorted(deduped.values(), key=lambda x: str(x.get("hostname", "")).lower())


def connect_to_switch(host: str, username: str, password: str) -> Scrapli:
    connection = Scrapli(
        host=host,
        auth_username=username,
        auth_password=password,
        auth_strict_key=False,
        platform="cisco_iosxe",
        transport="system",
        ssh_config_file="~/.ssh/config",
        timeout_socket=20,
        timeout_transport=30,
        timeout_ops=90,
    )
    connection.open()
    return connection


def collect_switch_ap_rows(
    switch: dict[str, Any],
    username: str,
    password: str,
) -> dict[str, Any]:
    host = switch.get("hostname") or switch.get("management_ip")
    result = {
        "switch": switch,
        "rows": [],
        "failure": None,
    }

    connection = None

    try:
        connection = connect_to_switch(host, username, password)
        connection.send_command("terminal length 0")

        cdp_raw = connection.send_command("show cdp neighbors detail").result
        status_raw = connection.send_command("show interface status").result

        result["rows"] = build_ap_rows_from_switch_output(
            switch=switch,
            cdp_raw=cdp_raw,
            interface_status_raw=status_raw,
        )

    except Exception as exc:
        result["failure"] = {
            "Switch Hostname": switch.get("hostname", ""),
            "Switch Management IP": switch.get("management_ip", ""),
            "Switch Platform": switch.get("platform", ""),
            "Switch Role": switch.get("role", ""),
            "Switch Site": switch.get("site", ""),
            "Failure": str(exc),
        }

    finally:
        if connection:
            try:
                connection.close()
            except Exception:
                pass

    return result


def collect_ap_uplink_health(
    username: str,
    password: str,
    max_workers: int | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    from jobs import job_append, job_set

    switches = build_reachable_switch_list(username, password)
    workers = max_workers or MAX_WORKERS or 10

    job_append(job_id, f"Reachable switches found: {len(switches)}")
    job_append(job_id, f"Using max workers: {workers}")

    ap_rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(collect_switch_ap_rows, switch, username, password)
            for switch in switches
        ]

        total = len(futures)

        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            switch_name = result.get("switch", {}).get("hostname", "unknown switch")

            if result.get("failure"):
                failures.append(result["failure"])
                job_append(job_id, f"[{index}/{total}] {switch_name}: failed")
            else:
                count = len(result.get("rows", []))
                job_append(job_id, f"[{index}/{total}] {switch_name}: {count} AP ports")
                ap_rows.extend(result.get("rows", []))

            job_set(job_id, percent=int((index / total) * 95) if total else 95)

    return {
        "switches": switches,
        "ap_rows": ap_rows,
        "failures": failures,
    }


def run_live_diagnostics_for_target(
    target: dict[str, Any],
    username: str,
    password: str,
    run_tdr: bool = True,
) -> dict[str, str]:
    """
    Run live diagnostics for a single AP suspected target.

    Commands:
    - show interface <port>
    - show interfaces <port> counters errors
    - test cable-diagnostics tdr interface <port>
    - show cable-diagnostics tdr interface <port>
    """
    import time
    from config_loader import TDR_DELAY_SECONDS

    switch_host = target.get("Switch Hostname", "")
    switch_port = target.get("Switch Port", "")

    if not switch_host or not switch_port:
        raise ValueError("Target is missing switch hostname or switch port.")

    connection = None

    try:
        connection = connect_to_switch(switch_host, username, password)
        connection.send_command("terminal length 0")

        show_interface = connection.send_command(
            f"show interface {switch_port}",
            timeout_ops=90,
        ).result

        counters_errors = connection.send_command(
            f"show interfaces {switch_port} counters errors",
            timeout_ops=90,
        ).result

        tdr = ""

        if run_tdr:
            connection.send_command(
                f"test cable-diagnostics tdr interface {switch_port}",
                timeout_ops=90,
            )
            time.sleep(TDR_DELAY_SECONDS)
            tdr = connection.send_command(
                f"show cable-diagnostics tdr interface {switch_port}",
                timeout_ops=90,
            ).result

        return {
            "show_interface": show_interface,
            "counters_errors": counters_errors,
            "tdr": tdr,
        }

    finally:
        if connection:
            try:
                connection.close()
            except Exception:
                pass


def bounce_access_layer_target(
    target: dict[str, Any],
    username: str,
    password: str,
    delay_seconds: int = 10,
) -> tuple[bool, str]:
    """
    Bounce a selected AP switchport.

    Guardrails are enforced by the caller; this function only performs the
    shutdown/no shutdown operation on the supplied switch and port.
    """
    import time

    switch_host = target.get("Switch Hostname", "")
    switch_port = target.get("Switch Port", "")
    ap_name = target.get("AP Hostname", "")

    if not switch_host or not switch_port:
        return False, "Missing switch hostname or switch port."

    connection = None

    try:
        connection = connect_to_switch(switch_host, username, password)
        connection.send_command("terminal length 0")
        connection.send_command("configure terminal")
        connection.send_command(f"interface {switch_port}")
        connection.send_command("shutdown")
        connection.send_command("end")

        time.sleep(max(0, int(delay_seconds)))

        connection.send_command("configure terminal")
        connection.send_command(f"interface {switch_port}")
        connection.send_command("no shutdown")
        connection.send_command("end")

        return True, f"Bounced {ap_name} on {switch_host} {switch_port}."

    except Exception as exc:
        return False, str(exc)

    finally:
        if connection:
            try:
                connection.close()
            except Exception:
                pass
