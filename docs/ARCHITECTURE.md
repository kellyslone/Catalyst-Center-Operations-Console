# Architecture

```text
Catalyst Center
      |
      | REST API
      v
NetOps Recovery Console (Flask)
      |
      +--> Browser UI
      |
      +--> XLSX Export
      |
      +--> Switch SSH
              |
              v
        Catalyst Switches
```

## Current Functionality

The first working module focuses on unreachable AP recovery:

- Pull unreachable device inventory from Catalyst Center.
- Identify APs.
- Locate last-known switch and switchport.
- Validate switchport evidence by SSH.
- Recommend recovery actions.
- Safely bounce selected switchports.
- Safely delete stale Catalyst Center records.
- Export XLSX reports.

## Future Direction

The application is intentionally named NetOps Recovery Console because future modules may include:

- Switch recovery
- Wired device recovery
- Inventory cleanup
- Bounce center
- Recovery history
- Scheduled snapshots
- Hosted multi-user mode

# v1.1 Architecture Direction

## Platform Model

CCOC is moving from a single workflow into a module-based operations console.

Planned top-level modules:

- Device Recovery
- Access Layer Health
- Wireless Hardware
- Inventory
- Reports
- Settings

## Access Layer Health

The Access Layer Health module adapts the AP speed/CDP/TDR audit workflow into an interactive CCOC module.

The source workflow is based on the existing scheduled AP speed audit script, which uses Catalyst Center for switch inventory scope, switch SSH/CDP for AP-to-port mapping, and interface status/TDR data for speed and cabling evaluation. :contentReference[oaicite:0]{index=0}

## Design Rules

- XLSX export reports all AP speed findings.
- The web troubleshooting workflow focuses only on AP-suspected issues.
- Cable/path suspected issues are reported but not acted on by default.
- TDR and interface diagnostics are only run for AP-suspected issues in v1.1.
- No scheduler or email in the web module.
- No hardcoded environment-specific values.
- No stored credentials.

## Planned Files

- access_layer_health.py
- templates/access_layer_health.html
- updates to ccoc.py routes
- README.md updates
- CHANGELOG.md updates
- ROADMAP.md updates
