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
    1.0.0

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
