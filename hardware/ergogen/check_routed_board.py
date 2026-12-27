#!/usr/bin/env python3
"""Check that the routed board still matches the board ergogen generates.

`manual/shield-pcb.kicad_pcb` is routed by hand and is the board that gets
ordered. `output/pcbs/shield-pcb.kicad_pcb` is regenerated from `config.yaml`,
which the case and the plates are also built from. This fails when a footprint,
its position or the net of one of its pads differs between the two.

    python3 hardware/ergogen/check_routed_board.py [generated] [routed]
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERATED = HERE / "output/pcbs/shield-pcb.kicad_pcb"
ROUTED = HERE / "manual/shield-pcb.kicad_pcb"


def footprints(path):
    """Reference -> ((x, y, rotation), {(pad, net)})."""
    found = {}
    for block in re.split(r"\n\s*\(footprint ", Path(path).read_text())[1:]:
        ref = re.search(r'\((?:property "Reference"|fp_text reference) "([^"]+)"', block).group(1)
        at = re.search(r"\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)", block)
        position = tuple(float(v or 0) for v in at.groups())
        # ergogen writes `(net 5 "name")`, KiCad 10 writes `(net "name")`.
        pads = set()
        for pad in re.split(r"\n\s*\(pad ", block)[1:]:
            net = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', pad)
            pads.add((pad.split('"')[1], net.group(1) if net else ""))
        assert ref not in found, f"{path}: reference {ref} is used twice"
        found[ref] = (position, pads)
    return found


def main(generated=GENERATED, routed=ROUTED):
    gen, man = footprints(generated), footprints(routed)
    errors = []
    for ref in sorted(gen.keys() | man.keys()):
        if ref not in gen or ref not in man:
            position = (gen.get(ref) or man.get(ref))[0]
            errors.append(f"{ref} at {position[:2]} is only on the {'generated' if ref in gen else 'routed'} board")
            continue
        (gen_at, gen_pads), (man_at, man_pads) = gen[ref], man[ref]
        # KiCad rounds coordinates when it saves, so allow 0.01 mm.
        if any(abs(a - b) > 0.01 for a, b in zip(gen_at, man_at)):
            errors.append(f"{ref} moved: generated {gen_at}, routed {man_at}")
        if gen_pads != man_pads:
            errors.append(f"{ref} pads differ (pad, net): {sorted(gen_pads ^ man_pads)}")
    if errors:
        print("routed board differs from the generated one:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    print(f"routed board ok: {len(gen)} footprints agree with the generated board")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
