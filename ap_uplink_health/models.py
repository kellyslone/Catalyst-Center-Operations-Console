"""
==============================================================================
Catalyst Center Operations Console (CCOC)

Module:
    Access Layer Health - Models and Speed Logic

Description:
    AP model normalization, Wi-Fi generation classification, AP maximum uplink
    speed expectations, interface speed parsing, and speed status evaluation.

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

from __future__ import annotations

import re


def normalize_ap_model(model: str | None) -> str:
    text = str(model or "").upper()

    patterns = [
        r"(CW9179F|CW9178I|CW9176I|CW9176D1|CW9174I|CW9174E|CW9172I|CW9172H|CW9171I)",
        r"(C9179F|C9178I|C9176I|C9176D1|C9174I|C9174E|C9172I|C9172H|C9171I)",
        r"(9179F|9178I|9176I|9176D1|9174I|9174E|9172I|9172H|9171I)",
        r"(CW9166I|CW9166D1|CW9164I|CW9163E|CW9162I)",
        r"(C9166I|C9166D1|C9164I|C9163E|C9162I)",
        r"(9166I|9166D1|9164I|9163E|9162I)",
        r"(9136I|9130AXI|9130AXE|9124AXI|9124AXD|9124AXE|9120AXI|9120AXE|9117AXI|9117AXE|9115AXI|9115AXE|9105AXI|9105AXW|9105AXD)",
        r"(4800I|4800E|4800)",
        r"(3802I|3802E|3800I|3800E)",
        r"(2802I|2802E|2800I|2800E)",
        r"(1852I|1852E|1850I|1850E)",
        r"(1832I|1832E|1830I|1830E)",
        r"(1815I|1815W|1815T|1815M)",
        r"(3702I|3702E|3700I|3700E)",
        r"(2702I|2702E|2700I|2700E)",
        r"(1562I|1562D|1562E|1560I)",
        r"(1542I|1542D|1540I)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)

    return "UNKNOWN"


def canonical_ap_model(model: str | None) -> str:
    model = normalize_ap_model(model)

    if model.startswith("CW"):
        return model[2:]

    if model.startswith("C") and re.match(r"C\d", model):
        return model[1:]

    return model


def get_wifi_version(model: str | None) -> str:
    model = canonical_ap_model(model)

    wifi7 = {"9179F", "9178I", "9176I", "9176D1", "9174I", "9174E", "9172I", "9172H", "9171I"}
    wifi6e = {"9136I", "9162I", "9163E", "9164I", "9166I", "9166D1"}
    wifi6 = {
        "9105AXI", "9105AXW", "9105AXD", "9115AXI", "9115AXE", "9117AXI", "9117AXE",
        "9120AXI", "9120AXE", "9124AXI", "9124AXD", "9124AXE", "9130AXI", "9130AXE",
    }

    if model in wifi7:
        return "WiFi7"
    if model in wifi6e:
        return "WiFi6E"
    if model in wifi6:
        return "WiFi6"
    if model != "UNKNOWN":
        return "WiFi5/Legacy"

    return "Unknown"


def get_ap_max_speed_mbps(model: str | None) -> int:
    model = canonical_ap_model(model)

    speed_map = {
        "9179F": 10000, "9178I": 10000, "9176I": 10000, "9176D1": 10000,
        "9174I": 5000, "9174E": 5000, "9172I": 2500, "9172H": 2500, "9171I": 2500,
        "9166I": 5000, "9166D1": 5000, "9164I": 2500, "9163E": 2500, "9162I": 2500,
        "9136I": 5000, "9130AXI": 5000, "9130AXE": 5000, "9124AXI": 2500,
        "9124AXD": 2500, "9124AXE": 2500, "9120AXI": 2500, "9120AXE": 2500,
        "9117AXI": 5000, "9117AXE": 5000, "9115AXI": 2500, "9115AXE": 2500,
        "9105AXI": 1000, "9105AXW": 1000, "9105AXD": 1000,
        "4800I": 5000, "4800E": 5000, "4800": 5000, "3802I": 5000, "3802E": 5000,
        "3800I": 5000, "3800E": 5000,
    }

    return speed_map.get(model, 1000)


def speed_text_to_mbps(speed: str | None) -> int | None:
    text = str(speed or "").strip().lower()

    if not text or text in {"auto", "a-full", "full"}:
        return None

    if "10000" in text or "10g" in text:
        return 10000
    if "5000" in text or "5g" in text:
        return 5000
    if "2500" in text or "2.5g" in text:
        return 2500
    if "1000" in text or "1g" in text:
        return 1000
    if "100" in text:
        return 100
    if "10" in text:
        return 10

    return None


def format_speed(mbps: int | None) -> str:
    if mbps is None:
        return ""

    if mbps >= 1000:
        return f"{mbps / 1000:g} Gbps"

    return f"{mbps} Mbps"


def normalize_interface_name(name: str | None) -> str:
    if not name:
        return ""

    result = str(name).strip()
    replacements = {
        "TenGigabitEthernet": "Te",
        "TwoGigabitEthernet": "Tw",
        "FiveGigabitEthernet": "Fi",
        "GigabitEthernet": "Gi",
        "TwentyFiveGigabitEthernet": "Twe",
        "TwentyFiveGigE": "Twe",
        "FortyGigabitEthernet": "Fo",
        "HundredGigabitEthernet": "Hu",
        "HundredGigE": "Hu",
    }

    for long_name, short_name in replacements.items():
        result = result.replace(long_name, short_name)

    return result


def get_port_capability_mbps(interface_name: str | None, actual_mbps: int | None = None) -> int | None:
    port = str(interface_name or "").lower()

    if port.startswith(("tengigabitethernet", "te")):
        capability = 10000
    elif port.startswith(("fivegigabitethernet", "fi")):
        capability = 5000
    elif port.startswith(("twogigabitethernet", "tw")):
        capability = 2500
    elif port.startswith(("gigabitethernet", "gi")):
        capability = 1000
    else:
        capability = actual_mbps

    if actual_mbps is not None and capability is not None:
        capability = max(capability, actual_mbps)

    return capability


def evaluate_speed_status(
    actual_mbps: int | None,
    ap_max_mbps: int,
    port_capability_mbps: int | None,
) -> tuple[str, int]:
    if port_capability_mbps is None:
        effective_expected_mbps = ap_max_mbps
    else:
        effective_expected_mbps = min(ap_max_mbps, port_capability_mbps)

    if actual_mbps is None:
        return "Unknown", effective_expected_mbps

    if port_capability_mbps is not None and port_capability_mbps < ap_max_mbps and actual_mbps >= port_capability_mbps:
        return "No - Port", effective_expected_mbps

    if ap_max_mbps == 10000 and port_capability_mbps == 10000 and actual_mbps == 5000:
        return "No - Cable/Path", effective_expected_mbps

    if actual_mbps >= effective_expected_mbps:
        return "Yes", effective_expected_mbps

    return "No - AP", effective_expected_mbps
