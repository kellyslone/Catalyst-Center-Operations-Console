# Troubleshooting

## CAT_CENTERS is empty

Open `config.py` and set your Catalyst Center hostnames:

```python
CAT_CENTERS = [
    "catcenter-primary.example.edu",
    "catcenter-secondary.example.edu",
]
```

Do not include `https://` or trailing slashes.

## Authentication failed

If username/password authentication fails, CCOC prompts again up to three attempts.

Check:

- Username
- Password
- VPN/network access
- Catalyst Center hostname in `config.py`
- Account API permissions
- Account lockout policies

## Port 5050 already in use

macOS/Linux:

```bash
lsof -i :5050
kill <PID>
python ccoc.py
```

## Browser still shows old version

Stop the app, restart it, and hard-refresh the browser.

- macOS Chrome/Edge: `Cmd + Shift + R`
- Windows Chrome/Edge: `Ctrl + F5`
