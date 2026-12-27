# Follow-ups from the repo audit

Started: 2026-12-19

PR #30 fixed the audit findings on `master`. These points are still open.

## Wedge branch (`feat/screw-on-tenting-wedges`)

- [ ] Merge `master` into the branch. Expect a conflict in
      `hardware/ergogen/config.yaml` around `_case_outer_ol`: keep the
      `expand: wall_thickness` version from `master`. The branch has its own
      copies of three fixes (flash both halves, Python cap, no `--clean`);
      `master` has the same changes.
- [ ] In `hardware/ergogen/cadquery/build_tenting_wedge.py`, `_wedge_envelope`
      uses `margin = max(5.0, max_height)`. At 10° the low corner of the
      cutting shape ends up 0.41 mm above zero, so the shape crosses itself
      and is not a valid solid. The finished wedge was still valid at 10, 15,
      20 and 25°, so nothing is wrong today. Use `margin = 1.0`.
- [ ] Rebuild the wedges after the merge. The case outline changed: the wall
      is 2.0 mm everywhere and the case is 0.73 mm shorter at the thumb edge.

## PCB

- [ ] `just hardware kicad-drc-aisler` reports three clearance errors on
      `hardware/ergogen/manual/shield-pcb.kicad_pcb`: the `JST1` pads are
      0.1003 mm from the GND zone and AISLER wants 0.125 mm. Fix before the
      next order.

## Not tested on real hardware

- [ ] `just firmware flash reset-firmware` with both halves. Only a dry run
      was checked; it must now ask for the left half and then the right half.
- [ ] `just firmware flash firmware` after the change to its wait loop: it
      must accept a half that is already in its bootloader, and wait for that
      half to reboot before it asks for the next one. Only simulated with a
      scratch folder in place of `/Volumes`.
- [ ] `just firmware build-settings-reset-firmware`. The audit branch built
      the left and right firmware only.
- [ ] `just firmware devc-rebuild`. It is the old `devc-up` command under a
      new name.

## Housekeeping

- [ ] The `end-of-file-fixer` and `trailing-whitespace` hooks want to rewrite
      generated files (`hardware/ergogen/output/`, `manual/`) and a few old
      lines in the keymap and `config.yaml`. Exclude the generated folders in
      `.pre-commit-config.yaml` and let the hooks clean the rest once.
