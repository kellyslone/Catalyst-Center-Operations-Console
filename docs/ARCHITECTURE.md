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
