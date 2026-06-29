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

#!/usr/bin/env python3
"""
===============================================================================
Script Name: ccoc.py
===============================================================================

Author: Kelly Slone
Email: kelly.slone@marshall.edu

Version: v0.7.0-beta
Created: 2026-06-25
Last Modified: 2026-06-25

Purpose
-------
 Catalyst Center Operations Console.

Local Flask console for reviewing, validating, bouncing, and deleting unreachable
Catalyst Center network inventory records.

Major v5 Direction
--------------
Cisco APs commonly have multiple MAC addresses. The switch usually learns the
Ethernet MAC, while Catalyst Center may expose Base Radio MAC or another AP MAC.

This version keeps AP recovery logic but presents it as a broader NetOps recovery console. It does NOT compare only one "expected MAC".
It builds a Known AP MACs identity set and compares the switch-learned MAC against
all known AP MACs.

===============================================================================
"""

import getpass
import sys

import urllib3
from flask import Flask, jsonify, redirect, render_template, request, url_for, send_file

import state
from catcenter import authenticate_all
from classification import recommendation, refresh_derived_fields, state_css, state_pill
from config_loader import FLASK_HOST, FLASK_PORT, SCRIPT_FILE, SCRIPT_NAME, SCRIPT_VERSION, ORGANIZATION_NAME, APP_DISPLAY_NAME, APP_TAGLINE, BROWSER_TITLE, CAT_CENTERS
from jobs import (
    create_job,
    run_bounce_job,
    run_delete_job,
    run_refresh_job,
    run_thread,
    run_validation_job,
    run_ap_uplink_health_refresh_job,
    run_ap_uplink_health_diagnostics_job,
    run_ap_uplink_health_bounce_job,
)
from utils import console_log
from xlsx import export_excel
from ap_uplink_health.analyzer import analyze_rows, build_summary, filter_interactive_targets
from ap_uplink_health.live import collect_ap_uplink_health
from ap_uplink_health.exporter import create_ap_uplink_health_workbook, create_access_layer_worklist_workbook

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)


def print_banner():
    print("=" * 79)
    print(f"{SCRIPT_NAME} ({SCRIPT_VERSION})")
    print("=" * 79)
    print(f"Script file: {SCRIPT_FILE}")
    print()





def validate_startup_config():
    missing = []

    if not CAT_CENTERS:
        missing.append("CAT_CENTERS is empty in config.py")

    if any(str(host).strip().lower().startswith(("http://", "https://")) for host in CAT_CENTERS):
        missing.append("CAT_CENTERS entries should be hostnames only, without http:// or https://")

    if any(str(host).strip().endswith("/") for host in CAT_CENTERS):
        missing.append("CAT_CENTERS entries should not include trailing slashes")

    if any("example." in str(host).lower() or "change_me" in str(host).lower() for host in CAT_CENTERS):
        missing.append("CAT_CENTERS still contains placeholder/example values")

    if missing:
        print()
        print("=" * 79)
        print("Configuration required before first run")
        print("=" * 79)
        for item in missing:
            print(f"- {item}")
        print()
        print("Open config.py and set your Catalyst Center hostnames, for example:")
        print()
        print("CAT_CENTERS = [")
        print('    "catcenter-primary.example.edu",')
        print('    "catcenter-secondary.example.edu",')
        print("]")
        print()
        print("Do not include https:// and do not include a trailing slash.")
        print()
        print("Then run again:")
        print("python ccoc.py")
        print("=" * 79)
        print()
        raise SystemExit(2)

def prompt_credentials():
    """
    Collect Catalyst Center credentials interactively.

    Passwords are intentionally not written to disk by this application.
    """
    username = input("Catalyst Center username: ").strip()
    password = getpass.getpass("Catalyst Center password: ")

    if not username or not password:
        raise ValueError("Catalyst Center username and password are required.")

    return username, password


def build_device_recovery_context():
    for row in state.DEVICE_ROWS:
        refresh_derived_fields(row)

    model_counts = {}
    for row in state.DEVICE_ROWS:
        model = row.get("Platform") or "Unknown"
        model_counts[model] = model_counts.get(model, 0) + 1

    model_summary = sorted(model_counts.items(), key=lambda item: item[1], reverse=True)

    total = len(state.DEVICE_ROWS)
    ports_found = len([r for r in state.DEVICE_ROWS if r.get("Connected Port") not in ("", "Not Found", "Unknown Switch Port")])
    known_mac_matches = len([r for r in state.DEVICE_ROWS if r.get("MAC Match") == "Known AP MAC Match"])
    replacement_count = len([r for r in state.DEVICE_ROWS if recommendation(r) == "Replacement AP Found"])
    new_ap_count = len([r for r in state.DEVICE_ROWS if recommendation(r) == "Provision New AP"])
    ieee_pd_count = len([r for r in state.DEVICE_ROWS if r.get("PoE Device") == "IEEE PD"])
    candidate_count = len([r for r in state.DEVICE_ROWS if r.get("Delete Candidate") == "Yes"])

    state_buttons = [
        ("Bounce Recommended", "state-bounce", "●", "Bounce"),
        ("IEEE PD Bounce", "state-ieee", "⚡", "IEEE PD"),
        ("Replacement AP Found", "state-replacement", "↻", "Replacement"),
        ("Provision New AP", "state-newap", "+", "Provision"),
        ("Check cabling/PoE", "state-cabling", "◆", "Cabling/PoE"),
        ("Find Port", "state-find", "⌕", "Find Port"),
        ("Wrong Device Connected", "state-wrong", "!", "Wrong Device"),
        ("Delete Stale Record", "state-delete", "−", "Delete"),
        ("Review", "state-review", "◉", "Review"),
    ]

    state_counts = {button_state: 0 for button_state, *_ in state_buttons}
    for row in state.DEVICE_ROWS:
        row_state = recommendation(row)
        state_counts[row_state] = state_counts.get(row_state, 0) + 1

    state_counts = {button_state: 0 for button_state, *_ in state_buttons}
    for row in state.DEVICE_ROWS:
        row_state = recommendation(row)
        state_counts[row_state] = state_counts.get(row_state, 0) + 1

    table_headers = [
        "Select", "Recommendation", "Confidence", "Hostname", "Mgmt IP", "Platform", "Last Seen",
        "Site", "Last Switch", "Last Port", "Port Desc", "Port Status", "PoE",
        "PoE Device", "Speed", "Ethernet MAC", "Seen IP", "DNS", "Summary", "Source",
    ]

    return dict(
        script_name=SCRIPT_NAME,
        header_title=APP_DISPLAY_NAME,
        header_subtitle="Find it. Verify it. Recover it.",
        project_name=APP_DISPLAY_NAME,
        project_tagline=APP_TAGLINE,
        browser_title=BROWSER_TITLE,
        app_version=SCRIPT_VERSION,
        organization_name=ORGANIZATION_NAME,
        rows=state.DEVICE_ROWS,
        total=total,
        ports_found=ports_found,
        known_mac_matches=known_mac_matches,
        replacement_count=replacement_count,
        new_ap_count=new_ap_count,
        ieee_pd_count=ieee_pd_count,
        candidate_count=candidate_count,
        model_summary=model_summary,
        last_refresh=state.LAST_REFRESH_TIME,
        last_export=state.LAST_EXPORT_FILE,
        last_action=state.LAST_ACTION_SUMMARY,
        activity=state.ACTIVITY_LOG,
        recommendation=recommendation,
        state_pill=state_pill,
        state_css=state_css,
        state_buttons=state_buttons,
        state_counts=state_counts,
        table_headers=table_headers,
    )


@app.route("/")
def dashboard():
    context = build_device_recovery_context()

    ap_rows = getattr(state, "AP_UPLINK_ROWS", [])
    ap_summary = build_summary(ap_rows, getattr(state, "AP_UPLINK_FAILURES", [])) if ap_rows else {}

    ap_bounce_candidates = len([
        row for row in getattr(state, "AP_UPLINK_DIAGNOSTICS", [])
        if row.get("Bounce Candidate") == "Yes"
    ])
    ap_suspected = ap_summary.get("ap_suspected", 0)
    ap_attention = ap_suspected + ap_bounce_candidates

    if ap_bounce_candidates:
        ap_next_action = "Review remediation queue"
    elif ap_suspected:
        ap_next_action = "Run diagnostics/TDR"
    elif ap_summary.get("total_aps", 0):
        ap_next_action = "No AP uplink action pending"
    else:
        ap_next_action = "Run AP uplink assessment"

    if context.get("total", 0):
        device_next_action = "Verify unavailable device evidence"
    else:
        device_next_action = "Refresh availability assessment"

    context.update({
        "ap_uplink_total": ap_summary.get("total_aps", 0),
        "ap_uplink_attention": ap_attention,
        "ap_uplink_suspected": ap_suspected,
        "ap_uplink_bounce_candidates": ap_bounce_candidates,
        "ap_uplink_last_refresh": getattr(state, "AP_UPLINK_LAST_REFRESH_TIME", None),
        "ap_uplink_last_diagnostics": getattr(state, "AP_UPLINK_LAST_DIAGNOSTICS_TIME", None),
        "ap_uplink_last_bounce": getattr(state, "AP_UPLINK_LAST_BOUNCE_TIME", None),
        "ap_uplink_next_action": ap_next_action,
        "device_next_action": device_next_action,
        "operations_attention_total": context.get("total", 0) + ap_attention,
    })

    return render_template("index.html", **context)


@app.route("/device-recovery")
def device_recovery():
    context = build_device_recovery_context()
    return render_template("device_recovery.html", **context)


@app.route("/device-recovery/help")
def device_recovery_help():
    return render_template(
        "device_recovery_help.html",
        project_name=APP_DISPLAY_NAME,
        project_tagline=APP_TAGLINE,
        browser_title="Device Recovery Help",
        organization_name=ORGANIZATION_NAME,
        app_version=SCRIPT_VERSION,
    )


@app.route("/ap-uplink-health")
def ap_uplink_health():
    analyzed_rows = analyze_rows(state.AP_UPLINK_ROWS)
    summary = build_summary(state.AP_UPLINK_ROWS, state.AP_UPLINK_FAILURES)
    interactive_rows = filter_interactive_targets(state.AP_UPLINK_ROWS)

    diagnostics_run_count = len(state.AP_UPLINK_DIAGNOSTICS)
    bounce_candidate_count = len([
        row for row in state.AP_UPLINK_DIAGNOSTICS
        if row.get("Bounce Candidate") == "Yes"
    ])
    diagnostics_status = "Complete" if diagnostics_run_count else "Not Run"
    remediation_status = "Ready" if bounce_candidate_count else ("Waiting" if diagnostics_run_count else "Blocked")

    return render_template(
        "ap_uplink_health.html",
        project_name=APP_DISPLAY_NAME,
        project_tagline=APP_TAGLINE,
        browser_title=BROWSER_TITLE,
        organization_name=ORGANIZATION_NAME,
        app_version=SCRIPT_VERSION,
        rows=analyzed_rows,
        summary=summary,
        interactive_rows=interactive_rows,
        failures=state.AP_UPLINK_FAILURES,
        diagnostics=state.AP_UPLINK_DIAGNOSTICS,
        last_refresh=state.AP_UPLINK_LAST_REFRESH_TIME,
        last_export=state.AP_UPLINK_LAST_EXPORT_FILE,
        bounce_candidate_count=bounce_candidate_count,
        diagnostics_run_count=diagnostics_run_count,
        diagnostics_status=diagnostics_status,
        remediation_status=remediation_status,
        last_diagnostics_time=getattr(state, "AP_UPLINK_LAST_DIAGNOSTICS_TIME", None),
        last_diagnostics_count=getattr(state, "AP_UPLINK_LAST_DIAGNOSTICS_COUNT", 0),
        last_bounce_time=getattr(state, "AP_UPLINK_LAST_BOUNCE_TIME", None),
        last_bounce_attempted=getattr(state, "AP_UPLINK_LAST_BOUNCE_ATTEMPTED", 0),
        last_bounce_success=getattr(state, "AP_UPLINK_LAST_BOUNCE_SUCCESS", 0),
    )


@app.route("/start-ap-uplink-health-refresh-job", methods=["POST"])
def start_ap_uplink_health_refresh_job():
    if not state.CAT_USERNAME or not state.CAT_PASSWORD:
        return jsonify({"ok": False, "error": "Not authenticated."})

    job_id = create_job("AP Uplink Health Refresh", reload_dashboard=False)
    run_thread(run_ap_uplink_health_refresh_job, job_id)

    return jsonify({"ok": True, "job_id": job_id})


@app.route("/ap-uplink-health/export")
def export_ap_uplink_health():
    output_file = create_ap_uplink_health_workbook(
        output_dir=__import__("config_loader").RESULTS_DIR,
        ap_rows=state.AP_UPLINK_ROWS,
        failures=state.AP_UPLINK_FAILURES,
        diagnostics=state.AP_UPLINK_DIAGNOSTICS,
    )

    state.AP_UPLINK_LAST_EXPORT_FILE = str(output_file)

    return send_file(
        output_file,
        as_attachment=True,
        download_name=output_file.name,
    )


@app.route("/ap-uplink-health/export-worklist")
def export_ap_uplink_worklist():
    output_file = create_access_layer_worklist_workbook(
        output_dir=__import__("config_loader").RESULTS_DIR,
        ap_rows=state.AP_UPLINK_ROWS,
        diagnostics=state.AP_UPLINK_DIAGNOSTICS,
    )

    return send_file(
        output_file,
        as_attachment=True,
        download_name=output_file.name,
    )


@app.route("/ap-uplink-health/help")
def ap_uplink_health_help():
    return render_template(
        "ap_uplink_health_help.html",
        project_name=APP_DISPLAY_NAME,
        project_tagline=APP_TAGLINE,
        browser_title="AP Uplink Health Help",
        organization_name=ORGANIZATION_NAME,
        app_version=SCRIPT_VERSION,
    )


@app.route("/help")
def help_page():
    return render_template(
        "help.html",
        header_title=" Catalyst Center Operations Console Help / README",
        header_subtitle="Plain-English guide for using the tool safely.",
    )


@app.route("/export")
def export():
    output_file = export_excel(state.DEVICE_ROWS)
    return send_file(
        output_file,
        as_attachment=True,
        download_name=output_file.name,
    )


@app.route("/start-refresh-job", methods=["POST"])
def start_refresh_job():
    job_id = create_job("Refresh Inventory", reload_dashboard=False)
    run_thread(run_refresh_job, job_id)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/start-validate-job", methods=["POST"])
def start_validate_job():
    payload = request.get_json(silent=True) or {}
    keys = payload.get("device_keys", [])
    job_id = create_job("Validate Selected Ports", reload_dashboard=False)
    run_thread(run_validation_job, job_id, keys)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/start-bounce-job", methods=["POST"])
def start_bounce_job():
    payload = request.get_json(silent=True) or {}
    keys = payload.get("device_keys", [])
    confirm_text = payload.get("confirm_text", "")
    delay_seconds = int(payload.get("delay_seconds", 0))

    if confirm_text != "BOUNCE":
        return jsonify({"ok": False, "error": "Confirmation text did not match BOUNCE."})

    delay_seconds = max(0, min(delay_seconds, 300))

    job_id = create_job("Bounce Selected Ports", reload_dashboard=False)
    run_thread(run_bounce_job, job_id, keys, delay_seconds)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/start-delete-job", methods=["POST"])
def start_delete_job():
    payload = request.get_json(silent=True) or {}
    keys = payload.get("device_keys", [])
    confirm_text = payload.get("confirm_text", "")

    if confirm_text != "DELETE":
        return jsonify({"ok": False, "error": "Confirmation text did not match DELETE."})

    job_id = create_job("Delete Selected Devices", reload_dashboard=False)
    run_thread(run_delete_job, job_id, keys)
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/start-ap-uplink-health-diagnostics-job", methods=["POST"])
def start_ap_uplink_health_diagnostics_job():
    if not state.CAT_USERNAME or not state.CAT_PASSWORD:
        return jsonify({"ok": False, "error": "Not authenticated."})

    data = request.get_json(silent=True) or {}
    target_keys = data.get("target_keys", [])

    if not target_keys:
        return jsonify({"ok": False, "error": "No targets selected."})

    job_id = create_job("AP Uplink Diagnostics/TDR", reload_dashboard=False)
    run_thread(run_ap_uplink_health_diagnostics_job, job_id, target_keys)

    return jsonify({"ok": True, "job_id": job_id})


@app.route("/start-ap-uplink-health-bounce-job", methods=["POST"])
def start_ap_uplink_health_bounce_job():
    if not state.CAT_USERNAME or not state.CAT_PASSWORD:
        return jsonify({"ok": False, "error": "Not authenticated."})

    data = request.get_json(silent=True) or {}
    target_keys = data.get("target_keys", [])
    confirm_text = data.get("confirm_text", "")
    delay_seconds = int(data.get("delay_seconds", 0) or 0)

    if confirm_text != "BOUNCE":
        return jsonify({"ok": False, "error": "Confirmation failed."})

    if not target_keys:
        return jsonify({"ok": False, "error": "No targets selected."})

    job_id = create_job("AP Uplink Guarded Bounce", reload_dashboard=False)
    run_thread(run_ap_uplink_health_bounce_job, job_id, target_keys, delay_seconds)

    return jsonify({"ok": True, "job_id": job_id})



@app.route("/debug/ap-uplink-summary")
def debug_ap_uplink_summary():
    from collections import Counter
    analyzed = analyze_rows(state.AP_UPLINK_ROWS)
    return {
        "raw_rows": len(state.AP_UPLINK_ROWS),
        "summary": build_summary(state.AP_UPLINK_ROWS, state.AP_UPLINK_FAILURES),
        "meets_expected_speed": dict(Counter(row.get("Meets Expected Speed") for row in state.AP_UPLINK_ROWS)),
        "health_buckets": dict(Counter(row.get("Health Bucket") for row in analyzed)),
    }


@app.route("/job-status/<job_id>")
def job_status(job_id):
    with state.JOBS_LOCK:
        job = state.JOBS.get(job_id)
        if not job:
            return jsonify({
                "status": "missing",
                "percent": 0,
                "log": [],
                "results": [],
                "current": "",
                "reload_dashboard": False,
            })
        return jsonify(job)


def main():
    print_banner()
    validate_startup_config()

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            print()
            print(f"Authentication attempt {attempt} of {max_attempts}")
            state.CAT_USERNAME, state.CAT_PASSWORD = prompt_credentials()
            authenticate_all(state.CAT_USERNAME, state.CAT_PASSWORD)
            break

        except KeyboardInterrupt:
            print()
            print("Startup cancelled by user.")
            raise SystemExit(130)

        except Exception as exc:
            print()
            print("=" * 79)
            print("Authentication failed")
            print("=" * 79)
            print(f"Reason: {exc}")
            print()
            print("Check username, password, Catalyst Center hostnames, VPN/network access,")
            print("and account permissions, then try again.")
            print("=" * 79)
            print()

            state.CAT_USERNAME = None
            state.CAT_PASSWORD = None
            state.TOKENS = {}

            if attempt >= max_attempts:
                print(f"Maximum authentication attempts reached ({max_attempts}). Exiting.")
                raise SystemExit(2)

    print()
    print("Starting local Flask app...")
    print(f"Open: http://{FLASK_HOST}:{FLASK_PORT}")
    print()

    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
