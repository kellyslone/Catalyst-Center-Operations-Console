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

CAT_USERNAME = None
CAT_PASSWORD = None

TOKENS = {}

DEVICE_ROWS = []
ALL_DEVICE_INDEX_BY_MAC = {}
ALL_DEVICE_INDEX_BY_NAME = {}

LAST_EXPORT_FILE = None
LAST_REFRESH_TIME = None
LAST_ACTION_SUMMARY = ""
ACTIVITY_LOG = []

JOBS = {}
JOBS_LOCK = threading.Lock()

# AP Uplink Health runtime state
AP_UPLINK_ROWS = []
AP_UPLINK_FAILURES = []
AP_UPLINK_DIAGNOSTICS = []
AP_UPLINK_LAST_REFRESH_TIME = None
AP_UPLINK_LAST_EXPORT_FILE = None

# AP Uplink Health action history
AP_UPLINK_LAST_DIAGNOSTICS_TIME = None
AP_UPLINK_LAST_DIAGNOSTICS_COUNT = 0
AP_UPLINK_LAST_BOUNCE_TIME = None
AP_UPLINK_LAST_BOUNCE_ATTEMPTED = 0
AP_UPLINK_LAST_BOUNCE_SUCCESS = 0
