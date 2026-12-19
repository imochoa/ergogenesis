#!/usr/bin/env python3
"""Check that the three copies of the pin map agree.

`hardware/ergogen/config.yaml` (`mcu-fp`, `Pxx: <key>`) is what the PCB wires.
The right half reads its keys on exactly those pins. The left half is the same
reversible board flipped over, so each key lands on the Pro Micro pin on the
opposite side of the controller; pins 0 and 1 keep their place through the
footprint's jumpers.

    python3 firmware/scripts/check_pin_map.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "hardware/ergogen/config.yaml"
SHIELD = REPO / "firmware/config/boards/shields/ergogenesis"
LEFT = SHIELD / "ergogenesis.dtsi"
RIGHT = SHIELD / "ergogenesis_right.overlay"

# kscan index order, as documented in ergogenesis.dtsi.
KEYS = [
    f"{column}_{row}"
    for row in ("top", "home", "bottom")
    for column in ("pinky", "ring", "middle", "index", "inner")
] + ["near_thumb", "home_thumb", "far_thumb"]

# Pro Micro pins that face each other across the controller.
PAIRS = [(2, 21), (3, 20), (4, 19), (5, 18), (6, 15), (7, 14), (8, 16), (9, 10)]
MIRROR = {0: 0, 1: 1} | dict(PAIRS) | {b: a for a, b in PAIRS}


def config_pins() -> dict[str, int]:
    """Key name -> pin from the uncommented `Pxx: <zone>_<key>` lines."""
    found = re.findall(
        r"^\s+P(\d+):\s+(?:grid-zn|thumb-zn)_(\w+)", CONFIG.read_text(), flags=re.M
    )
    return {key: int(pin) for pin, key in found}


def kscan_pins(path: Path) -> list[int]:
    """Pins of the `input-gpios` list, in kscan index order."""
    return [
        int(pin)
        for pin in re.findall(
            r"^\s*[=,]\s*<&pro_micro\s+(\d+)\s", path.read_text(), flags=re.M
        )
    ]


def main() -> int:
    config, left, right = config_pins(), kscan_pins(LEFT), kscan_pins(RIGHT)
    errors = []
    if sorted(config) != sorted(KEYS):
        errors.append(f"{CONFIG.name}: expected one pin for each of {len(KEYS)} keys")
    for path, pins in ((LEFT, left), (RIGHT, right)):
        if len(pins) != len(KEYS):
            errors.append(f"{path.name}: {len(pins)} input-gpios, expected {len(KEYS)}")
    if not errors:
        for index, key in enumerate(KEYS):
            pin = config[key]
            if right[index] != pin:
                errors.append(
                    f"{RIGHT.name} idx {index} ({key}): pin {right[index]}, "
                    f"{CONFIG.name} says P{pin}"
                )
            if left[index] != MIRROR.get(pin):
                errors.append(
                    f"{LEFT.name} idx {index} ({key}): pin {left[index]}, "
                    f"mirror of P{pin} is {MIRROR.get(pin)}"
                )
    for error in errors:
        print(f"pin map mismatch: {error}", file=sys.stderr)
    if not errors:
        print(f"pin map ok: {len(KEYS)} keys agree in all three files")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
