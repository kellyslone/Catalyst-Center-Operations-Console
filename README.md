# Catalyst Center Operations Console (CCOC)

> **An open-source operations workbench for Cisco Catalyst Center focused on evidence-driven workflows, guarded remediation, and actionable operational reporting.**

![Operations Mission Board](docs/images/01_operations_mission_board.png)

![Python](https://img.shields.io/badge/Python-3.11+-blue)
![Flask](https://img.shields.io/badge/Flask-Web%20UI-black)
![Cisco Catalyst Center](https://img.shields.io/badge/Cisco-Catalyst%20Center-1BA0D7)
![Status](https://img.shields.io/badge/Status-v0.7.0--beta-orange)
![License](https://img.shields.io/badge/License-MIT-green)

---

# Why CCOC?

Most network automation projects expose scripts.

CCOC exposes **operational workflows**.

Rather than asking operators to remember which script to run next, CCOC guides them through a consistent process:

> **Analyze → Review Evidence → Perform Guarded Action → Verify → Report**

The goal is simple:

**Find it. Verify it. Recover it.**

---

# Operational Workbenches

## Operations Mission Board

The Mission Board is the primary landing page.

It provides:

- Current operational focus
- Priority work queues
- Recent activity
- Module status
- Guided next action

![Mission Board](docs/images/05_dashboard_activity.png)

---

## Device Availability Workbench

Evidence-driven recovery for unreachable devices.

Features include:

- Intelligent recommendation engine
- Confidence scoring
- Switchport validation
- IEEE PD detection
- Guarded port bounce
- Safe stale record cleanup
- Live operator feedback
- Excel reporting

![Device Availability](docs/images/02_device_availability.png)

---

## Live Job Execution

Operational actions execute with live visibility.

Features include:

- Progress bars
- Streaming logs
- Live results
- Operator confirmations
- Action history

![Live Validation](docs/images/03_live_validation.png)

---

## AP Uplink Health

Analyze AP uplinks before taking action.

Current capabilities:

- Expected vs negotiated speed analysis
- AP speed mismatch detection
- Live interface diagnostics
- TDR testing
- Guided remediation queues
- Bounce candidate tracking
- Access-layer worklists
- XLSX reporting

![AP Uplink Health](docs/images/04_ap_uplink_health.png)

---

# Design Philosophy

CCOC intentionally favors **evidence before automation**.

Every operational workflow follows the same pattern:

1. Analyze
2. Review Evidence
3. Validate
4. Guarded Action
5. Verify
6. Export

The objective is to reduce operator error while preserving engineering visibility into every action.

---

# Technology

- Python
- Flask
- Cisco Catalyst Center APIs
- Netmiko
- OpenPyXL
- Pandas

---

# Current Release

**v0.7.0-beta**

Included:

- Operations Mission Board
- Device Availability Workbench
- AP Uplink Health
- Live Job Execution
- Guarded Recovery Workflows
- Multi-sheet Excel Reporting

---

# Roadmap

Upcoming workbenches:

- Switch Health
- Client Health
- PoE Health
- Configuration Compliance
- Certificate Monitoring
- Inventory Analytics
- Wireless Health

---

# Installation

```bash
git clone https://github.com/kellyslone/Catalyst-Center-Operations-Console.git

cd Catalyst-Center-Operations-Console

python -m venv venv

source venv/bin/activate

pip install -r requirements.txt

python ccoc.py
