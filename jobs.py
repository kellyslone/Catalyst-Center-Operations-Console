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

import threading
import time
import uuid
from datetime import datetime

import state
from config_loader import POST_BOUNCE_REFRESH_WAIT_SECONDS
from utils import console_log


def set_last_action(message):
    state.LAST_ACTION_SUMMARY = message


def log_activity(action, result):
    state.ACTIVITY_LOG.insert(0, {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "result": result,
    })
    del state.ACTIVITY_LOG[100:]
    console_log(f"{action}: {result}")


def create_job(title, reload_dashboard=True):
    job_id = str(uuid.uuid4())[:8]
    with state.JOBS_LOCK:
        state.JOBS[job_id] = {
            "id": job_id,
            "title": title,
            "status": "queued",
            "current": "",
            "percent": 0,
            "log": [],
            "results": [],
            "reload_dashboard": reload_dashboard,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    return job_id


def job_append(job_id, message):
    console_log(message)
    if not job_id:
        return
    with state.JOBS_LOCK:
        job = state.JOBS.get(job_id)
        if job:
            stamp = datetime.now().strftime("%H:%M:%S")
            job["log"].append(f"[{stamp}] {message}")
            job["current"] = message
            job["log"] = job["log"][-500:]


def job_set(job_id, **kwargs):
    if not job_id:
        return
    with state.JOBS_LOCK:
        job = state.JOBS.get(job_id)
        if job:
            job.update(kwargs)


def job_add_result(job_id, target, ok, message):
    if not job_id:
        return
    with state.JOBS_LOCK:
        job = state.JOBS.get(job_id)
        if job:
            job["results"].append({"target": target, "ok": ok, "message": message})


def find_rows_by_keys(keys):
    wanted = set(keys)
    return [row for row in state.DEVICE_ROWS if row.get("Device Key") in wanted]


def validation_result_message(row):
    from classification import recommendation

    return (
        f"State: {recommendation(row)}\n"
        f"Confidence: {row.get('Confidence', '')}%\n"
        f"Summary: {row.get('Engineering Summary', '')}\n"
        f"Validation: {row.get('Validation Notes', '')}\n"
        f"Switch: {row.get('Connected Switch', '')}\n"
        f"Port: {row.get('Connected Port', '')}\n"
        f"Description: {row.get('Port Description', '')}\n"
        f"Config: {row.get('Switchport Config Summary', '')}\n"
        f"Status: {row.get('Port Status', '')}\n"
        f"PoE: {row.get('PoE Status', '')}\n"
        f"PoE Device: {row.get('PoE Device', '')}\n"
        f"Speed: {row.get('Port Speed', '')}\n"
        f"Ethernet MAC: {row.get('Ethernet MAC', '')}\n"
        f"Base Radio MAC: {row.get('Base Radio MAC', '')}\n"
        f"Known AP MACs: {row.get('Known AP MACs', '')}\n"
        f"Seen MAC: {row.get('Seen MAC', '')}\n"
        f"MAC Match: {row.get('MAC Match', '')}\n"
        f"MAC Match Reason: {row.get('MAC Match Reason', '')}\n"
        f"Current Device: {row.get('Current Device Name', '')}\n"
        f"Current Platform: {row.get('Current Device Platform', '')}\n"
        f"Seen IP: {row.get('Seen IP', '')}\n"
        f"DNS: {row.get('Seen DNS', '')}"
    )


def run_refresh_job(job_id):
    from catcenter import refresh_inventory

    try:
        refresh_inventory(job_id=job_id)
    except Exception as exc:
        job_append(job_id, f"Refresh failed: {exc}")
        job_set(job_id, status="failed", current=f"Refresh failed: {exc}")


def run_validation_job(job_id, keys):
    from switchops import validate_switchport

    selected = find_rows_by_keys(keys)
    total = len(selected)
    job_set(job_id, status="running", percent=0)
    job_append(job_id, f"Starting validation for {total} selected APs")

    if total == 0:
        job_set(job_id, status="complete", percent=100, current="No APs selected.")
        return

    for index, row in enumerate(selected, start=1):
        job_set(job_id, percent=int(((index - 1) / total) * 100))
        validate_switchport(row, job_id=job_id, index=index, total=total)
        ok = "failed" not in row.get("Validation Notes", "").lower()
        job_add_result(job_id, row["Hostname"], ok, validation_result_message(row))
        job_set(job_id, percent=int((index / total) * 100))

    message = f"Validated {total} selected AP ports."
    set_last_action(message)
    log_activity("Validate Selected Ports", message)
    job_set(job_id, status="complete", percent=100, current="Validation complete.")


def run_bounce_job(job_id, keys, delay_seconds):
    from catcenter import refresh_inventory
    from switchops import bounce_switchport

    selected = find_rows_by_keys(keys)
    total = len(selected)
    job_set(job_id, status="running", percent=0)
    job_append(job_id, f"Starting port bounce for {total} selected APs. Delay={delay_seconds}s.")

    if total == 0:
        job_set(job_id, status="complete", percent=100, current="No APs selected.")
        return

    for index, row in enumerate(selected, start=1):
        job_set(job_id, percent=int(((index - 1) / total) * 70))
        ok, message = bounce_switchport(row, delay_seconds=delay_seconds, job_id=job_id, index=index, total=total)
        job_add_result(job_id, f"{row['Connected Switch']} {row['Connected Port']} / {row['Hostname']}", ok, message)

    job_append(job_id, f"Waiting {POST_BOUNCE_REFRESH_WAIT_SECONDS} seconds before refreshing Catalyst Center inventory...")
    time.sleep(POST_BOUNCE_REFRESH_WAIT_SECONDS)

    job_append(job_id, "Refreshing inventory after bounce to check recovery...")
    refresh_inventory(job_id=job_id)

    final = f"Bounced {total} selected ports and refreshed Catalyst Center inventory."
    set_last_action(final)
    log_activity("Bounce Selected Ports", final)
    job_set(job_id, status="complete", percent=100, current="Bounce workflow complete.")


def run_delete_job(job_id, keys):
    from catcenter import delete_device

    selected = find_rows_by_keys(keys)
    total = len(selected)
    job_set(job_id, status="running", percent=0)
    job_append(job_id, f"Starting Catalyst Center delete for {total} selected APs")

    if total == 0:
        job_set(job_id, status="complete", percent=100, current="No APs selected.")
        return

    for index, row in enumerate(selected, start=1):
        job_set(job_id, percent=int(((index - 1) / total) * 100))
        result = delete_device(row, job_id=job_id, index=index, total=total)
        job_add_result(job_id, result["target"], result["ok"], result["message"])
        job_set(job_id, percent=int((index / total) * 100))

    final = f"Submitted delete for {total} selected AP records."
    set_last_action(final)
    log_activity("Delete Selected Devices", final)
    job_set(job_id, status="complete", percent=100, current="Delete workflow complete.")


def run_thread(target, *args):
    threading.Thread(target=target, args=args, daemon=True).start()


def run_ap_uplink_health_refresh_job(job_id):
    """
    Run AP Uplink Health collection as a background job.

    Uses existing in-memory Catalyst Center credentials from CCOC startup.
    """
    from ap_uplink_health.live import collect_ap_uplink_health
    from ap_uplink_health.analyzer import build_summary

    try:
        job_set(job_id, status="running", percent=0)
        job_append(job_id, "Starting AP Uplink Health refresh...")
        job_append(job_id, "Discovering reachable switches from Catalyst Center...")

        result = collect_ap_uplink_health(
            username=state.CAT_USERNAME,
            password=state.CAT_PASSWORD,
            job_id=job_id,
        )

        state.AP_UPLINK_ROWS = result.get("ap_rows", [])
        state.AP_UPLINK_FAILURES = result.get("failures", [])
        state.AP_UPLINK_DIAGNOSTICS = []
        state.AP_UPLINK_LAST_REFRESH_TIME = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        summary = build_summary(state.AP_UPLINK_ROWS, state.AP_UPLINK_FAILURES)

        job_append(job_id, f"AP Uplink Health refresh complete.")
        job_append(job_id, f"APs checked: {summary['total_aps']}")
        job_append(job_id, f"AP suspected: {summary['ap_suspected']}")
        job_append(job_id, f"Below 1G: {summary['below_1g']}")
        job_append(job_id, f"Switch failures: {summary['switch_failures']}")

        job_set(job_id, status="complete", percent=100, current="AP Uplink Health refresh complete.")

    except Exception as exc:
        job_append(job_id, f"AP Uplink Health refresh failed: {exc}")
        job_set(job_id, status="failed", percent=100, current=f"Refresh failed: {exc}")


def run_ap_uplink_health_diagnostics_job(job_id, target_keys):
    """
    Run interface diagnostics and TDR for selected AP Uplink Health targets.

    Only intended for AP Suspected rows selected in the UI.
    """
    from ap_uplink_health.live import run_live_diagnostics_for_target
    from ap_uplink_health.diagnostics import build_diagnostic_result

    selected = []
    wanted = set(target_keys or [])

    for row in state.AP_UPLINK_ROWS:
        key = "|".join([
            str(row.get("AP Hostname", "")),
            str(row.get("Switch Hostname", "")),
            str(row.get("Switch Port", "")),
        ])

        if key in wanted:
            selected.append(row)

    total = len(selected)
    job_set(job_id, status="running", percent=0)
    job_append(job_id, f"Starting AP Uplink diagnostics/TDR for {total} selected APs")

    if total == 0:
        job_set(job_id, status="complete", percent=100, current="No APs selected.")
        return

    results = []

    for index, target in enumerate(selected, start=1):
        ap_name = target.get("AP Hostname", "")
        switch = target.get("Switch Hostname", "")
        port = target.get("Switch Port", "")

        job_set(job_id, percent=int(((index - 1) / total) * 100))
        job_append(job_id, f"[{index}/{total}] Running diagnostics for {ap_name} on {switch} {port}")

        try:
            raw = run_live_diagnostics_for_target(
                target=target,
                username=state.CAT_USERNAME,
                password=state.CAT_PASSWORD,
                run_tdr=True,
            )

            diagnostic = build_diagnostic_result(
                target=target,
                show_interface_raw=raw.get("show_interface", ""),
                counters_errors_raw=raw.get("counters_errors", ""),
                raw_tdr=raw.get("tdr", ""),
            )

            results.append(diagnostic)

            ok = diagnostic.get("Overall Diagnostic Result") == "Pass"
            message = diagnostic.get("Operator Summary", "")
            job_add_result(job_id, f"{ap_name} / {switch} {port}", ok, message)
            job_append(job_id, f"[{index}/{total}] {ap_name}: {diagnostic.get('Overall Diagnostic Result')} - {message}")

        except Exception as exc:
            diagnostic = dict(target)
            diagnostic["Overall Diagnostic Result"] = "Failed"
            diagnostic["Operator Summary"] = str(exc)
            results.append(diagnostic)

            job_add_result(job_id, f"{ap_name} / {switch} {port}", False, str(exc))
            job_append(job_id, f"[{index}/{total}] {ap_name}: failed - {exc}")

        job_set(job_id, percent=int((index / total) * 100))

    state.AP_UPLINK_DIAGNOSTICS = results
    state.AP_UPLINK_LAST_DIAGNOSTICS_TIME = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state.AP_UPLINK_LAST_DIAGNOSTICS_COUNT = total

    job_append(job_id, f"Diagnostics complete for {total} selected APs.")
    job_set(job_id, status="complete", percent=100, current="AP Uplink diagnostics complete.")


def run_ap_uplink_health_bounce_job(job_id, target_keys, delay_seconds):
    """
    Bounce selected AP Uplink Health targets.

    Only diagnostics-confirmed Bounce Candidate rows are eligible.
    """
    from ap_uplink_health.live import bounce_access_layer_target

    wanted = set(target_keys or [])

    diagnostics_by_key = {}
    for row in state.AP_UPLINK_DIAGNOSTICS:
        key = "|".join([
            str(row.get("AP Hostname", "")),
            str(row.get("Switch Hostname", "")),
            str(row.get("Switch Port", "")),
        ])
        diagnostics_by_key[key] = row

    selected = []
    skipped = []

    for key in wanted:
        diag = diagnostics_by_key.get(key)
        if diag and diag.get("Bounce Candidate") == "Yes":
            selected.append(diag)
        else:
            skipped.append(key)

    total = len(selected)
    job_set(job_id, status="running", percent=0)
    job_append(job_id, f"Starting guarded bounce for {total} diagnostics-confirmed bounce candidates.")

    if skipped:
        job_append(job_id, f"Skipped {len(skipped)} non-candidate selected targets.")

    if total == 0:
        job_set(job_id, status="complete", percent=100, current="No eligible bounce candidates selected.")
        return

    success_count = 0

    for index, target in enumerate(selected, start=1):
        ap = target.get("AP Hostname", "")
        sw = target.get("Switch Hostname", "")
        port = target.get("Switch Port", "")

        job_set(job_id, percent=int(((index - 1) / total) * 100))
        job_append(job_id, f"[{index}/{total}] Bouncing {ap} on {sw} {port}")

        ok, message = bounce_access_layer_target(
            target=target,
            username=state.CAT_USERNAME,
            password=state.CAT_PASSWORD,
            delay_seconds=delay_seconds,
        )

        if ok:
            success_count += 1

        job_add_result(job_id, f"{ap} / {sw} {port}", ok, message)
        job_append(job_id, f"[{index}/{total}] {message}")
        job_set(job_id, percent=int((index / total) * 100))

    state.AP_UPLINK_LAST_BOUNCE_TIME = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state.AP_UPLINK_LAST_BOUNCE_ATTEMPTED = total
    state.AP_UPLINK_LAST_BOUNCE_SUCCESS = success_count

    job_set(job_id, status="complete", percent=100, current="Guarded bounce complete.")
