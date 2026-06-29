"""
Configuration for Catalyst Center Operations Console (CCOC).

Edit this file for your environment before first run.
No credentials should be stored here.
"""

from pathlib import Path

SCRIPT_NAME = "Catalyst Center Operations Console"
SCRIPT_FILE = "ccoc.py"
SCRIPT_VERSION = "v0.7.0-beta"

ORGANIZATION_NAME = ""
APP_DISPLAY_NAME = "Catalyst Center Operations Console"
APP_SHORT_NAME = "CCOC"
APP_TAGLINE = "Find it. Verify it. Recover it."
BROWSER_TITLE = "Catalyst Center Operations Console"

# Configure one or more Catalyst Center hosts.
# Do not include https:// or a trailing slash.
#
# Example:
# CAT_CENTERS = [
#     "catcenter-primary.example.edu",
#     "catcenter-secondary.example.edu",
# ]
CAT_CENTERS = []

SSL_VERIFY = False
REQUEST_TIMEOUT = 45
PAGE_SIZE = 500

FLASK_HOST = "127.0.0.1"
FLASK_PORT = 5050

POST_BOUNCE_REFRESH_WAIT_SECONDS = 60
MAX_WORKERS = 20
TDR_DELAY_SECONDS = 10
LOG_LEVEL = "INFO"

# Future hosted authentication placeholders.
# These are not active in v0.7.0-beta.
USE_LDAP = False
LDAP_SERVER = ""
LDAP_DOMAIN = ""

PROJECT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = PROJECT_DIR / "Results"
INPUT_DIR = PROJECT_DIR / "Input_Files"
LOG_DIR = PROJECT_DIR / "Logs"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
INPUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
