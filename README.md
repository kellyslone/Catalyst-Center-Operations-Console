# Catalyst Center Operations Console (CCOC)

> **Find it. Verify it. Recover it.**

Catalyst Center Operations Console (CCOC) is an open-source Flask application that helps network engineers investigate, validate, recover, and clean up devices managed by Cisco Catalyst Center.

CCOC combines Catalyst Center APIs with live switch validation to provide evidence-based operational workflows rather than simple inventory reporting.

> **Disclaimer:** This project is an independent community tool and is not affiliated with, endorsed by, or supported by Cisco Systems.

## Features

- Catalyst Center API inventory collection
- Unreachable AP recovery workflow
- Last-known switch and switchport evidence
- Switchport validation using SSH
- Port description, port status, PoE, MAC, ARP, and DNS checks
- Guarded port bounce operations
- Guarded Catalyst Center inventory cleanup
- Recommendation-based operator workflow
- XLSX reporting
- Local Flask web UI
- Safe default `config.py` with empty `CAT_CENTERS`
- Interactive credential prompt with authentication retry handling

## Requirements

- Python 3.11 or newer recommended
- Network access to Cisco Catalyst Center
- Catalyst Center API access
- SSH access to switches for validation and bounce workflows
- A user account with appropriate Catalyst Center and switch privileges

## Installation

```bash
git clone https://github.com/kellyslone/catalyst-center-operations-console.git
cd catalyst-center-operations-console
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Windows PowerShell activation:

```powershell
.\venv\Scripts\Activate.ps1
```

## Configuration

Open `config.py` and set `CAT_CENTERS`.

```python
CAT_CENTERS = [
    "catcenter-primary.example.edu",
    "catcenter-secondary.example.edu",
]
```

For one Catalyst Center:

```python
CAT_CENTERS = [
    "catcenter.example.edu",
]
```

Do not include `https://` or trailing slashes.

Good:

```python
"catcenter.example.edu"
```

Bad:

```python
"https://catcenter.example.edu/"
```

## Authentication

CCOC prompts for a Catalyst Center username and password at startup.

Credentials are not stored in `config.py` and are not written to disk.

If authentication fails, CCOC displays a clear error and allows up to three attempts before exiting.

Future credential storage may be added using operating-system credential stores such as macOS Keychain or Windows Credential Manager.

## Run

```bash
python ccoc.py
```

Open:

```text
http://127.0.0.1:5050
```

## Basic Workflow

```text
Refresh Inventory
      |
      v
Review recommendations
      |
      v
Filter using Recovery Views
      |
      v
Select rows using Recovery Actions
      |
      v
Validate selected ports
      |
      v
Bounce selected ports if evidence supports it
      |
      v
Refresh inventory
      |
      v
Delete stale records only after verification
      |
      v
Export XLSX
```

## Safety

Validation is read-only.

Bounce requires typing `BOUNCE`.

Delete requires typing `DELETE`.

Delete removes the Catalyst Center inventory record only. It does not remove switch configuration and does not directly touch the device.

## Output

Generated reports are written to:

```text
Results/
```

Runtime logs and future persistent logs should use:

```text
Logs/
```

## Documentation

- [Architecture](docs/architecture.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Roadmap](docs/roadmap.md)
- [Project Principles](PROJECT_PRINCIPLES.md)

## Roadmap

Planned future work includes:

- Switch recovery workflows
- Inventory cleanup module
- Recovery history and audit trail
- Hosted deployment guide
- LDAP/AD authentication
- Background worker queue
- REST API
- Plugin/module framework
- Native desktop packaging for Windows and macOS

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

Please do not open public issues containing credentials, internal hostnames, IP addresses, or sensitive screenshots. See [SECURITY.md](SECURITY.md).

## License

MIT License. See [LICENSE](LICENSE).

## Author

Kelly Slone  
Associate Director, Network Operations  

Email: kelly.slone@marshall.edu  
LinkedIn: https://www.linkedin.com/in/kelly-slone-57369484/
