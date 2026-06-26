"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    Configuration Loader

Description:
    Loads public default configuration from config.py and optionally applies
    private local overrides from config.local.py.

Author:
    Kelly Slone
    Associate Director, Network Operations

Email:
    kelly.slone@marshall.edu

LinkedIn:
    https://www.linkedin.com/in/kelly-slone-57369484/

Version:
    1.1.0-dev

License:
    MIT
==============================================================================
"""

from pathlib import Path
import importlib.util

from config import *  # noqa: F401,F403

LOCAL_CONFIG = Path(__file__).resolve().parent / "config.local.py"

if LOCAL_CONFIG.exists():
    spec = importlib.util.spec_from_file_location("config_local", LOCAL_CONFIG)
    config_local = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_local)

    for name in dir(config_local):
        if name.isupper():
            globals()[name] = getattr(config_local, name)
