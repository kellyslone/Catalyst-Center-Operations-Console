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

import re
from datetime import datetime


def now_stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def console_log(message):
    print(f"[{now_stamp()}] {message}", flush=True)


def safe_get(record, *keys, default=""):
    for key in keys:
        value = record.get(key)
        if value not in (None, "", [], {}):
            return str(value)
    return default


def normalize_mac(value):
    if not value:
        return ""
    cleaned = re.sub(r"[^0-9a-fA-F]", "", str(value))
    if len(cleaned) != 12:
        return str(value).lower()
    return ":".join(cleaned[i:i + 2] for i in range(0, 12, 2)).lower()


def normalize_timestamp(value):
    if value in (None, "", "N/A"):
        return ""
    try:
        if isinstance(value, int) or str(value).isdigit():
            value_int = int(value)
            if value_int > 100000000000:
                return datetime.fromtimestamp(value_int / 1000).strftime("%Y-%m-%d %H:%M:%S")
            return datetime.fromtimestamp(value_int).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    return str(value)
