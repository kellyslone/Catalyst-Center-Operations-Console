"""
Configuration loader for Catalyst Center Operations Console (CCOC).
"""

from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent / "config.py"

if not CONFIG_PATH.exists():
    print()
    print("=" * 79)
    print("Configuration file missing")
    print("=" * 79)
    print("config.py was not found. Copy config.example.py to config.py and edit it:")
    print()
    print("    cp config.example.py config.py")
    print()
    print("Then set CAT_CENTERS and run again:")
    print()
    print("    python ccoc.py")
    print("=" * 79)
    print()
    raise SystemExit(2)

from config import *  # noqa: F401,F403
